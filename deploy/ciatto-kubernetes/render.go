// Generates an offline candidate only; it never contacts the registry or cluster.
package main

import (
	"crypto/sha256"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"os"
	"regexp"
	"time"
)

type obj = map[string]any

const project = "ciatto-openfindata"
const namespace = project + "-production"
const frontNode = "ciatto-k8s-front-ends-server"
const registry = "10.78.0.1:15532/ciatto/"
const publisher = "10.78.0.1:15533/ciatto/"

var revision = regexp.MustCompile("^[0-9a-f]{40}$")
var digest = regexp.MustCompile("^sha256:[0-9a-f]{64}$")

type proof struct {
	JobID     string `json:"job_id"`
	Project   string
	Commit    string
	SourceSHA string `json:"source_sha"`
	State     string
	Publish   bool
	Image     string
	Digest    string
}
type evidence struct {
	Profile string
	Schema  string `json:"evidence_schema"`
	Target  string `json:"lab_target"`
	Records []struct {
		Kind     string
		Status   string
		Project  string
		Manifest string    `json:"manifest_digest"`
		Verified time.Time `json:"verified_at_utc"`
	} `json:"evidence"`
}

func validate(p proof, e evidence, now time.Time) error {
	if p.JobID == "" || p.Project != project || !revision.MatchString(p.Commit) || p.SourceSHA != p.Commit ||
		p.State != "succeeded" || !p.Publish || !digest.MatchString(p.Digest) || p.Image != publisher+project+":sha-"+p.Commit {
		return fmt.Errorf("exact successful OpenFinData publication receipt required")
	}
	if e.Profile != "ciatto-private-oci-v1" || e.Schema != "ciatto.registry-evidence.v1" || e.Target != "notebook-linux" {
		return fmt.Errorf("private OCI evidence profile, schema or lab target does not match")
	}
	for kind, maxAge := range map[string]time.Duration{"remote_manifest": 30 * 24 * time.Hour, "cross_host_pull": 7 * 24 * time.Hour} {
		found := false
		for _, record := range e.Records {
			age := now.Sub(record.Verified)
			if record.Kind == kind && record.Status == "valid" && record.Project == project && record.Manifest == p.Digest && age >= 0 && age < maxAge {
				found = true
			}
		}
		if !found {
			return fmt.Errorf("missing current %s evidence bound to the image digest", kind)
		}
	}
	return nil
}

func probe(period int) obj {
	return obj{"httpGet": obj{"path": "/health", "port": "http"}, "periodSeconds": period}
}

func render(p proof) (obj, error) {
	labels := obj{"app.kubernetes.io/name": project, "app.kubernetes.io/part-of": project}
	match := obj{"app.kubernetes.io/name": project}
	meta := obj{"name": project, "namespace": namespace, "labels": labels, "annotations": obj{"ciatto.app/source-revision": p.Commit, "ciatto.app/migration-state": "admitted"}}
	image := registry + project + "@" + p.Digest
	startup := probe(3)
	startup["failureThreshold"] = 20
	container := obj{
		"name": "mcp", "image": image, "imagePullPolicy": "IfNotPresent",
		"ports":        []obj{{"name": "http", "containerPort": 8000, "protocol": "TCP"}},
		"startupProbe": startup, "readinessProbe": probe(5), "livenessProbe": probe(15),
		"resources":       obj{"requests": obj{"cpu": "100m", "memory": "128Mi"}, "limits": obj{"cpu": "500m", "memory": "256Mi"}},
		"securityContext": obj{"allowPrivilegeEscalation": false, "capabilities": obj{"drop": []string{"ALL"}}, "readOnlyRootFilesystem": true, "runAsNonRoot": true, "runAsUser": 65534, "runAsGroup": 65534},
		"volumeMounts":    []obj{{"name": "runtime-tmp", "mountPath": "/tmp"}},
	}
	pod := obj{"automountServiceAccountToken": false, "containers": []obj{container},
		"nodeSelector":    obj{"kubernetes.io/hostname": frontNode},
		"securityContext": obj{"fsGroup": 65534, "seccompProfile": obj{"type": "RuntimeDefault"}},
		"volumes":         []obj{{"name": "runtime-tmp", "emptyDir": obj{"medium": "Memory", "sizeLimit": "16Mi"}}},
	}
	deployment := obj{"apiVersion": "apps/v1", "kind": "Deployment", "metadata": meta, "spec": obj{
		"replicas": 0, "selector": obj{"matchLabels": match},
		"strategy": obj{"type": "RollingUpdate", "rollingUpdate": obj{"maxSurge": 1, "maxUnavailable": 0}},
		"template": obj{"metadata": obj{"labels": labels}, "spec": pod},
	}}
	service := obj{"apiVersion": "v1", "kind": "Service", "metadata": meta, "spec": obj{
		"type": "ClusterIP", "selector": match, "ports": []obj{{"name": "http", "port": 8000, "targetPort": "http", "protocol": "TCP"}},
	}}
	dHash, err := manifestHash(deployment)
	if err != nil {
		return nil, err
	}
	sHash, err := manifestHash(service)
	if err != nil {
		return nil, err
	}
	return obj{
		"release":                     obj{"job_id": p.JobID, "project": project, "commit": p.Commit, "digest": p.Digest, "container": "mcp"},
		"stateless_admission_binding": obj{"cluster": "ciatto-production", "namespace": namespace, "name": project, "container": "mcp", "project": project, "manifest_sha256": dHash, "support": []obj{{"kind": "services", "name": project, "manifest_sha256": sHash}}},
		"deployment":                  deployment, "service": service,
	}, nil
}

func manifestHash(m obj) (string, error) {
	raw, err := json.Marshal(m)
	if err != nil {
		return "", err
	}
	return fmt.Sprintf("%x", sha256.Sum256(raw)), nil
}

func read(path string, v any) error {
	f, err := os.Open(path)
	if err != nil {
		return err
	}
	defer f.Close()
	const max = 4 << 20
	raw, err := io.ReadAll(io.LimitReader(f, max+1))
	if err != nil {
		return err
	}
	if len(raw) > max {
		return fmt.Errorf("evidence input exceeds %d bytes", max)
	}
	return json.Unmarshal(raw, v)
}

func run(receipt, registryEvidence string, out io.Writer) error {
	var p proof
	var e evidence
	if err := read(receipt, &p); err != nil {
		return fmt.Errorf("receipt: %w", err)
	}
	if err := read(registryEvidence, &e); err != nil {
		return fmt.Errorf("registry evidence: %w", err)
	}
	if err := validate(p, e, time.Now().UTC()); err != nil {
		return err
	}
	bundle, err := render(p)
	if err != nil {
		return err
	}
	encoder := json.NewEncoder(out)
	encoder.SetIndent("", "  ")
	return encoder.Encode(bundle)
}

func main() {
	receipt := flag.String("receipt", "", "official Builder publication receipt (JSON)")
	evidence := flag.String("evidence", "", "official Registry evidence (JSON)")
	flag.Parse()
	if err := run(*receipt, *evidence, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
