"""Offline unit tests for the external Streamable HTTP MCP example."""

from __future__ import annotations

import json
from typing import Any

from examples.health_vietnam_mcp import (
    RemoteStreamableHTTPMCPClient,
    _parse_mcp_payload,
    search_health_vietnam_guides,
)
from models import SourceType


class _StubMCPClient(RemoteStreamableHTTPMCPClient):
    def __init__(self, responses: dict[str, dict[str, Any]]) -> None:
        super().__init__(endpoint="https://example.invalid/mcp")
        self._responses = responses
        self.calls: list[tuple[str, dict[str, Any] | None]] = []

    def _post(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.calls.append((method, params))
        return self._responses[method]


def test_parse_mcp_payload_handles_json_and_sse() -> None:
    plain = '{"jsonrpc": "2.0", "id": 1, "result": {"tools": []}}'
    assert _parse_mcp_payload(plain)["result"]["tools"] == []

    sse = 'event: message\ndata: {"jsonrpc": "2.0", "id": 2, "result": {"ok": true}}\n\n'
    assert _parse_mcp_payload(sse)["result"]["ok"] is True


def test_list_tools_and_search_results_mapping() -> None:
    guide_payload = {
        "results": [
            {
                "title": "Hypertension Overview",
                "url": "https://healthvietnam.com/en/articles/hypertension-overview",
                "snippet": "Educational overview of blood pressure categories and lifestyle habits.",
            }
        ]
    }
    stub = _StubMCPClient(
        {
            "tools/list": {
                "jsonrpc": "2.0",
                "id": 1,
                "result": {
                    "tools": [
                        {"name": "search_medical_guides"},
                        {"name": "calculate_health_metric"},
                    ]
                },
            },
            "tools/call": {
                "jsonrpc": "2.0",
                "id": 2,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(guide_payload)}]
                },
            },
        }
    )

    tools = stub.list_tools()
    assert [t["name"] for t in tools] == ["search_medical_guides", "calculate_health_metric"]

    results = search_health_vietnam_guides("hypertension", lang="en", limit=1, client=stub)
    assert len(results) == 1
    assert results[0].source_type == SourceType.WEB
    assert results[0].title == "Hypertension Overview"
    assert str(results[0].url) == "https://healthvietnam.com/en/articles/hypertension-overview"
    assert results[0].retrieved_by == "remote_mcp:health_vietnam"
    assert results[0].metadata["mcp_tool"] == "search_medical_guides"
