"""Bounded, read-only tool calls for Relay's trusted provider adapters."""

import json
from contextlib import asynccontextmanager


class McpToolUnavailable(RuntimeError):
    """The provider did not return usable data for an allowed tool."""


@asynccontextmanager
async def provider_mcp(endpoint, provider_token, allowed_tools):
    """Use a provider-issued token with a fixed endpoint and tool allowlist."""
    import anyio
    import httpx2
    from mcp import ClientSession, types
    from mcp.client.streamable_http import streamable_http_client

    with anyio.fail_after(25):
        async with httpx2.AsyncClient(
            headers={'Authorization': 'Bearer ' + provider_token}, timeout=8, trust_env=False
        ) as http:
            async with streamable_http_client(endpoint, http_client=http) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()

                    async def call(name, arguments):
                        if name not in allowed_tools:
                            raise McpToolUnavailable('The provider tool is unavailable.')
                        result = await session.call_tool(name, arguments)
                        if not isinstance(result, types.CallToolResult) or result.is_error:
                            raise McpToolUnavailable('The provider tool did not succeed.')
                        value = result.structured_content
                        if (
                            value is None
                            and len(result.content) == 1
                            and isinstance(result.content[0], types.TextContent)
                        ):
                            try:
                                value = json.loads(result.content[0].text)
                            except ValueError:
                                raise McpToolUnavailable('The provider returned an unrecognized result.') from None
                        if not isinstance(value, dict):
                            raise McpToolUnavailable('The provider returned an unrecognized result.')
                        return value

                    yield call
