"""
Example: Querying an external zero-auth Streamable HTTP healthcare MCP server.

Demonstrates connecting `ExternalStreamableHttpMCPClient` to Health Vietnam's
public read-only MCP server (https://healthvietnam.com/mcp — 12 read-only tools
covering 8-language health guides, 60 validated clinical calculators, and 52
interactive health quiz methodologies) using synthetic, non-PHI inputs only.

Usage:
    python examples/external_mcp_healthvietnam.py
"""

from __future__ import annotations

import asyncio

from mcp_services.clients.streamable_http import ExternalStreamableHttpMCPClient

HEALTH_VIETNAM_MCP_URL = "https://healthvietnam.com/mcp"


async def main() -> None:
    client = ExternalStreamableHttpMCPClient(HEALTH_VIETNAM_MCP_URL)

    init_info = await client.initialize()
    server_info = init_info.get("serverInfo", {})
    print(f"Connected to: {server_info.get('name')} v{server_info.get('version')}")

    tools = await client.list_tools()
    print(f"Discovered {len(tools)} read-only tools:")
    for tool in tools:
        print(f"  - {tool.get('name')}")

    query = "HbA1c diabetes management"
    results = await client.search_guides(query=query, lang="en", limit=3)
    print(f"\nGuide search results for '{query}' ({len(results)}):")
    for idx, result in enumerate(results, start=1):
        print(f"  {idx}. {result.title}")
        print(f"     URL: {result.url}")

    # Synthetic, non-identifying input only (never submit patient PHI)
    bmi_response = await client.call_tool(
        "calculate_health_metric",
        {
            "tool": "bmi",
            "lang": "en",
            "inputs": {"heightCm": 170, "weightKg": 68},
        },
    )
    print("\nSynthetic WHO Asia-Pacific BMI tool call completed:")
    print(bmi_response.get("structuredContent") or bmi_response.get("content"))


if __name__ == "__main__":
    asyncio.run(main())
