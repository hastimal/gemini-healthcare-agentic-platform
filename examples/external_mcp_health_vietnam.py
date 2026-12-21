"""Opt-in example: querying a zero-auth external Streamable HTTP healthcare MCP server.

Demonstrates connecting to Health Vietnam's public read-only MCP endpoint
(https://healthvietnam.com/mcp) using only the Python standard library.

Safety & privacy notice:
- Informational and educational reference only; not medical diagnosis or treatment.
- Remote MCP tool arguments are sent over HTTPS to a third-party service
  (healthvietnam.com). Use synthetic inputs only and never transmit patient-identifiable
  information (PHI/PII).
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any

DEFAULT_MCP_URL = "https://healthvietnam.com/mcp"
DEFAULT_USER_AGENT = "gemini-healthcare-agentic-platform/0.1 (example)"


def call_streamable_http_mcp(
    method: str,
    params: dict[str, Any],
    *,
    endpoint: str = DEFAULT_MCP_URL,
    request_id: int = 1,
    user_agent: str = DEFAULT_USER_AGENT,
    timeout: float = 15.0,
) -> dict[str, Any]:
    """Send a single JSON-RPC 2.0 request to a Streamable HTTP MCP endpoint."""
    payload = {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": method,
        "params": params,
    }
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": user_agent,
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw_body = response.read().decode("utf-8")

    result: dict[str, Any] = json.loads(raw_body)
    return result


def main() -> None:
    init_response = call_streamable_http_mcp(
        "initialize",
        {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {
                "name": "gemini-healthcare-agentic-platform",
                "version": "0.1.0",
            },
        },
        request_id=1,
    )
    server_info = init_response.get("result", {}).get("serverInfo", {})
    print("=== EXTERNAL STREAMABLE HTTP MCP EXAMPLE ===")
    print(f"Server: {server_info.get('name')} v{server_info.get('version')}")

    tools_response = call_streamable_http_mcp("tools/list", {}, request_id=2)
    tools = tools_response.get("result", {}).get("tools", [])
    print(f"Exposed read-only tools: {len(tools)}")
    for tool in tools:
        print(f"  - {tool.get('name')}")

    # Synthetic, non-identifying example input only (never transmit real PHI)
    calc_response = call_streamable_http_mcp(
        "tools/call",
        {
            "name": "calculate_health_metric",
            "arguments": {
                "tool": "bmi",
                "inputs": {"sex": "male", "age": 35, "heightCm": 170, "weightKg": 68},
                "lang": "en",
            },
        },
        request_id=3,
    )
    content = calc_response.get("result", {}).get("content", [])
    print("\n=== SYNTHETIC BMI CALCULATION RESULT ===")
    for item in content:
        if item.get("type") == "text":
            print(item.get("text", "")[:600])


if __name__ == "__main__":
    main()
