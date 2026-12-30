"""Offline MCP integration check. Run with the isolated MCP interpreter."""
import asyncio
import sys
from pathlib import Path
from unittest.mock import patch

import httpx
from jsonschema import Draft202012Validator
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import postroom_mcp as bridge


async def check():
    params = StdioServerParameters(command=sys.executable, args=["-B", str(Path(bridge.__file__))])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            assert {t.name for t in tools} == set(bridge.routes)
            for tool in tools:
                Draft202012Validator.check_schema(tool.inputSchema)
            for key in ("postroom_post_jobs", "postroom_post_respond_mid_action"):
                result = await session.call_tool(key, {})
                assert result.isError
            result = await session.call_tool("postroom_post_settings_provider", {
                "provider": "composio", "confirm": True, "body": {"key": ["private-marker"]}
            })
            assert result.isError and "private-marker" not in str(result.content)
    assert bridge.validators["postroom_post_settings_provider"].is_valid({
        "provider": "composio", "confirm": True, "body": {"key": "fixture"}
    })
    def fake(request):
        assert request.headers["x-manager"] == "1"
        assert request.url.host == "127.0.0.1"
        return httpx.Response(200, json={"url": str(request.url)})
    with patch.object(bridge, "attachment", return_value=Path(__file__)):
        for key, (_, path, method, op) in bridge.routes.items():
            args = {"confirm": True}
            for item in op.get("parameters", []):
                args[item["name"]] = "demo"
            if path == "/media":
                args["filename"] = "fixture.jpg"
            elif "requestBody" in op:
                args["body"] = {}
            await bridge.invoke(key, args, httpx.MockTransport(fake))
    print(len(tools), "tools checked over stdio and mock transport")


if __name__ == "__main__":
    asyncio.run(check())
