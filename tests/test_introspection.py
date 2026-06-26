"""Lock in the MCP 'self-description' that clients discover.

See docs/MCP_INTROSPECTION.md: a client learns the server identity from `initialize`
(serverInfo.name) and the tool surface from `tools/list` (name + description +
inputSchema). The tool description IS the function docstring. These tests assert
exactly that, so a refactor can't silently drop or rename the tool.
"""

import asyncio

import notify_mcp


def _list_tools():
    return asyncio.run(notify_mcp.mcp.list_tools())


def test_server_identity_name():
    # initialize -> serverInfo.name comes from FastMCP("notify")
    assert notify_mcp.mcp.name == "notify"


def test_exposes_single_send_notification_tool():
    tools = _list_tools()
    names = [t.name for t in tools]
    assert names == ["send_notification"]


def test_tool_description_is_the_docstring():
    (tool,) = _list_tools()
    # The description handed to the client is the function's docstring verbatim.
    assert tool.description == notify_mcp.send_notification.__doc__
    # And it carries the key usage guidance the AI relies on.
    assert "phone" in tool.description.lower()
    assert "telegram" in tool.description.lower()


def test_tool_input_schema_matches_signature():
    (tool,) = _list_tools()
    schema = tool.inputSchema
    props = schema["properties"]
    assert set(props) == {"message", "title", "tag"}
    # Only `message` is required; title/tag have defaults.
    assert schema["required"] == ["message"]
    assert props["tag"]["default"] == "default"
    assert props["title"]["default"] == ""
