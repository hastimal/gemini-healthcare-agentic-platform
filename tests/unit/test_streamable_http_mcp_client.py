import json

import httpx
import pytest

from mcp_services.clients.streamable_http import ExternalStreamableHttpMCPClient
from models import SourceType


def test_external_mcp_client_rejects_non_https_url() -> None:
    with pytest.raises(ValueError, match="https://"):
        ExternalStreamableHttpMCPClient("http://example.com/mcp")


@pytest.mark.asyncio
async def test_initialize_and_list_tools_sends_user_agent() -> None:
    seen_headers: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers.get("user-agent", ""))
        body = json.loads(request.content.decode("utf-8"))
        method = body["method"]
        if method == "initialize":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": body["id"],
                    "result": {
                        "protocolVersion": "2025-03-26",
                        "serverInfo": {"name": "healthvn-medical-mcp", "version": "1.0.0"},
                    },
                },
            )
        if method == "tools/list":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": body["id"],
                    "result": {
                        "tools": [
                            {"name": "search_medical_guides"},
                            {"name": "calculate_health_metric"},
                        ]
                    },
                },
            )
        return httpx.Response(404)

    client = ExternalStreamableHttpMCPClient(
        "https://healthvietnam.com/mcp",
        transport=httpx.MockTransport(handler),
    )

    init_result = await client.initialize()
    tools = await client.list_tools()

    assert init_result["serverInfo"]["name"] == "healthvn-medical-mcp"
    assert [tool["name"] for tool in tools] == [
        "search_medical_guides",
        "calculate_health_metric",
    ]
    assert all("gemini-healthcare-agentic-platform" in ua for ua in seen_headers)


@pytest.mark.asyncio
async def test_search_guides_normalizes_to_search_result_models() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        assert body["method"] == "tools/call"
        assert body["params"]["name"] == "search_medical_guides"
        payload = {
            "results": [
                {
                    "title": "HbA1c Test Guide",
                    "url": "https://healthvietnam.com/en/tools/hba1c",
                    "excerpt": "Educational guide to HbA1c and estimated average glucose.",
                    "lang": "en",
                    "topic": "diabetes",
                }
            ]
        }
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": body["id"],
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload)}],
                    "isError": False,
                },
            },
        )

    client = ExternalStreamableHttpMCPClient(
        "https://healthvietnam.com/mcp",
        transport=httpx.MockTransport(handler),
    )

    results = await client.search_guides("HbA1c", lang="en", limit=3)

    assert len(results) == 1
    assert results[0].source_type == SourceType.WEB
    assert results[0].title == "HbA1c Test Guide"
    assert str(results[0].url) == "https://healthvietnam.com/en/tools/hba1c"
    assert results[0].retrieved_by == "external_mcp:search_medical_guides"
    assert results[0].metadata["lang"] == "en"
    assert results[0].metadata["topic"] == "diabetes"


@pytest.mark.asyncio
async def test_call_tool_raises_on_jsonrpc_or_tool_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": body["id"],
                "result": {"isError": True, "content": [{"type": "text", "text": "invalid"}]},
            },
        )

    client = ExternalStreamableHttpMCPClient(
        "https://healthvietnam.com/mcp",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(RuntimeError, match="returned an error result"):
        await client.call_tool("calculate_health_metric", {"tool": "unknown"})
