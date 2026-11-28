import asyncio

from langchain_mcp_adapters.client import MultiServerMCPClient

from windseek.core.config import settings
from windseek.services.mcp_configs import MCPConfigs
from windseek.utils.logger_handler import logger

_mcp_tools_cache = None
_TAVILY_MCP_URL = "https://mcp.tavily.com/mcp/"


async def test_mcp_connection(entry: dict) -> list[str]:
    client = MultiServerMCPClient({entry["name"]: MCPConfigs.connection(entry)})
    tools = await asyncio.wait_for(client.get_tools(), timeout=15)
    return [tool.name for tool in tools]


def invalidate_mcp_tools() -> None:
    global _mcp_tools_cache
    _mcp_tools_cache = None


async def get_mcp_tools(server_id: str | None = None):
    """获取 MCP 工具列表；传入服务 ID 时只加载该服务。"""
    global _mcp_tools_cache
    if server_id is None and _mcp_tools_cache is not None:
        return _mcp_tools_cache

    entries = [
        item for item in MCPConfigs.list()
        if item.get("enabled", True) and (server_id is None or item.get("id") == server_id)
    ]
    if server_id is None and settings.TAVILY_API_KEY:
        entries.append({"name": "Tavily", "transport": "streamable_http", "url": _TAVILY_MCP_URL,
                        "headers": {"Authorization": f"Bearer {settings.TAVILY_API_KEY}"}})
    loaded = []
    for entry in entries:
        try:
            client = MultiServerMCPClient({entry["name"]: MCPConfigs.connection(entry)})
            loaded.extend(await asyncio.wait_for(client.get_tools(), timeout=15))
        except Exception as e:  # noqa: BLE001 - one failed server must not disable others
            logger.warning(f"[MCP] {entry['name']} 工具加载失败: {e}")
    if server_id is None:
        _mcp_tools_cache = loaded
        return _mcp_tools_cache
    return loaded
