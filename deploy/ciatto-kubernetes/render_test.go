package main

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestRenderRequiresPublishedMatchingEvidence(t *testing.T) {
	dir := t.TempDir()
	write := func(name string, value any) string {
		t.Helper()
		path := filepath.Join(dir, name)
		raw, err := json.Marshal(value)
		if err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, raw, 0600); err != nil {
			t.Fatal(err)
		}
		return path
	}
	commit := strings.Repeat("a", 40)
	manifest := "sha256:" + strings.Repeat("b", 64)
	receipt := proof{JobID: "synthetic", Project: project, Commit: commit, SourceSHA: commit, State: "succeeded", Image: publisher + project + ":sha-" + commit, Digest: manifest, Publish: true}
	current := time.Now().UTC().Add(-time.Hour)
	evidence := obj{"profile": "ciatto-private-oci-v1", "evidence_schema": "ciatto.registry-evidence.v1", "lab_target": "notebook-linux"}
	records := func(pullDigest string, pullDate time.Time) []obj {
		return []obj{
			{"kind": "remote_manifest", "status": "valid", "project": project, "manifest_digest": manifest, "verified_at_utc": current},
			{"kind": "cross_host_pull", "status": "valid", "project": project, "manifest_digest": pullDigest, "verified_at_utc": pullDate},
		}
	}
	for _, test := range []struct {
		name    string
		publish bool
		pull    string
		date    time.Time
		ok      bool
	}{
		{"published", true, manifest, current, true},
		{"build only", false, manifest, current, false},
		{"wrong digest", true, "sha256:" + strings.Repeat("c", 64), current, false},
		{"expired pull", true, manifest, current.Add(-7 * 24 * time.Hour), false},
		{"future pull", true, manifest, current.Add(2 * time.Hour), false},
	} {
		t.Run(test.name, func(t *testing.T) {
			receipt.Publish = test.publish
			evidence["evidence"] = records(test.pull, test.date)
			var out bytes.Buffer
			err := run(write("receipt.json", receipt), write("evidence.json", evidence), &out)
			if !test.ok {
				if err == nil || out.Len() != 0 {
					t.Fatalf("refused input emitted a bundle: %v", err)
				}
				return
			}
			if err != nil {
				t.Fatal(err)
			}
			var bundle obj
			if err := json.Unmarshal(out.Bytes(), &bundle); err != nil {
				t.Fatal(err)
			}
			binding := bundle["stateless_admission_binding"].(obj)
			deployment := bundle["deployment"].(obj)
			service := bundle["service"].(obj)
			dh, _ := manifestHash(deployment)
			sh, _ := manifestHash(service)
			if dh != binding["manifest_sha256"] || sh != binding["support"].([]any)[0].(obj)["manifest_sha256"] {
				t.Fatal("digest mismatch")
			}
			if deployment["spec"].(obj)["replicas"] != float64(0) || service["spec"].(obj)["type"] != "ClusterIP" {
				t.Fatal("non-paused or non-private")
			}
			pod := deployment["spec"].(obj)["template"].(obj)["spec"].(obj)
			selector, ok := pod["nodeSelector"].(obj)
			if !ok || len(selector) != 1 || selector["kubernetes.io/hostname"] != "ciatto-k8s-front-ends-server" {
				t.Fatal("production workload must be pinned to VPS 30 FRONT")
			}
			if p := bundle["release"].(obj); p["digest"] != manifest || p["commit"] != commit {
				t.Fatal("unbound release")
			}
			if _, ok := bundle["ingress"]; ok {
				t.Fatal("offline bundle must not grant ingress")
			}
		})
	}
}
