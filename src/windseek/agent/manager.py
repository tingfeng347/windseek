"""
Agent 管理器 - 全局单例，用于预热和复用 Agent
"""
import asyncio
import threading

from windseek.utils.logger_handler import logger


class AgentManager:
    """Agent 管理器 - 单例模式"""
    _instance = None
    _lock = threading.Lock()
    _agent = None
    _selected_agents = None
    _initialized = False
    _initializing = False
    _async_lock = None
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._selected_agents = {}
        return cls._instance
    
    def get_agent(self, mcp_server_id=None):
        """获取 Agent 实例（如果已初始化）"""
        if mcp_server_id:
            return self._selected_agents.get(mcp_server_id)
        if self._agent is not None:
            return self._agent
        return None
    
    def is_ready(self) -> bool:
        """检查 Agent 是否已准备好"""
        return self._initialized and self._agent is not None
    
    def is_initializing(self) -> bool:
        """检查 Agent 是否正在初始化"""
        return self._initializing
    
    async def warmup_async(self):
        """在 FastAPI 主事件循环中异步预热 Agent。"""
        if self._agent is not None or self._initializing:
            return

        if self._async_lock is None:
            self._async_lock = asyncio.Lock()

        async with self._async_lock:
            if self._agent is not None:
                return
            try:
                self._initializing = True
                logger.info("[AgentManager] 开始异步初始化 Agent...")
                from windseek.agent.react_agent import ReactAgent

                self._agent = await ReactAgent.create()
                self._initialized = True
                logger.info("[AgentManager] Agent 初始化完成")
            except Exception as e:  # noqa: BLE001 - 预热失败需记录并重置状态，供后续重试
                logger.error(f"[AgentManager] Agent 初始化失败: {e}")
                self._initialized = False
                self._agent = None
            finally:
                self._initializing = False

    async def refresh_async(self):
        """Replace cached agents after MCP configuration changes."""
        if self._async_lock is None:
            self._async_lock = asyncio.Lock()
        async with self._async_lock:
            try:
                from windseek.agent.react_agent import ReactAgent
                self._selected_agents = {}
                self._agent = await ReactAgent.create()
                self._initialized = True
            except Exception as exc:  # noqa: BLE001 - retain current agent on failure
                logger.error(f"[AgentManager] 刷新 MCP 工具失败: {exc}")

    async def get_agent_async(self, mcp_server_id=None):
        """获取默认 Agent 或按 MCP 服务筛选的 Agent。"""
        if not mcp_server_id:
            if self.is_ready():
                return self._agent
            await self.warmup_async()
            return self._agent

        cached = self._selected_agents.get(mcp_server_id)
        if cached is not None:
            return cached
        if self._async_lock is None:
            self._async_lock = asyncio.Lock()
        async with self._async_lock:
            cached = self._selected_agents.get(mcp_server_id)
            if cached is not None:
                return cached
            try:
                from windseek.agent.react_agent import ReactAgent
                agent = await ReactAgent.create(mcp_server_id)
                self._selected_agents[mcp_server_id] = agent
                return agent
            except Exception as exc:  # noqa: BLE001 - caller handles unavailable tools
                logger.error(f"[AgentManager] 初始化 MCP Agent 失败: {exc}")
                return None


# 全局单例实例
agent_manager = AgentManager()
