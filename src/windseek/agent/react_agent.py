import json
import time

from langchain.agents import create_agent
from langchain_core.messages import ToolMessage

from windseek.agent.mcp.multi_mcp import get_mcp_tools
from windseek.agent.tools.agent_tools import (
    active_knowledge_base,
    query_knowledge_file_summary,
)
from windseek.agent.tools.middleware import log_before_model, monitor_tool
from windseek.llm.factory import chat_model
from windseek.utils.logger_handler import logger
from windseek.utils.prompt_loader import load_system_prompt


class ReactAgent:
    def __init__(self, mcp_tools=None):
        # 获取自定义工具
        custom_tools = [
            query_knowledge_file_summary,
        ]
        
        mcp_tools = mcp_tools or []
        
        # 记录加载的工具数量
        logger.info(f"[ReactAgent]加载了 {len(custom_tools)} 个自定义工具")
        logger.info(f"[ReactAgent]加载了 {len(mcp_tools)} 个 MCP 工具")
        
        # 合并所有工具
        all_tools = custom_tools + mcp_tools
        self.agent = create_agent(
            model=chat_model,
            system_prompt=load_system_prompt(),
            tools=all_tools,
            middleware=[monitor_tool, log_before_model],
        )

    @classmethod
    async def create(cls, mcp_server_id: str | None = None):
        return cls(await get_mcp_tools(mcp_server_id))

    @staticmethod
    def _tool_meta(name: str) -> tuple[str, str]:
        """将内部工具名转换成适合前端展示的来源与标题。"""
        labels = {
            "tavily_search": ("tavily-mcp", "搜索网络"),
            "tavily_extract": ("tavily-mcp", "提取网页内容"),
            "tavily_crawl": ("tavily-mcp", "抓取网站"),
            "tavily_map": ("tavily-mcp", "分析网站结构"),
            "tavily_research": ("tavily-mcp", "执行深度研究"),
            "query_knowledge_file_summary": ("系统工具", "查询知识库文件"),
        }
        return labels.get(name, ("工具", name))

    @staticmethod
    def _content_to_text(content) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict):
                    text = item.get("text") or item.get("content")
                    if text:
                        parts.append(str(text))
                elif item:
                    parts.append(str(item))
            return "\n".join(parts)
        return str(content or "")

    @staticmethod
    def _preview(value, max_chars: int = 4000) -> str:
        if isinstance(value, str):
            text = value
        else:
            try:
                text = json.dumps(value, ensure_ascii=False, indent=2, default=str)
            except (TypeError, ValueError):
                text = str(value)
        if len(text) > max_chars:
            return text[:max_chars] + "\n…（结果已截断）"
        return text

    async def execute_stream(self, query, base_id: str = "default"):
        """
        真异步双流：
        - messages：直接转发模型 token；
        - updates：转发工具调用开始/结束事件。
        """
        input_dict = {
            "messages": [
                {"role": "user", "content": query},
            ]
        }

        started_at: dict[str, float] = {}
        tool_names: dict[str, str] = {}
        streamed_answer = False

        token = active_knowledge_base.set(base_id)
        try:
            async for event in self._execute_stream_inner(input_dict, started_at, tool_names, streamed_answer):
                yield event
        finally:
            active_knowledge_base.reset(token)

    async def _execute_stream_inner(self, input_dict, started_at, tool_names, streamed_answer):
        async for event in self.agent.astream(
            input_dict,
            stream_mode=["messages", "updates"],
            context={"report": False},
        ):
            if not isinstance(event, tuple) or len(event) != 2:
                continue

            mode, payload = event

            if mode == "messages":
                if not isinstance(payload, tuple) or len(payload) != 2:
                    continue
                message, metadata = payload
                if not isinstance(metadata, dict) or metadata.get("langgraph_node") != "model":
                    continue

                text = self._content_to_text(getattr(message, "content", ""))
                if text:
                    streamed_answer = True
                    yield {"type": "answer_chunk", "data": text}
                continue

            if mode != "updates" or not isinstance(payload, dict):
                continue

            model_payload = payload.get("model")
            if isinstance(model_payload, dict):
                for message in model_payload.get("messages", []) or []:
                    tool_calls = getattr(message, "tool_calls", None) or []
                    for tool_call in tool_calls:
                        call_id = str(tool_call.get("id") or f"tool-{time.time_ns()}")
                        name = str(tool_call.get("name") or "tool")
                        source, action = self._tool_meta(name)
                        started_at[call_id] = time.perf_counter()
                        tool_names[call_id] = name
                        yield {
                            "type": "process",
                            "data": {
                                "id": call_id,
                                "kind": "tool",
                                "phase": "start",
                                "source": source,
                                "title": f"正在调用 {source} · {action}",
                                "tool_name": name,
                                "input": tool_call.get("args") or {},
                            },
                        }

                    # 少数 provider 不产生 messages token 流时，用最终消息兜底。
                    if not tool_calls and not streamed_answer:
                        text = self._content_to_text(getattr(message, "content", ""))
                        if text:
                            streamed_answer = True
                            yield {"type": "answer_chunk", "data": text}

            tools_payload = payload.get("tools")
            if isinstance(tools_payload, dict):
                for message in tools_payload.get("messages", []) or []:
                    if not isinstance(message, ToolMessage):
                        continue
                    call_id = str(getattr(message, "tool_call_id", "") or f"tool-{time.time_ns()}")
                    name = str(getattr(message, "name", "") or tool_names.get(call_id, "tool"))
                    source, action = self._tool_meta(name)
                    duration_ms = None
                    if call_id in started_at:
                        duration_ms = round((time.perf_counter() - started_at[call_id]) * 1000)
                    yield {
                        "type": "process",
                        "data": {
                            "id": call_id,
                            "kind": "tool",
                            "phase": "end",
                            "source": source,
                            "title": f"已完成 {source} · {action}",
                            "tool_name": name,
                            "output": self._preview(getattr(message, "content", "")),
                            "duration_ms": duration_ms,
                        },
                    }
