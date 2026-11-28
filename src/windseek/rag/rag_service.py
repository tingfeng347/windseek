import json

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate

from windseek.llm.factory import chat_model
from windseek.rag.hybrid_retrieval import HybridRetrievalService
from windseek.rag.vector_store import VectorStoreService
from windseek.utils.config_handler import prompts_conf
from windseek.utils.logger_handler import logger
from windseek.utils.path_tools import get_abs_path


class RagSummarizeService:
    # 类变量缓存，所有实例共用
    _PROMPT_TEXT: str = None

    def __init__(self, vector_store: VectorStoreService):
        self.vector_store = vector_store
        self.hybrid_service = HybridRetrievalService(vector_store)
        self.prompt_text = self._load_prompt_text()
        self.prompt_template = PromptTemplate.from_template(self.prompt_text)
        self.model = chat_model
        self.chain = self._init_chain()

        self.route_rewrite_prompt = PromptTemplate.from_template(
            "请为用户问题选择处理路径，并在需要本地知识库检索时同时生成简洁检索词。\n"
            "路径只能是 SYSTEM / REALTIME / RETRIEVE / DIRECT。\n"
            "SYSTEM：系统本身功能、知识库文件等内部事项；\n"
            "REALTIME：当前/最新/实时外部数据；\n"
            "RETRIEVE：本地法规、预案、指定文档、内部资料；\n"
            "DIRECT：普通常识、解释、写作。\n"
            "严格只输出 JSON，不要 Markdown："
            '{{"route":"RETRIEVE","rewritten_query":"适合检索的简洁词"}}。\n'
            "非 RETRIEVE 时 rewritten_query 设为空字符串。\n\n"
            "用户问题：{query}"
        )
        self.route_rewrite_chain = self.route_rewrite_prompt | self.model | StrOutputParser()

        # 不检索时的直接回答链：供 hybrid 模式下的通用问题直接回答
        self.direct_answer_prompt = PromptTemplate.from_template(
            "你是 windseek 的问答助手。\n"
            "请直接根据已有知识回答用户问题，不要引用本地知识库、不要虚构参考资料。\n"
            "如果提供了对话上下文，可适度参考；若无必要，不要重复上下文。\n"
            "请仅用中文回答，简洁、准确、自然。\n\n"
            "对话上下文：\n{chat_context}\n\n"
            "用户问题：{query}"
        )
        self.direct_answer_chain = (
            self.direct_answer_prompt | self.model | StrOutputParser()
        )

    def _load_prompt_text(self) -> str:
        if self._PROMPT_TEXT is not None:
            # 避免重复创建对象的重复读文件加载，从缓存读取
            return self._PROMPT_TEXT

        path = get_abs_path(prompts_conf["rag_summarize_prompt_path"])
        try:
            with open(path, "r", encoding="utf-8") as f:
                prompt_text = f.read().strip()
        except PermissionError:
            logger.error(f"无权限读取提示词文件：{path}")
            raise PermissionError(f"无权限读取提示词文件：{path}")
        except UnicodeDecodeError:
            logger.error(f"提示词文件编码错误（需UTF-8）：{path}")
            raise ValueError(f"提示词文件编码错误（需UTF-8）：{path}")
        except OSError as e:
            logger.error(f"读取提示词文件失败：{e!s}")
            raise RuntimeError(f"读取提示词文件失败：{e!s}")

        if not prompt_text:
            logger.error(f"提示词文件内容为空：{path}")
            raise ValueError(f"提示词文件内容为空：{path}")

        # 记录缓存
        self._PROMPT_TEXT = prompt_text
        return prompt_text

    def _init_chain(self):
        chain = self.prompt_template | self.model | StrOutputParser()
        return chain

    async def route_and_rewrite_async(self, query: str) -> tuple[str, str]:
        """一次模型调用同时完成路由和检索 query 改写。"""
        try:
            result = await self.route_rewrite_chain.ainvoke({"query": query})
            raw = str(result or "").strip()
            if raw.startswith("```"):
                raw = raw.strip("`")
                if raw.lower().startswith("json"):
                    raw = raw[4:].strip()
            data = json.loads(raw)
            route = str(data.get("route") or "").strip().upper()
            rewritten = str(data.get("rewritten_query") or "").strip()
            if route not in {"SYSTEM", "REALTIME", "RETRIEVE", "DIRECT"}:
                raise ValueError(f"未知路由: {route}")
            if route == "RETRIEVE" and not rewritten:
                rewritten = query
            return route, rewritten
        except Exception as e:  # noqa: BLE001 - 模型路由失败时统一降级为知识库检索
            logger.warning(f"[RAG] 合并路由/改写失败，默认执行知识库检索：{e}")
            return "RETRIEVE", query

    async def answer_direct_stream(self, query: str, chat_context: str = ""):
        async for chunk in self.direct_answer_chain.astream({
            "query": query,
            "chat_context": chat_context.strip() if chat_context else "无",
        }):
            if chunk:
                yield str(chunk)

    async def prepare_rag_async(
        self,
        query: str,
        search_mode: str,
        chat_context: str = "",
        rewritten_query: str = "",
    ) -> tuple[dict, dict]:
        """异步完成查询改写与混合检索，返回生成链输入和检索轨迹。"""
        rewritten_query = rewritten_query.strip() or query
        logger.info(f"[RAG] 异步查询改写后的内容为：{rewritten_query}")
        context_docs = await self.hybrid_service.retrieve_async(rewritten_query)

        context = ""
        if chat_context and chat_context.strip():
            context += f"【对话上下文（参考资料）】：\n{chat_context.strip()}\n"

        sources = []
        for counter, doc in enumerate(context_docs, 1):
            context += f"【参考资料{counter}】：参考资料：{doc.page_content} | 参考元数据：{doc.metadata}\n"
            source = doc.metadata.get("source") or doc.metadata.get("file_path") or "未知来源"
            sources.append({
                "source": str(source),
                "preview": doc.page_content[:260].replace("\n", " ").strip(),
            })

        input_dict = {
            "input": query,
            "context": context,
        }
        trace = {
            "query": query,
            "rewritten_query": rewritten_query,
            "strategy": "并行向量召回 + BM25 缓存 + RRF + 异步 BGE Reranker",
            "result_count": len(context_docs),
            "sources": sources,
        }
        return input_dict, trace

    async def stream_rag_answer(self, input_dict: dict):
        """对已准备好的 RAG 上下文进行真正的异步 token 流式生成。"""
        async for chunk in self.chain.astream(input_dict):
            if chunk:
                yield str(chunk)
