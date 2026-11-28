from abc import ABC, abstractmethod

import httpx
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from windseek.core.config import settings
from windseek.utils.logger_handler import logger


class BaseModelFactory(ABC):
    @abstractmethod
    def generator(self) -> Embeddings | BaseChatModel | None:
        pass

class ChatModelFactory(BaseModelFactory):
    def generator(self) -> Embeddings | BaseChatModel | None:
        return ChatOpenAI(
            model=settings.CHAT_MODEL_NAME,
            api_key=settings.DEEPSEEK_API_KEY or "EMPTY",
            base_url=settings.CHAT_MODEL_BASE_URL,
        )


class EmbeddingsFactory(BaseModelFactory):
    def generator(self) -> Embeddings | BaseChatModel | None:
        return OpenAIEmbeddings(
            model=settings.EMBEDDING_MODEL_NAME,
            api_key=settings.EMBEDDING_API_KEY or "EMPTY",
            base_url=settings.EMBEDDING_MODEL_BASE_URL,
            check_embedding_ctx_length=False,
            chunk_size=10,
        )


class RerankerService:
    """Reranker 服务"""
    
    def __init__(self):
        self.api_url = settings.RERANKER_API_URL
        self.model = settings.RERANKER_MODEL
        self.token = settings.RERANKER_API_KEY
        self._async_client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0),
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
        )
        
        if not self.token:
            logger.warning("[Reranker] 未设置 RERANKER_API_KEY 环境变量，重排序功能可能无法使用")
    
    async def rerank_async(self, query: str, documents: list[str]) -> list[tuple[int, float]]:
        """异步重排序，复用连接池，避免阻塞 FastAPI 事件循环。"""
        if not self.token:
            logger.error("[Reranker] API token 未配置，无法进行重排序")
            return [(i, 0.0) for i in range(len(documents))]

        if not documents:
            return []

        payload = {
            "model": self.model,
            "query": query,
            "documents": documents,
        }
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }

        try:
            response = await self._async_client.post(
                self.api_url,
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            result = response.json()

            if isinstance(result, dict) and "results" in result:
                results = result["results"]
            elif isinstance(result, list):
                results = result
            else:
                logger.error(f"[Reranker] 返回格式异常: {result}")
                return [(i, 0.0) for i in range(len(documents))]

            scored_results = []
            for item in results:
                if not isinstance(item, dict):
                    continue
                idx = item.get("index", item.get("idx", 0))
                score = item.get("relevance_score", item.get("score", 0.0))
                scored_results.append((idx, float(score)))

            scored_results.sort(key=lambda x: x[1], reverse=True)
            logger.info(f"[Reranker] 异步完成 {len(documents)} 个文档重排序")
            return scored_results
        except httpx.HTTPError as e:
            logger.error(f"[Reranker] 异步 API 请求失败: {e}")
            return [(i, 0.0) for i in range(len(documents))]
        except Exception as e:  # noqa: BLE001 - 外部重排序服务异常时降级为原始顺序
            logger.error(f"[Reranker] 异步重排序失败: {e}")
            return [(i, 0.0) for i in range(len(documents))]

    async def aclose(self) -> None:
        await self._async_client.aclose()


class RerankerFactory:
    """Reranker 工厂类"""
    _instance: RerankerService | None = None
    
    @classmethod
    def generator(cls) -> RerankerService:
        if cls._instance is None:
            cls._instance = RerankerService()
        return cls._instance


chat_model = ChatModelFactory().generator()
embed_model = EmbeddingsFactory().generator()
reranker = RerankerFactory.generator()


async def close_model_clients() -> None:
    """关闭进程级异步 HTTP 客户端，释放 keep-alive 连接。"""
    await reranker.aclose()