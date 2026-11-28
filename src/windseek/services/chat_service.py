"""
聊天服务 - 集成原有的 RAG 和 Agent，支持流式输出
"""
import asyncio
import threading
import uuid
from collections.abc import AsyncGenerator
from typing import Any, ClassVar

from langchain_core.messages import HumanMessage, SystemMessage

from windseek.models.chat import ChatMessage, ChatSession
from windseek.services.knowledge_bases import KnowledgeBases


class ChatService:
    """聊天服务类"""

    _shared_rag_services: ClassVar[dict] = {}
    _rag_init_lock = threading.Lock()
    
    def __init__(self, user_id: int):
        self.user_id = user_id
    
    def _get_agent(self):
        """获取 Agent 实例（只使用全局单例，避免在事件循环内同步初始化）"""
        from windseek.agent.manager import agent_manager

        # 如果已经就绪，直接返回
        if agent_manager.is_ready():
            return agent_manager.get_agent()

        # 如果还在初始化，直接返回 None，让上层做降级处理
        if agent_manager.is_initializing():
            return None

        # 未初始化且也不在初始化状态，直接返回 None
        # （初始化逻辑由应用启动时的 warmup / warmup_async 负责）
        return None

    async def _get_agent_for(self, mcp_server_id: str | None = None):
        """按本次请求选择默认 Agent 或指定 MCP Agent。"""
        from windseek.agent.manager import agent_manager

        if mcp_server_id:
            return await agent_manager.get_agent_async(mcp_server_id)
        return self._get_agent()
    
    @classmethod
    def _init_rag_service_sync(cls, base_id: str):
        """在线程中初始化共享 RAG 服务。"""
        if base_id in cls._shared_rag_services:
            return cls._shared_rag_services[base_id]

        with cls._rag_init_lock:
            if base_id in cls._shared_rag_services:
                return cls._shared_rag_services[base_id]
            try:
                from windseek.rag.rag_service import RagSummarizeService
                from windseek.rag.vector_store import VectorStoreService
                cls._shared_rag_services[base_id] = RagSummarizeService(VectorStoreService(base_id))
            except Exception as e:  # noqa: BLE001 - RAG 为可选能力，加载失败时降级为无知识库
                print(f"⚠️ 加载 RAG 服务失败: {e}")
                return None
        return cls._shared_rag_services.get(base_id)

    async def _get_rag_service(self, base_id: str):
        """异步获取共享 RAG 服务，首次初始化不阻塞事件循环。"""
        if base_id in ChatService._shared_rag_services:
            return ChatService._shared_rag_services[base_id]
        return await asyncio.to_thread(ChatService._init_rag_service_sync, base_id)

    @classmethod
    def invalidate_rag_cache(cls, base_id: str = "default", remove: bool = False) -> None:
        """知识库变更后失效共享 RAG 的本地检索缓存。"""
        with cls._rag_init_lock:
            service = cls._shared_rag_services.pop(base_id, None) if remove else cls._shared_rag_services.get(base_id)
        if service is not None:
            service.hybrid_service.invalidate_bm25_cache()

    @staticmethod
    def _is_system_intent_by_rules(message: str) -> bool:
        """
        规则优先的系统意图判断：用于提升 hybrid 下系统问题识别稳定性。
        命中后优先走 Agent 本地工具链，避免误入知识库检索。
        """
        text = (message or "").strip().lower()
        if not text:
            return False

        strong_keywords = [
            "本系统", "这个系统", "系统里", "系统内",
            "知识库", "向量化", "问答助手", "用户管理", "knowledge", "windseek",
        ]
        return any(keyword in text for keyword in strong_keywords)

    async def create_session(self, title: str = "新对话", base_id: str = "default") -> ChatSession:
        """创建新会话"""
        KnowledgeBases.get(base_id)
        session_id = str(uuid.uuid4())[:8]
        session = await ChatSession.create(
            session_id=session_id,
            user_id=self.user_id,
            title=title
        )
        KnowledgeBases.bind_session(session_id, base_id)
        return session
    
    async def get_session(self, session_id: str) -> ChatSession | None:
        """获取会话"""
        return await ChatSession.filter(session_id=session_id, user_id=self.user_id).first()
    
    async def get_or_create_session(self, session_id: str | None = None, base_id: str = "default") -> ChatSession:
        """获取或创建会话"""
        if session_id:
            session = await self.get_session(session_id)
            if session:
                if KnowledgeBases.session_base(session_id) != base_id:
                    raise ValueError("会话已绑定其他知识库，请新建对话后切换")
                return session
            raise ValueError("会话不存在")
        return await self.create_session(base_id=base_id)
    
    async def get_sessions(self, limit: int = 20) -> list[ChatSession]:
        """获取用户的所有会话"""
        return await ChatSession.filter(user_id=self.user_id).order_by("-updated_at").limit(limit)
    
    async def delete_session(self, session_id: str) -> bool:
        """删除会话（硬删除，从数据库中彻底删除）"""
        session = await self.get_session(session_id)
        if session:
            # 先删除关联的消息
            await ChatMessage.filter(session=session).delete()
            # 再删除会话本身
            await session.delete()
            KnowledgeBases.unbind_session(session_id)
            return True
        return False
    
    async def add_message(self, session: ChatSession, role: str, content: str, tokens: int = 0) -> ChatMessage:
        """添加消息"""
        message = await ChatMessage.create(
            session=session,
            role=role,
            content=content,
            tokens=tokens
        )
        
        session.message_count += 1
        if session.message_count == 1 and role == "user":
            session.title = content[:20] + ("..." if len(content) > 20 else "")
        await session.save()
        
        return message
    
    async def get_history(self, session_id: str) -> list[ChatMessage]:
        """获取会话历史"""
        session = await self.get_session(session_id)
        if not session:
            return []
        return await ChatMessage.filter(session=session).order_by("created_at")

    @staticmethod
    def _build_limited_context(
        history: list[ChatMessage],
        max_rounds: int = 10,
        max_chars: int = 8000,
    ) -> str:
        """
        构造裁剪后的对话上下文：
        - 只保留最近 max_rounds 轮对话（user/assistant 视为一条消息，各自计入）
        - 总字符数不超过 max_chars，优先保留越新的消息
        """
        if not history:
            return ""

        # 先按时间正序取最近 N 条消息
        recent_history = history[-max_rounds:] if max_rounds > 0 else history

        # 从后往前累加，保证越新的内容优先保留
        parts = []
        total_len = 0
        for msg in reversed(recent_history):
            fragment = f"{msg.role}: {msg.content}"
            # 预留换行符长度
            fragment_len = len(fragment) + 1
            if max_chars > 0 and total_len + fragment_len > max_chars:
                break
            parts.append(fragment)
            total_len += fragment_len

        # 反转回来，保持时间正序
        return "\n".join(reversed(parts))

    @staticmethod
    def _message_content_to_text(content: Any) -> str:
        """兼容 OpenAI/LangChain 流式消息的文本与内容块格式。"""
        if isinstance(content, str):
            return content
        if not isinstance(content, list):
            return str(content or "")

        text_parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                text = item.get("text") or item.get("content")
                if text:
                    text_parts.append(str(text))
            elif item:
                text_parts.append(str(item))
        return "".join(text_parts)

    async def chat_stream(
        self, 
        message: str, 
        session_id: str | None = None,
        search_mode: str = "hybrid",
        image_data_url: str | None = None,
        document_text: str | None = None,
        attachment_name: str | None = None,
        document_truncated: bool = False,
        base_id: str = "default",
        mcp_server_id: str | None = None,
    ) -> AsyncGenerator[dict, None]:
        """
        流式聊天 - 只输出最终答案，不输出思考过程
        
        Args:
            message: 用户消息
            session_id: 会话ID
        
        Yields:
            dict: {
                "type": "content" | "done" | "session_id",
                "data": ...
            }
        """
        session = await self.get_or_create_session(session_id, base_id)
        
        # 先发送 session_id，确保前端能绑定到正确的会话
        yield {"type": "session_id", "data": session.session_id}
        
        # 附件只参与本次请求；数据库仅记录附件名称，不保存 Base64 或文件正文。
        stored_user_message = (
            f"{message}\n\n[附件：{attachment_name}]"
            if attachment_name
            else message
        )
        await self.add_message(session, "user", stored_user_message)
        
        final_answer = ""
        
        try:
            # 获取历史消息作为上下文（做长度裁剪，避免对话过长导致 RAG 变慢或超长）
            history = await self.get_history(session.session_id)
            context = self._build_limited_context(history)

            # === 聊天图片分析：仅使用 DeepSeek 多模态，不进入 RAG / Agent / Tavily ===
            if image_data_url:
                from windseek.llm.factory import chat_model

                multimodal_prompt = (
                    "你正在聊天界面中分析用户上传的图片。请以图片内容为主要证据，"
                    "结合用户当前问题回答；不要臆测图片中不可见的信息。\n\n"
                    f"最近对话上下文：\n{context}\n\n"
                    f"用户当前问题：{message}"
                )
                multimodal_messages = [
                    SystemMessage(content="你是windseek的多模态聊天助手。"),
                    HumanMessage(
                        content=[
                            {
                                "type": "image_url",
                                "image_url": {"url": image_data_url},
                            },
                            {"type": "text", "text": multimodal_prompt},
                        ]
                    ),
                ]

                async for chunk in chat_model.astream(multimodal_messages):
                    text = self._message_content_to_text(getattr(chunk, "content", ""))
                    if not text:
                        continue
                    final_answer += text
                    yield {"type": "content", "data": text}

                await self.add_message(session, "assistant", final_answer)
                yield {"type": "done", "data": None}
                return

            # === 聊天文档分析：提取正文后交给 DeepSeek，不进入 RAG / Agent / Tavily ===
            if document_text:
                from windseek.llm.factory import chat_model

                truncated_note = (
                    "\n注意：附件内容过长，以下仅包含前 100000 个字符。"
                    if document_truncated
                    else ""
                )
                document_prompt = (
                    "你正在聊天界面中分析用户上传的文档。请严格以附件正文为主要依据，"
                    "结合用户的问题进行总结、解释或问答；如果附件没有给出相关信息，请明确说明。\n\n"
                    f"附件名称：{attachment_name or '未命名附件'}{truncated_note}\n\n"
                    f"附件正文：\n{document_text}\n\n"
                    f"最近对话上下文：\n{context}\n\n"
                    f"用户当前问题：{message}"
                )
                document_messages = [
                    SystemMessage(content="你是windseek的文档分析助手。"),
                    HumanMessage(content=document_prompt),
                ]

                async for chunk in chat_model.astream(document_messages):
                    text = self._message_content_to_text(getattr(chunk, "content", ""))
                    if not text:
                        continue
                    final_answer += text
                    yield {"type": "content", "data": text}

                await self.add_message(session, "assistant", final_answer)
                yield {"type": "done", "data": None}
                return
            
            # === 根据检索模式选择不同处理逻辑 ===
            if search_mode == "hybrid":
                # 使用 RAG 知识库检索 / 或自动切换到实时网络检索
                rag_service = await self._get_rag_service(base_id)
                if rag_service is None:
                    raise RuntimeError("RAG 服务不可用")

                loop = asyncio.get_running_loop()

                # 单次路由：规则命中系统问题时零模型调用，否则仅做一次异步分类。
                if self._is_system_intent_by_rules(message):
                    route, rewritten_query = "SYSTEM", ""
                else:
                    route, rewritten_query = await rag_service.route_and_rewrite_async(message)

                if route == "SYSTEM":
                    agent = await self._get_agent_for(mcp_server_id)
                    full_message = (
                        "当前检索模式：混合检索（本地知识库）。\n"
                        "但该问题判定为系统内问题（windseek功能/页面/数据）。\n"
                        "请优先使用本地工具回答，不要走知识库向量检索。\n"
                        "问答助手不能打开界面、不能跳转页面、不能切换主题颜色；"
                        "如果用户提出这类请求，请直接明确说明不能打开或不能切换，不要调用或编造任何导航/主题类工具。\n"
                        "对于知识库文件等系统信息查询，不要补充“点击文件名跳转查看页面”或“前往某页面查看详情”之类的引导语。\n"
                        f"对话上下文：\n{context}\n\n用户当前问题：{message}"
                    )
                    if agent is not None:
                        async for event in agent.execute_stream(full_message, base_id):
                            if event.get("type") == "process":
                                yield event
                            elif event.get("type") == "answer_chunk":
                                text = str(event.get("data") or "")
                                if text:
                                    final_answer += text
                                    yield {"type": "content", "data": text}
                    else:
                        final_answer = "该问题属于系统内功能咨询，当前本地工具服务暂时不可用，请稍后再试。"
                        yield {"type": "content", "data": final_answer}

                    await self.add_message(session, "assistant", final_answer)
                    yield {"type": "done", "data": None}
                    return

                if route == "REALTIME":
                    agent = await self._get_agent_for(mcp_server_id)
                    full_message = (
                        "当前检索模式：混合检索（本地知识库），但用户问题被判定为需要实时更新的信息。\n"
                        "请不要使用本地知识库/向量检索相关工具，改为使用可用的网络 / 实时工具来获取最新数据并回答问题。\n\n"
                        f"对话上下文：\n{context}\n\n用户当前问题：{message}"
                    )
                    if agent is not None:
                        async for event in agent.execute_stream(full_message, base_id):
                            if event.get("type") == "process":
                                yield event
                            elif event.get("type") == "answer_chunk":
                                text = str(event.get("data") or "")
                                if text:
                                    final_answer += text
                                    yield {"type": "content", "data": text}
                    else:
                        final_answer = (
                            "当前问题需要实时更新的信息，但智能网络检索服务暂时不可用，请稍后再试。"
                        )
                        yield {"type": "content", "data": final_answer}

                elif route == "RETRIEVE":
                    retrieval_id = f"rag-{uuid.uuid4().hex[:8]}"
                    yield {
                        "type": "process",
                        "data": {
                            "id": retrieval_id,
                            "kind": "retrieval",
                            "phase": "start",
                            "source": "本地知识库",
                            "title": "正在检索本地知识库",
                            "input": {
                                "query": message,
                                "strategy": "并行向量召回 + BM25 缓存 + RRF + 异步 BGE Reranker",
                            },
                        },
                    }
                    started_at = loop.time()
                    try:
                        rag_input, retrieval_trace = await rag_service.prepare_rag_async(
                            message,
                            search_mode,
                            chat_context=context,
                            rewritten_query=rewritten_query,
                        )
                        yield {
                            "type": "process",
                            "data": {
                                "id": retrieval_id,
                                "kind": "retrieval",
                                "phase": "end",
                                "source": "本地知识库",
                                "title": "已完成本地知识库检索与重排序",
                                "output": retrieval_trace,
                                "duration_ms": round((loop.time() - started_at) * 1000),
                            },
                        }
                        async for text in rag_service.stream_rag_answer(rag_input):
                            final_answer += text
                            yield {"type": "content", "data": text}
                    except Exception as retrieval_error:
                        yield {
                            "type": "process",
                            "data": {
                                "id": retrieval_id,
                                "kind": "retrieval",
                                "phase": "error",
                                "source": "本地知识库",
                                "title": "本地知识库检索失败",
                                "output": str(retrieval_error),
                            },
                        }
                        raise

                else:  # DIRECT
                    async for text in rag_service.answer_direct_stream(message, chat_context=context):
                        final_answer += text
                        yield {"type": "content", "data": text}
            else:
                # 默认或 web 模式：优先走 Agent（可调用网络 / 工具），不强制使用知识库
                agent = await self._get_agent_for(mcp_server_id)

                full_message = (
                    "当前检索模式：网络检索（web）。请勿调用本地知识库/向量检索相关工具，"
                    "可以根据已有知识和可用的网络 / 工具回答用户问题。\n"
                    "注意：问答助手不能打开界面、不能跳转页面、不能切换主题颜色；"
                    "如果用户提出这类请求，请直接明确说明不能打开或不能切换，不要调用或编造任何导航/主题类工具。\n"
                    "对于知识库文件等系统信息查询，不要补充“点击文件名跳转查看页面”或“前往某页面查看详情”之类的引导语。\n\n"
                    f"对话上下文：\n{context}\n\n用户当前问题：{message}"
                )

                if agent is not None:
                    async for event in agent.execute_stream(full_message, base_id):
                        if event.get("type") == "process":
                            yield event
                        elif event.get("type") == "answer_chunk":
                            text = str(event.get("data") or "")
                            if text:
                                final_answer += text
                                yield {"type": "content", "data": text}
                else:
                    final_answer = "你好！我是 windseek 问答助手。\n\n抱歉，智能服务暂时不可用，请稍后再试。"
                    yield {"type": "content", "data": final_answer}
            
        except Exception as e:  # noqa: BLE001 - 流式响应边界需兜底，避免中断连接
            error_msg = f"抱歉，处理您的请求时出现错误：{e!s}"
            final_answer = error_msg
            yield {"type": "content", "data": error_msg}
        
        # 保存完整响应
        await self.add_message(session, "assistant", final_answer)
        
        # 发送完成标记
        yield {"type": "done", "data": None}
    
    @staticmethod
    async def get_chat_statistics(user_id: int):
        """获取聊天统计"""
        total_sessions = await ChatSession.filter(user_id=user_id).count()
        total_messages = await ChatMessage.filter(session__user_id=user_id).count()
        
        return {
            "total_sessions": total_sessions,
            "total_messages": total_messages
        }
