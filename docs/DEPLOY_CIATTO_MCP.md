# CIATTO OpenFinData MCP

Dedicated, stateless service for the ten public-data tools from the OpenFinData
Worker. Reuses the upstream Python data clients and keeps the MIT notice. No
Cloudflare Workers, tunnel, user accounts, private data, or code execution.

Use repository root as build context and `deploy/Dockerfile.ciatto-mcp` as the
Dockerfile. Set `FINDATA_MCP_PUBLIC_HOST` to the exact hostname of the Ciatto HTTPS
ingress. Route only `/mcp` and `/health` to container port 8000. Start with one
replica: the conservative service-wide limiter is in-memory per replica, with
20 requests per 10 seconds and 60 per minute. Do not trust client-supplied
forwarding headers. The MCP request body is capped at 64 KiB.

Validate `/health`, MCP initialization, the ten-tool catalog and an
`ibge_indicator` call before adding the URL in an AgentBot workspace. Verify
the official citation for the returned period and scope access to the intended
bot. Rollback is to disable the new connector or redeploy the prior verified
revision; leave the original connector untouched until acceptance.
