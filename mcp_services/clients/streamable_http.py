"""
Generic async client for external read-only Streamable HTTP healthcare MCP servers.

Designed to complement the built-in in-process NPPES, PubMed, and FHIR MCP
clients so v2.0 agentic workflows can opt into zero-auth remote Streamable HTTP
endpoints (for example, Health Vietnam at https://healthvietnam.com/mcp) and
normalize returned guide items into the platform's shared SearchResult model.

Privacy note:
    Requests made through this client are transmitted over HTTPS to the
    configured external endpoint. Callers must never pass identifiable patient
    health information (PHI) to public third-party endpoints, and all outputs
    should be treated as educational reference material only.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlparse

import httpx

from models import SearchResult, SourceType

DEFAULT_PROTOCOL_VERSION = "2025-03-26"
DEFAULT_USER_AGENT = "gemini-healthcare-agentic-platform/1.0"


class ExternalStreamableHttpMCPClient:
    """Async JSON-RPC 2.0 client for external Streamable HTTP MCP endpoints."""

    def __init__(
        self,
        endpoint_url: str,
        *,
        timeout: float = 15.0,
        user_agent: str = DEFAULT_USER_AGENT,
        extra_headers: dict[str, str] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        parsed = urlparse(endpoint_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError(
                "External Streamable HTTP MCP endpoints must use a valid https:// URL."
            )

        self.endpoint_url = endpoint_url
        self.timeout = timeout
        self.headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": user_agent,
        }
        if extra_headers:
            self.headers.update(extra_headers)
        self._transport = transport
        self._request_id = 0

    def _next_id(self) -> int:
        self._request_id += 1
        return self._request_id

    async def _post_rpc(
        self,
        method: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": method,
            "params": params or {},
        }
        async with httpx.AsyncClient(
            timeout=self.timeout,
            transport=self._transport,
        ) as client:
            response = await client.post(
                self.endpoint_url,
                headers=self.headers,
                json=payload,
            )
            response.raise_for_status()
            data = self._parse_response_payload(response)

        if "error" in data and data["error"] is not None:
            err = data["error"]
            message = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            raise RuntimeError(f"External MCP JSON-RPC error for {method}: {message}")

        result = data.get("result")
        if not isinstance(result, dict):
            raise RuntimeError(
                f"External MCP server returned unexpected result payload for {method}."
            )
        return result

    @staticmethod
    def _parse_response_payload(response: httpx.Response) -> dict[str, Any]:
        content_type = response.headers.get("content-type", "")
        if "text/event-stream" in content_type:
            for line in response.text.splitlines():
                if line.startswith("data:"):
                    chunk = line[len("data:") :].strip()
                    if chunk:
                        parsed = json.loads(chunk)
                        if isinstance(parsed, dict):
                            return parsed
            raise RuntimeError("External MCP SSE response contained no JSON-RPC data event.")

        parsed_json = response.json()
        if not isinstance(parsed_json, dict):
            raise RuntimeError("External MCP HTTP response must be a JSON object.")
        return parsed_json

    async def initialize(
        self,
        *,
        client_name: str = "gemini-healthcare-agentic-platform",
        client_version: str = "0.1.0",
    ) -> dict[str, Any]:
        """Perform an MCP initialize handshake with the external server."""
        return await self._post_rpc(
            "initialize",
            {
                "protocolVersion": DEFAULT_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {
                    "name": client_name,
                    "version": client_version,
                },
            },
        )

    async def list_tools(self) -> list[dict[str, Any]]:
        """Discover available read-only tools on the external MCP server."""
        result = await self._post_rpc("tools/list", {})
        tools = result.get("tools", [])
        if not isinstance(tools, list):
            raise RuntimeError("External MCP tools/list response did not contain a tool list.")
        return [tool for tool in tools if isinstance(tool, dict)]

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Invoke a named tool on the external MCP server."""
        result = await self._post_rpc(
            "tools/call",
            {
                "name": name,
                "arguments": arguments or {},
            },
        )
        if result.get("isError"):
            raise RuntimeError(f"External MCP tool '{name}' returned an error result.")
        return result

    @staticmethod
    def _extract_structured_payload(result: dict[str, Any]) -> dict[str, Any]:
        structured = result.get("structuredContent")
        if isinstance(structured, dict):
            return structured

        for item in result.get("content", []):
            if isinstance(item, dict) and item.get("type") == "text":
                text = item.get("text", "")
                if isinstance(text, str) and text.strip().startswith("{"):
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        return parsed
        return {}

    async def search_guides(
        self,
        query: str,
        *,
        tool_name: str = "search_medical_guides",
        lang: str = "en",
        limit: int = 5,
    ) -> list[SearchResult]:
        """
        Query an external MCP guide-search tool and normalize items into SearchResult.

        Works out of the box with Health Vietnam's read-only `search_medical_guides`
        tool (`https://healthvietnam.com/mcp`) and any compatible JSON-returning
        guide search endpoint.
        """
        raw_result = await self.call_tool(
            tool_name,
            {
                "query": query,
                "lang": lang,
                "limit": limit,
            },
        )
        payload = self._extract_structured_payload(raw_result)
        items = payload.get("results") or payload.get("items") or []
        if not isinstance(items, list):
            return []

        search_results: list[SearchResult] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            if not title:
                continue
            url = item.get("url") or item.get("canonical_url")
            snippet = item.get("excerpt") or item.get("snippet") or item.get("description")
            search_results.append(
                SearchResult(
                    source_type=SourceType.WEB,
                    title=title,
                    url=str(url) if url else None,
                    snippet=str(snippet) if snippet else None,
                    retrieved_by=f"external_mcp:{tool_name}",
                    query_used=query,
                    metadata={
                        "endpoint": self.endpoint_url,
                        "lang": str(item.get("lang") or lang),
                        "topic": str(item["topic"]) if item.get("topic") is not None else None,
                    },
                )
            )
        return search_results
