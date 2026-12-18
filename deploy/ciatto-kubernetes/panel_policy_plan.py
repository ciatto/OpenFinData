#!/usr/bin/env python3
"""Offline OpenFinData Panel exact-policy proof. Never outputs or applies policy.

The operator supplies four independently reviewed SHA-256 pins and an already
authorized export of CIATTO_TENANT_ACCESS_JSON via stdin; never log or commit the
export. Base and candidate pins use sorted compact ASCII JSON, not raw bytes.

Run:
  python3 deploy/ciatto-kubernetes/panel_policy_plan.py --self-test
  python3 deploy/ciatto-kubernetes/panel_policy_plan.py \\
    --base-sha "$BASE_SHA" --candidate-sha "$CANDIDATE_SHA" \\
    --deployment-sha "$DEPLOYMENT_SHA" --service-sha "$SERVICE_SHA" \\
    < "$PRIVATE_POLICY_FILE"

The proof cannot authenticate its inputs or authorize rollout. Independently
verify source revision, writer identity, flag isolation, Core step-up and
authenticated Builder/runtime evidence; this program does none of those.
"""
import argparse
import copy
import hashlib
import json
import re
import sys

MAX = 64 << 10
CLUSTER = "ciatto-production"
NAME = "ciatto-openfindata"
NS = NAME + "-production"
def workload_binding(deployment_sha, service_sha):
    return dict(
        cluster=CLUSTER, namespace=NS, name=NAME, container="mcp", project=NAME,
        manifest_sha256=deployment_sha,
        support=[dict(kind="services", name=NAME, manifest_sha256=service_sha)],
    )

class Refused(ValueError):
    pass

def require(ok, code):
    if not ok:
        raise Refused(code)

def unique_mapping(rows):
    obj = {}
    for key, value in rows:
        require(key not in obj, "duplicate_policy_key")
        obj[key] = value
    return obj

def invalid_constant(_):
    raise Refused("invalid_json_constant")

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()

def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()

def strings(value, limit):
    return (isinstance(value, list) and len(value) <= limit and
            all(isinstance(item, str) for item in value) and len(set(value)) == len(value))

def plan(raw, base, after, deployment_sha, service_sha):
    require(all(re.fullmatch(r"[a-f0-9]{64}", item) for item in
                (base, after, deployment_sha, service_sha)), "invalid_sha256_pin")
    binding = workload_binding(deployment_sha, service_sha)
    require(0 < len(raw) <= MAX, "invalid_policy_size")
    policy = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_mapping,
                        parse_constant=invalid_constant)
    require(digest(policy) == base, "base_fingerprint_mismatch")
    require(isinstance(policy, dict) and len(policy) == 1, "not_reviewed_single_tenant")
    tenant = next(iter(policy.values()))
    require(isinstance(tenant, dict) and "stateless_admissions" not in tenant,
            "latent_or_unexpected_stateless_field")
    providers = tenant.get("providers")
    require(strings(providers, 100) and "ciatto_ops" in providers, "provider_not_preapproved")
    contexts = tenant.get("contexts")
    context = contexts.get(CLUSTER) if isinstance(contexts, dict) else None
    require(isinstance(context, dict), "cluster_not_preapproved")
    namespaces = context.get("namespaces")
    projects = tenant.get("build_projects")
    require(strings(namespaces, 99) and bool(namespaces) and NS not in namespaces,
            "invalid_or_existing_namespace_grant")
    require(strings(projects, 120) and NAME not in projects, "invalid_or_existing_project_grant")
    candidate = copy.deepcopy(policy)
    selected = next(iter(candidate.values()))
    selected["contexts"][CLUSTER]["namespaces"].append(NS)
    selected["build_projects"].append(NAME)
    selected["stateless_admissions"] = [copy.deepcopy(binding)]
    require(len(canonical(candidate)) <= MAX and digest(candidate) == after,
            "candidate_fingerprint_or_size_mismatch")
    selected["contexts"][CLUSTER]["namespaces"].pop()
    selected["build_projects"].pop()
    del selected["stateless_admissions"]
    require(canonical(candidate) == canonical(policy), "nonadditive_change")
    return dict(
        mode="offline-review-only", writes_performed=0,
        base_canonical_sha256=base, candidate_canonical_sha256=after,
        stateless_admissions_before=0, stateless_admissions_candidate=1,
        unrelated_policy_identical_after_reversal=True, provider_already_granted="ciatto_ops",
        add_namespace={"cluster": CLUSTER, "name": NS}, add_build_project=NAME,
        add_stateless_admission=copy.deepcopy(binding),
        independent_prerequisites=["operator_writer_identity_and_rbac", "core_step_up",
                                   "builder_reader_receipt", "stateless_flag_rollout"],
    )

def self_test():
    """In-memory synthetic proofs only; never reads stdin or deploys anything."""
    dep, svc = "1" * 64, "2" * 64
    fixture = {
        "private-fixture-tenant": {
            "contexts": {CLUSTER: {"namespaces": ["private-fixture-old-namespace"]}},
            "providers": ["ciatto_ops"], "build_projects": ["private-fixture-old-project"],
        }
    }
    wanted = copy.deepcopy(fixture)
    t = next(iter(wanted.values()))
    t["contexts"][CLUSTER]["namespaces"].append(NS)
    t["build_projects"].append(NAME)
    t["stateless_admissions"] = [workload_binding(dep, svc)]
    base, after = digest(fixture), digest(wanted)
    out = plan(canonical(fixture), base, after, dep, svc)
    require(out["writes_performed"] == 0 and b"private-fixture" not in canonical(out), "redaction")
    require(out["unrelated_policy_identical_after_reversal"], "reversal")
    require(out["add_stateless_admission"] == workload_binding(dep, svc), "exact_binding")

    def rejects(raw, b, a, code):
        try:
            plan(raw, b, a, dep, svc)
        except Refused as err:
            require(str(err) == code, "wrong_denial")
        else:
            raise Refused("missing_denial")

    rejects(canonical(fixture), "0" * 64, after, "base_fingerprint_mismatch")
    rejects(canonical(fixture), base, "0" * 64, "candidate_fingerprint_or_size_mismatch")
    for field, value, code in [
        ("stateless_admissions", [workload_binding(dep, svc)], "latent_or_unexpected_stateless_field"),
        ("providers", [], "provider_not_preapproved"),
        ("build_projects", [NAME], "invalid_or_existing_project_grant"),
    ]:
        bad = copy.deepcopy(fixture)
        next(iter(bad.values()))[field] = value
        rejects(canonical(bad), digest(bad), after, code)
    rejects(b'{"outer":{"key":"old","key":"new"}}', base, after, "duplicate_policy_key")
    rejects(b"x" * (MAX + 1), base, after, "invalid_policy_size")
    print("PASS: redaction/reversal, exact pins, seven fail-closed cases (synthetic only)")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    for flag in ("base-sha", "candidate-sha", "deployment-sha", "service-sha"):
        parser.add_argument("--" + flag)
    args = parser.parse_args()
    values = (args.base_sha, args.candidate_sha, args.deployment_sha, args.service_sha)
    try:
        if args.self_test:
            require(not any(values), "self_test_accepts_no_pins")
            self_test()
        else:
            require(all(values), "four_reviewed_pins_required")
            print(canonical(plan(sys.stdin.buffer.read(MAX + 1), *values)).decode())
    except Refused as err:
        print("policy plan refused: " + str(err), file=sys.stderr)
        return 1
    except (ValueError, OSError, RecursionError):
        print("policy plan refused: malformed or unreadable input", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
