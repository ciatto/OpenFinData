# OpenFinData: candidate for native Ciatto HTTPS ingress

Endpoint: `https://openfindata.ciatto.com.br/mcp`. This document is a staged recipe, not a deployable manifest. Do not change DNS, the active Edge, or AgentBot until the checks below pass. No VDS S, Coolify, Cloudflare Workers/Tunnel, wildcard hostname, catch-all path, exposed health endpoint, or new cluster-wide permissions.

## Internal Gateway API route

```yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: ciatto-openfindata
  namespace: ciatto-openfindata-production
spec:
  parentRefs:
    - name: ciatto-edge
      namespace: ciatto-gateway
      sectionName: web
  hostnames:
    - openfindata.ciatto.com.br
  rules:
    - matches:
        - path:
            type: Exact
            value: /mcp
      backendRefs:
        - name: ciatto-openfindata
          port: 8000
```

Only apply via platform governance. Confirm the existing `ciatto-edge/web` Gateway accepts the namespace. If not, the owner must stage the namespace label, exact watched namespace entry, and namespaced Role/RoleBinding using the versioned [gateway](https://github.com/ciatto/ciatto-ops/blob/main/apps/kubernetes/deploy/platform/20-gateway-traefik.yaml) and [served namespaces](https://github.com/ciatto/ciatto-ops/blob/main/apps/kubernetes/deploy/platform/15-gateway-served-namespaces.yaml) manifests. No direct live controller patch or cluster-wide permission expansion. Kubernetes Service and ready pods must exist before exposure. Check current-generation Accepted and ResolvedRefs on the intended Gateway. From an eligible off-VDS Edge, verify the attested private WireGuard origin on port 30080, sending the exact Host and proving MCP initialize, the IBGE IPCA call, and a different path failing without reaching the service.

## VeloFlux operator application

Append this object to `applications` in the actual version-1 configuration source. The reserved placeholder is not a live origin; replace it only with an attested off-VDS WireGuard Gateway origin. No dynamic resolver, app-wide wildcard, new ACL or global ACME mode change.

```json
{
  "id": "ciatto-openfindata",
  "hosts": ["openfindata.ciatto.com.br"],
  "tls": {"mode": "on_demand"},
  "browser_policy": "upstream",
  "headers": {"Host": "{host}"},
  "routes": [{
    "path": "/mcp",
    "upstream": "http://REPLACE_WITH_VERIFIED_OFF_VDS_WG_ORIGIN:30080"
  }]
}
```

Known mechanics: [application integrations](https://github.com/ciatto/veloflux.io/blob/932f79a687d3a3ded3a2b2f04a534471961fd689/docs/operations/application-proxy-integrations.md) and [schema](https://github.com/ciatto/veloflux.io/blob/932f79a687d3a3ded3a2b2f04a534471961fd689/internal/appconfig/config.go). A control-plane-owned host takes precedence over the local app file: inspect the exact name in the authoritative snapshot, and use the existing owner's process if claimed. For an operator-owned app, verify the existing exact-name ACME approval and authority, cert issuance route and authorized direct DNS to an eligible non-VDS Edge. A wildcard DNS response or successful public lookup is not an exact ownership/route receipt.

Have the owner validate the staged merged app configuration with the real `PROXY_APPLICATIONS_FILE` and `veloflux-edge -validate-config`; then prove it on an isolated listener before approved change. Preserve previous effective Edge profile and exact DNS values for rollback. After approved activation probe HTTPS with certificate verification, MCP initialize/tool result including official IBGE link, and rejection of unrelated paths. Keep current Sigma URL until the endpoint passes, then edit only the MCP entry and verify the Sigma-only entitlement and one real IPCA call. If the app call fails, restore the previous connector URL and use the preserved Edge/DNS profile to remove only the new hostname.
