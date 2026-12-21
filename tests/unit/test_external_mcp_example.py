from __future__ import annotations

import json
from typing import Any
from unittest.mock import patch

from examples.external_mcp_health_vietnam import (
    DEFAULT_MCP_URL,
    DEFAULT_USER_AGENT,
    call_streamable_http_mcp,
)


class _FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_call_streamable_http_mcp_builds_jsonrpc_request_and_parses_response() -> None:
    captured: dict[str, Any] = {}

    def fake_urlopen(request: Any, timeout: float = 15.0) -> _FakeResponse:
        captured["url"] = request.full_url
        captured["method"] = request.get_method()
        captured["headers"] = dict(request.header_items())
        captured["body"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return _FakeResponse(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "result": {
                    "serverInfo": {"name": "healthvn-medical-mcp", "version": "1.0.0"},
                },
            }
        )

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        response = call_streamable_http_mcp("initialize", {"protocolVersion": "2025-03-26"})

    assert captured["url"] == DEFAULT_MCP_URL
    assert captured["method"] == "POST"
    assert captured["headers"]["User-agent"] == DEFAULT_USER_AGENT
    assert captured["body"]["jsonrpc"] == "2.0"
    assert captured["body"]["method"] == "initialize"
    assert response["result"]["serverInfo"]["name"] == "healthvn-medical-mcp"
