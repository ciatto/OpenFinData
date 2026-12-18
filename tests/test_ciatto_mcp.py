"""Contract tests for the standalone read-only MCP endpoint."""

import json
from typing import Any

from fastapi.testclient import TestClient

from findata.api.ciatto_mcp import PUBLIC_TOOLS, create_app
from findata.sources.ibge.indicators import IBGEDataPoint


def test_public_mcp_transport_and_ibge_citation(monkeypatch: Any) -> None:
    source_url = (
        "https://servicodados.ibge.gov.br/api/v3/agregados/7060/periodos/202611/"
        "variaveis/63?localidades=N1%5Ball%5D"
    )

    async def indicator(name: str, periods: int) -> list[IBGEDataPoint]:
        assert (name, periods) == ("ipca_mensal", 1)
        return [
            IBGEDataPoint(
                periodo="202611",
                valor=0.36,
                localidade="Brasil",
                variavel="IPCA - Variação mensal",
                source_url=source_url,
            )
        ]

    monkeypatch.setattr("findata.api.mcp_app.indicators.get_indicator", indicator)
    with TestClient(create_app()) as client:
        headers = {"Accept": "application/json, text/event-stream"}

        def rpc(method: str, params: dict[str, Any]) -> dict[str, Any]:
            response = client.post(
                "/mcp",
                headers=headers,
                json={"jsonrpc": "2.0", "method": method, "params": params, "id": 1},
            )
            assert response.status_code == 200
            return response.json()["result"]  # type: ignore[no-any-return]

        init = rpc(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "contract-test", "version": "1"},
            },
        )
        headers["MCP-Protocol-Version"] = init["protocolVersion"]
        assert init["serverInfo"]["name"] == "ciatto-openfindata"
        assert {tool["name"] for tool in rpc("tools/list", {})["tools"]} == set(PUBLIC_TOOLS)
        point = rpc(
            "tools/call",
            {"name": "ibge_indicator", "arguments": {"name": "ipca_mensal", "periods": 1}},
        )
        assert not point["isError"]
        row = json.loads(point["content"][0]["text"])[0]
        assert (row["periodo"], row["valor"], row["source_url"]) == ("202611", 0.36, source_url)
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/ibge/indicator").status_code == 404
        assert (
            client.post(
                "/mcp", headers={**headers, "Host": "untrusted.example"}, json={}
            ).status_code
            == 421
        )
        assert client.post("/mcp", headers=headers, json={"large": "x" * 65536}).status_code == 413


def test_public_mcp_applies_burst_limit() -> None:
    with TestClient(create_app()) as client:
        headers = {"Accept": "application/json, text/event-stream"}
        notice = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        for _ in range(20):
            assert client.post("/mcp", headers=headers, json=notice).status_code == 202
        limited = client.post("/mcp", headers=headers, json=notice)
        assert limited.status_code == 429
        assert limited.headers["retry-after"] == "60"
