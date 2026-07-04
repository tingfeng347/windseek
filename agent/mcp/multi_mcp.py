from langchain_mcp_adapters.client import MultiServerMCPClient
from app.core.config import settings
from utils.logger_handler import logger

mcp_client = MultiServerMCPClient(
    {
        "WebSearch": {
            "transport": "streamable_http",
            "url": "https://dashscope.aliyuncs.com/api/v1/mcps/WebSearch/mcp",
            "headers": {"Authorization": f"Bearer {settings.DASHSCOPE_API_KEY}"},
        }
    }
)

_mcp_tools_cache = None


async def get_mcp_tools():
    """获取 MCP 工具列表"""
    global _mcp_tools_cache
    if _mcp_tools_cache is not None:
        return _mcp_tools_cache

    try:
        _mcp_tools_cache = await mcp_client.get_tools()
    except Exception as e:
        logger.warning(f"[MCP] 工具加载失败，已跳过 MCP 工具: {e}")
        _mcp_tools_cache = []
    return _mcp_tools_cache
