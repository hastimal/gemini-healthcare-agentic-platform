"""Read-only example for connecting an external Streamable HTTP healthcare MCP server.

Demonstrates querying Health Vietnam's keyless, read-only Remote MCP server
(https://healthvietnam.com/mcp — 12 read-only tools covering multilingual medical
guides, 60 clinical calculators, and 52 interactive health quiz methodologies)
and adapting returned items into the platform's shared ``SearchResult`` model.

Privacy & safety note:
    Remote MCP calls transmit tool arguments over HTTPS to a third-party endpoint.
    Use synthetic, non-identifying queries only; never send PHI or patient records.
    Returned material is for educational reference only and is not clinical diagnosis.
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any

from models import SearchResult, SourceType

HEALTH_VIETNAM_MCP_URL = "https://healthvietnam.com/mcp"
DEFAULT_USER_AGENT = "gemini-healthcare-agentic-platform/1.0"


def _parse_mcp_payload(raw_body: str) -> dict[str, Any]:
    """Parse either a plain JSON-RPC payload or an SSE ``data:`` stream frame."""
    stripped = raw_body.strip()
    if stripped.startswith("{"):
        return json.loads(stripped)

    for line in stripped.splitlines():
        if line.startswith("data:"):
            candidate = line[len("data:") :].strip()
            if candidate.startswith("{"):
                return json.loads(candidate)

    raise ValueError("Unable to parse JSON-RPC payload from MCP response")


class RemoteStreamableHTTPMCPClient:
    """Minimal read-only JSON-RPC client for remote Streamable HTTP MCP servers."""

    def __init__(
        self,
        endpoint: str = HEALTH_VIETNAM_MCP_URL,
        *,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: float = 15.0,
    ) -> None:
        self.endpoint = endpoint
        self.user_agent = user_agent
        self.timeout = timeout
        self._request_id = 0

    def _post(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._request_id += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": method,
            "params": params or {},
        }
        request = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "User-Agent": self.user_agent,
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            body = response.read().decode("utf-8")
        return _parse_mcp_payload(body)

    def list_tools(self) -> list[dict[str, Any]]:
        """Return the tool definitions advertised by the remote MCP server."""
        data = self._post("tools/list")
        return list(data.get("result", {}).get("tools", []))

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Invoke a read-only tool on the remote MCP server."""
        data = self._post("tools/call", {"name": name, "arguments": arguments})
        return dict(data.get("result", {}))


def _extract_guide_items(tool_result: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize structured or JSON-text MCP tool outputs into a list of dicts."""
    structured = tool_result.get("structuredContent")
    if isinstance(structured, dict):
        for key in ("results", "items", "articles", "guides"):
            if isinstance(structured.get(key), list):
                return structured[key]

    for block in tool_result.get("content", []):
        if isinstance(block, dict) and block.get("type") == "text":
            text = str(block.get("text", "")).strip()
            if not text:
                continue
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, list):
                return [item for item in parsed if isinstance(item, dict)]
            if isinstance(parsed, dict):
                for key in ("results", "items", "articles", "guides"):
                    if isinstance(parsed.get(key), list):
                        return parsed[key]
    return []


def search_health_vietnam_guides(
    query: str,
    *,
    lang: str = "en",
    limit: int = 3,
    client: RemoteStreamableHTTPMCPClient | None = None,
) -> list[SearchResult]:
    """Query ``search_medical_guides`` and map records to ``SearchResult``."""
    mcp_client = client or RemoteStreamableHTTPMCPClient()
    tool_result = mcp_client.call_tool(
        "search_medical_guides",
        {"query": query, "lang": lang, "limit": limit},
    )

    results: list[SearchResult] = []
    for item in _extract_guide_items(tool_result):
        title = item.get("title") or item.get("name")
        if not title:
            continue
        url = item.get("url") or item.get("canonical_url")
        snippet = item.get("snippet") or item.get("summary") or item.get("excerpt")
        results.append(
            SearchResult(
                source_type=SourceType.WEB,
                title=str(title),
                url=url,
                snippet=str(snippet) if snippet else None,
                retrieved_by="remote_mcp:health_vietnam",
                query_used=query,
                metadata={
                    "provider": "healthvietnam.com",
                    "lang": lang,
                    "mcp_tool": "search_medical_guides",
                },
            )
        )
    return results


def main() -> None:
    client = RemoteStreamableHTTPMCPClient()
    tools = client.list_tools()
    print(f"Discovered {len(tools)} read-only tools at {client.endpoint}:")
    for tool in tools:
        print(f"  - {tool.get('name')}")

    query = "hypertension lifestyle management"
    results = search_health_vietnam_guides(query=query, lang="en", limit=3, client=client)
    print(f"\n=== HEALTH VIETNAM REMOTE MCP SEARCH ({len(results)} results) ===")
    for idx, res in enumerate(results, start=1):
        print(f"{idx}. {res.title}")
        if res.url:
            print(f"   URL: {res.url}")
        if res.snippet:
            print(f"   Snippet: {res.snippet[:200]}")


if __name__ == "__main__":
    main()
