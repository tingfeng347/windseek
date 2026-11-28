"""
混合检索服务
"""
import asyncio
import threading

import jieba
from langchain_core.documents import Document
from rank_bm25 import BM25Okapi
from sklearn.metrics.pairwise import cosine_similarity

from windseek.llm.factory import embed_model, reranker
from windseek.rag.vector_store import VectorStoreService
from windseek.utils.config_handler import chroma_conf
from windseek.utils.logger_handler import logger


class HybridRetrievalService:
    """混合检索服务"""

    def __init__(self, vector_store: VectorStoreService):
        self.vector_store = vector_store
        self.embed_model = embed_model
        self.reranker = reranker
        # 混合检索参数：向量召回 + BM25 + RRF + 重排序
        self.fusion_vector_k = chroma_conf.get("fusion_vector_k", 10)
        self.fusion_bm25_k = chroma_conf.get("fusion_bm25_k", 10)
        self.fusion_rrf_top_k = chroma_conf.get("fusion_rrf_top_k", 10)
        self.fusion_final_top_k = chroma_conf.get("fusion_final_top_k", 3)
        # Embedding API 最大输入长度限制
        self.max_embed_length = 8000
        self._bm25_lock = threading.Lock()
        self._bm25_doc_count = -1
        self._bm25_docs: list[Document] = []
        self._bm25_index: BM25Okapi | None = None

    def _doc_key(self, doc: Document) -> tuple[str, str]:
        source = doc.metadata.get("source", "") if doc.metadata else ""
        return source, doc.page_content[:120]

    def _tokenize(self, text: str) -> list[str]:
        return [t.strip() for t in jieba.lcut(text or "") if t and t.strip()]

    def _load_all_chunks_from_vector_db(self) -> list[Document]:
        """从向量库读取全部 chunk，供 BM25 使用"""
        try:
            raw = self.vector_store.vector_store.get(include=["documents", "metadatas"])
            documents = raw.get("documents", []) if isinstance(raw, dict) else []
            metadatas = raw.get("metadatas", []) if isinstance(raw, dict) else []

            all_docs: list[Document] = []
            for idx, content in enumerate(documents):
                if not content:
                    continue
                metadata = metadatas[idx] if idx < len(metadatas) and metadatas[idx] else {}
                all_docs.append(Document(page_content=content, metadata=metadata))
            return all_docs
        except Exception as e:  # noqa: BLE001 - 向量库读取失败时降级为无 BM25 候选
            logger.error(f"[混合检索-BM25] 加载向量库全量 chunk 失败: {e}")
            return []

    def _vector_doc_count(self) -> int:
        """快速获取 Chroma 当前文档数，用于 BM25 缓存失效判断。"""
        try:
            collection = getattr(self.vector_store.vector_store, "_collection", None)
            if collection is not None:
                return int(collection.count())
        except Exception:  # noqa: BLE001 - 计数失败时按未知数量处理
            logger.debug("[混合检索] 获取向量库文档数失败", exc_info=True)
        return -1

    def _get_bm25_index(self) -> tuple[list[Document], BM25Okapi | None]:
        current_count = self._vector_doc_count()
        if (
            self._bm25_index is not None
            and self._bm25_docs
            and current_count >= 0
            and current_count == self._bm25_doc_count
        ):
            return self._bm25_docs, self._bm25_index

        with self._bm25_lock:
            current_count = self._vector_doc_count()
            if (
                self._bm25_index is not None
                and self._bm25_docs
                and current_count >= 0
                and current_count == self._bm25_doc_count
            ):
                return self._bm25_docs, self._bm25_index

            all_docs = self._load_all_chunks_from_vector_db()
            if not all_docs:
                self._bm25_docs = []
                self._bm25_index = None
                self._bm25_doc_count = current_count
                return [], None

            corpus_tokens = [self._tokenize(doc.page_content) for doc in all_docs]
            corpus_tokens = [tokens if tokens else ["_"] for tokens in corpus_tokens]
            self._bm25_docs = all_docs
            self._bm25_index = BM25Okapi(corpus_tokens)
            self._bm25_doc_count = current_count if current_count >= 0 else len(all_docs)
            logger.info(f"[混合检索-BM25] 已构建缓存索引，共 {len(all_docs)} 个 chunk")
            return self._bm25_docs, self._bm25_index

    def invalidate_bm25_cache(self) -> None:
        """知识库发生增删改后显式失效 BM25 索引。"""
        with self._bm25_lock:
            self._bm25_doc_count = -1
            self._bm25_docs = []
            self._bm25_index = None

    def _bm25_retrieve(self, query: str, k: int) -> list[Document]:
        all_docs, bm25 = self._get_bm25_index()
        if not all_docs or bm25 is None:
            return []

        query_tokens = self._tokenize(query)
        if not query_tokens:
            return []

        scores = bm25.get_scores(query_tokens)

        ranked_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        top_indices = ranked_indices[:k]
        return [all_docs[i] for i in top_indices]

    def _rrf_fuse(self, vector_docs: list[Document], bm25_docs: list[Document], top_k: int = 10, rrf_k: int = 60) -> list[Document]:
        score_map: dict[tuple[str, str], float] = {}
        doc_map: dict[tuple[str, str], Document] = {}

        for rank, doc in enumerate(vector_docs, 1):
            key = self._doc_key(doc)
            score_map[key] = score_map.get(key, 0.0) + 1.0 / (rrf_k + rank)
            doc_map[key] = doc

        for rank, doc in enumerate(bm25_docs, 1):
            key = self._doc_key(doc)
            score_map[key] = score_map.get(key, 0.0) + 1.0 / (rrf_k + rank)
            doc_map[key] = doc

        ranked = sorted(score_map.items(), key=lambda x: x[1], reverse=True)
        return [doc_map[key] for key, _ in ranked[:top_k]]

    async def retrieve_async(self, user_question: str) -> list[Document]:
        """
        高并发异步混合检索：
        - 向量召回与 BM25 并行；
        - BM25/同步 Chroma 工作移出事件循环；
        - Reranker 使用原生异步 HTTP；
        - 回退 Embedding 使用异步 OpenAI-compatible 接口。
        """
        vector_k = self.fusion_vector_k
        bm25_k = self.fusion_bm25_k
        rrf_top_k = self.fusion_rrf_top_k
        final_top_k = self.fusion_final_top_k

        async def vector_retrieve() -> list[Document]:
            try:
                async_search = getattr(self.vector_store.vector_store, "asimilarity_search", None)
                if callable(async_search):
                    docs = await async_search(user_question, k=vector_k)
                else:
                    docs = await asyncio.to_thread(
                        self.vector_store.vector_store.similarity_search,
                        user_question,
                        k=vector_k,
                    )
                logger.info(f"[混合检索-Async] 向量召回 {len(docs)} 条（目标 {vector_k}）")
                return docs
            except Exception as e:  # noqa: BLE001 - 向量召回失败时降级为无向量候选
                logger.error(f"[混合检索-Async] 向量召回失败: {e}")
                return []

        async def bm25_retrieve() -> list[Document]:
            try:
                docs = await asyncio.to_thread(self._bm25_retrieve, user_question, bm25_k)
                logger.info(f"[混合检索-Async] BM25 召回 {len(docs)} 条（目标 {bm25_k}）")
                return docs
            except Exception as e:  # noqa: BLE001 - BM25 召回失败时降级为无 BM25 候选
                logger.error(f"[混合检索-Async] BM25 召回失败: {e}")
                return []

        vector_docs, bm25_docs = await asyncio.gather(
            vector_retrieve(),
            bm25_retrieve(),
        )

        if not vector_docs and not bm25_docs:
            logger.warning("[混合检索-Async] 无候选文档")
            return []

        fused_docs = self._rrf_fuse(vector_docs, bm25_docs, top_k=rrf_top_k)
        logger.info(f"[混合检索-Async] RRF 融合后 {len(fused_docs)} 条（目标 {rrf_top_k}）")
        if not fused_docs:
            return []

        candidate_texts = [doc.page_content[:self.max_embed_length] for doc in fused_docs]
        try:
            rerank_results = await self.reranker.rerank_async(user_question, candidate_texts)
            scored_docs = [
                (fused_docs[idx], score)
                for idx, score in rerank_results
                if 0 <= idx < len(fused_docs)
            ]
            top_docs = scored_docs[:final_top_k]
            logger.info(f"[混合检索-Async] 重排序后 Top-{len(top_docs)}（目标 {final_top_k}）")
            return [doc for doc, _ in top_docs]
        except Exception as e:  # noqa: BLE001 - Reranker 失败时回退到 Embedding 相似度
            logger.error(f"[混合检索-Async] Reranker 失败: {e}，回退异步 Embedding")

        try:
            question_emb, candidate_embs = await asyncio.gather(
                self.embed_model.aembed_query(user_question),
                self.embed_model.aembed_documents(candidate_texts),
            )
            similarities = cosine_similarity([question_emb], candidate_embs).flatten()
            scored_docs = [
                (fused_docs[i], float(similarities[i]))
                for i in range(len(fused_docs))
            ]
            scored_docs.sort(key=lambda x: x[1], reverse=True)
            return [doc for doc, _ in scored_docs[:final_top_k]]
        except Exception as fallback_e:  # noqa: BLE001 - 回退链路也失败时返回 RRF 融合结果
            logger.error(f"[混合检索-Async] 异步回退失败: {fallback_e}")
            return fused_docs[:final_top_k]
