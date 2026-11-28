from __future__ import annotations

import argparse
import copy
import json
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import jieba
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import ragas.metrics as ragas_metrics
from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from ragas import evaluate
from ragas.dataset_schema import EvaluationDataset, SingleTurnSample
from ragas.run_config import RunConfig
from rank_bm25 import BM25Okapi

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from windseek.llm.factory import chat_model, embed_model
from windseek.rag.hybrid_retrieval import HybridRetrievalService
from windseek.rag.vector_store import VectorStoreService
from windseek.utils.config_handler import chroma_conf, prompts_conf
from windseek.utils.path_tools import get_abs_path

DEFAULT_SAMPLES = ROOT / "eval" / "ragas_qa_samples.json"
DEFAULT_OUTPUT_DIR = ROOT / "eval" / "output"
METRIC_LABELS = {
    "context_precision": "上下文精确率",
    "context_recall": "上下文召回率",
    "context_utilization": "上下文利用率",
}
PLOT_METRIC_KEYS = ["context_precision", "context_recall", "context_utilization"]
EVAL_TOP_K = 3
METHOD_LABELS = {
    "vector": "向量检索",
    "keyword": "关键字检索",
    "hybrid_rerank": "混合检索+重排序",
}
METHOD_COLORS = {
    "vector": "#7FA2E8",
    "keyword": "#DDBA7A",
    "hybrid_rerank": "#6FB7A4",
}


@dataclass
class EvalArtifacts:
    dataset: EvaluationDataset
    result_df: pd.DataFrame
    summary: dict[str, float]
    records: list[dict]


class KeywordRetriever:
    def __init__(self, vector_store: VectorStoreService):
        self.vector_store = vector_store
        self.all_docs = self._load_all_docs()
        self.tokenized_corpus = [self._tokenize(doc.page_content) or ["_"] for doc in self.all_docs]
        self.bm25 = BM25Okapi(self.tokenized_corpus) if self.tokenized_corpus else None

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return [token.strip() for token in jieba.lcut(text or "") if token and token.strip()]

    def _load_all_docs(self) -> list[Document]:
        raw = self.vector_store.vector_store.get(include=["documents", "metadatas"])
        documents = raw.get("documents", []) if isinstance(raw, dict) else []
        metadatas = raw.get("metadatas", []) if isinstance(raw, dict) else []
        results: list[Document] = []
        for idx, content in enumerate(documents):
            if not content:
                continue
            metadata = metadatas[idx] if idx < len(metadatas) and metadatas[idx] else {}
            results.append(Document(page_content=content, metadata=metadata))
        return results

    def retrieve(self, query: str, k: int) -> list[Document]:
        if not self.bm25:
            return []
        query_tokens = self._tokenize(query)
        if not query_tokens:
            return []
        scores = self.bm25.get_scores(query_tokens)
        ranked_indices = sorted(range(len(scores)), key=lambda idx: scores[idx], reverse=True)[:k]
        return [self.all_docs[idx] for idx in ranked_indices]


class RagasComparisonRunner:
    def __init__(self):
        self.vector_store = VectorStoreService()
        self._ensure_vector_db()
        self.hybrid_service = HybridRetrievalService(self.vector_store)
        self.keyword_retriever = KeywordRetriever(self.vector_store)
        self.answer_chain = self._build_answer_chain()

    def _ensure_vector_db(self) -> None:
        count = self.vector_store.vector_store._collection.count()
        if count == 0:
            self.vector_store.load_document()

    @staticmethod
    def _build_answer_chain():
        prompt_path = get_abs_path(prompts_conf["rag_summarize_prompt_path"])
        prompt_text = Path(prompt_path).read_text(encoding="utf-8").strip()
        prompt = PromptTemplate.from_template(prompt_text)
        return prompt | chat_model | StrOutputParser()

    @staticmethod
    def format_context(docs: Iterable[Document]) -> str:
        chunks: list[str] = []
        for idx, doc in enumerate(docs, start=1):
            metadata = doc.metadata or {}
            chunks.append(
                f"【参考资料{idx}】：参考资料：{doc.page_content} | 参考元数据：{metadata}"
            )
        return "\n".join(chunks)

    def generate_answer(self, question: str, docs: list[Document]) -> str:
        context = self.format_context(docs)
        return self.answer_chain.invoke({"input": question, "context": context})

    def retrieve_vector(self, query: str) -> list[Document]:
        k = min(EVAL_TOP_K, chroma_conf.get("k", 10))
        return self.vector_store.vector_store.similarity_search(query, k=k)

    def retrieve_keyword(self, query: str) -> list[Document]:
        k = min(EVAL_TOP_K, chroma_conf.get("k", 10))
        return self.keyword_retriever.retrieve(query, k=k)

    def retrieve_hybrid_rerank(self, query: str) -> list[Document]:
        return self.hybrid_service.retrieve_bm25_rrf(query)[:EVAL_TOP_K]

    def build_single_turn_samples(
        self,
        qa_samples: list[dict],
        retrieve_fn: Callable[[str], list[Document]],
    ) -> tuple[list[SingleTurnSample], list[dict]]:
        dataset_rows: list[SingleTurnSample] = []
        records: list[dict] = []
        for qa in qa_samples:
            question = qa["question"]
            rewritten_query = question
            docs = retrieve_fn(rewritten_query)
            contexts = [doc.page_content for doc in docs]
            answer = self.generate_answer(question, docs)
            dataset_rows.append(
                SingleTurnSample(
                    user_input=question,
                    retrieved_contexts=contexts,
                    response=answer,
                    reference=qa["reference"],
                )
            )
            records.append(
                {
                    "sample_id": qa["id"],
                    "question": question,
                    "rewritten_query": rewritten_query,
                    "reference": qa["reference"],
                    "response": answer,
                    "retrieved_contexts": contexts,
                    "sources": [str((doc.metadata or {}).get("source", "")) for doc in docs],
                }
            )
        return dataset_rows, records

    @staticmethod
    def build_metrics():
        cp = copy.deepcopy(ragas_metrics.context_precision)
        cr = copy.deepcopy(ragas_metrics.context_recall)
        cu = copy.deepcopy(ragas_metrics.ContextUtilization())
        return [cp, cr, cu]

    def evaluate_mode(self, method_key: str, qa_samples: list[dict], max_workers: int) -> EvalArtifacts:
        retriever_map = {
            "vector": self.retrieve_vector,
            "keyword": self.retrieve_keyword,
            "hybrid_rerank": self.retrieve_hybrid_rerank,
        }
        rows, records = self.build_single_turn_samples(qa_samples, retriever_map[method_key])
        dataset = EvaluationDataset(samples=rows)
        result = evaluate(
            dataset,
            metrics=self.build_metrics(),
            llm=chat_model,
            embeddings=embed_model,
            run_config=RunConfig(timeout=180, max_retries=3, max_workers=max_workers),
            show_progress=True,
            raise_exceptions=True,
        )
        result_df = result.to_pandas()
        summary = {metric: float(np.nanmean(result[metric])) for metric in METRIC_LABELS}
        return EvalArtifacts(dataset=dataset, result_df=result_df, summary=summary, records=records)


def load_samples(samples_path: Path, limit: int | None = None) -> list[dict]:
    samples = json.loads(samples_path.read_text(encoding="utf-8"))
    if limit is not None:
        return samples[:limit]
    return samples


def save_json(path: Path, payload: dict | list) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def build_summary_table(artifacts_by_method: dict[str, EvalArtifacts]) -> pd.DataFrame:
    rows = []
    for method_key, artifacts in artifacts_by_method.items():
        row = {"method": METHOD_LABELS[method_key], "method_key": method_key}
        row.update(artifacts.summary)
        rows.append(row)
    return pd.DataFrame(rows)


def plot_comparison(summary_df: pd.DataFrame, output_path: Path, sample_count: int) -> None:
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    metric_keys = PLOT_METRIC_KEYS
    labels = [METRIC_LABELS[key] for key in metric_keys]
    method_keys = summary_df["method_key"].tolist()

    fig, ax_bar = plt.subplots(figsize=(14.2, 8.2), facecolor="white")
    x = np.arange(len(metric_keys))
    width = 0.22

    for idx, method_key in enumerate(method_keys):
        offset = (idx - 1) * width
        values = summary_df.loc[summary_df["method_key"] == method_key, metric_keys].iloc[0].astype(float).tolist()
        bars = ax_bar.bar(
            x + offset,
            values,
            width=width,
            label=METHOD_LABELS[method_key],
            color=METHOD_COLORS[method_key],
            edgecolor="white",
            linewidth=1.4,
            alpha=0.96,
        )
        for bar, value in zip(bars, values):
            ax_bar.text(
                bar.get_x() + bar.get_width() / 2,
                min(0.985, value + 0.02),
                f"{value:.3f}",
                ha="center",
                va="bottom",
                fontsize=10,
                color="#374151",
            )

    ax_bar.set_xticks(x)
    ax_bar.set_xticklabels(labels, fontsize=15)
    ax_bar.set_ylim(0.7, 1.02)
    ax_bar.set_yticks(np.arange(0.7, 1.01, 0.05))
    ax_bar.set_ylabel("指标得分", fontsize=19, color="#374151")
    ax_bar.set_title("", fontsize=16, color="#111827", pad=18)
    ax_bar.tick_params(axis="y", labelsize=15)
    ax_bar.grid(axis="y", color="#E5E7EB", linewidth=0.9)
    ax_bar.set_axisbelow(True)
    ax_bar.spines["top"].set_visible(False)
    ax_bar.spines["right"].set_visible(False)
    ax_bar.spines["left"].set_color("#D1D5DB")
    ax_bar.spines["bottom"].set_color("#D1D5DB")
    ax_bar.set_facecolor("#FFFFFF")

    handles, legend_labels = ax_bar.get_legend_handles_labels()
    legend = fig.legend(
        handles,
        legend_labels,
        loc="upper center",
        ncol=3,
        frameon=False,
        bbox_to_anchor=(0.5, 0.99),
        fontsize=19,
        handlelength=2.2,
        handleheight=1.4,
        borderpad=0.6,
        labelspacing=0.8,
        columnspacing=1.6,
    )
    for text in legend.get_texts():
        text.set_color("#111827")

    plt.savefig(output_path, dpi=240, bbox_inches="tight", facecolor="white")
    if output_path.suffix.lower() == ".png":
        plt.savefig(output_path.with_suffix(".svg"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


def enrich_details(method_key: str, artifacts: EvalArtifacts) -> pd.DataFrame:
    details_df = artifacts.result_df.copy()
    details_df.insert(0, "method_key", method_key)
    details_df.insert(1, "method", METHOD_LABELS[method_key])
    details_df.insert(2, "sample_id", [record["sample_id"] for record in artifacts.records])
    details_df.insert(3, "rewritten_query", [record["rewritten_query"] for record in artifacts.records])
    details_df.insert(4, "sources", ["\n".join(record["sources"]) for record in artifacts.records])
    return details_df


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="使用 RAGAS 对三种检索策略进行对比评估并生成综合图。")
    parser.add_argument("--samples", type=Path, default=DEFAULT_SAMPLES, help="评测样本 JSON 文件路径")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="输出目录")
    parser.add_argument("--limit", type=int, default=None, help="仅运行前 N 条样本，便于 smoke test")
    parser.add_argument("--max-workers", type=int, default=2, help="RAGAS 并发 worker 数")
    parser.add_argument("--plot-only", action="store_true", help="仅基于已有 summary 文件重绘图片，不重新评估")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.plot_only:
        summary_df = pd.read_csv(output_dir / "ragas_compare_summary.csv")
        summary_payload = json.loads((output_dir / "ragas_compare_summary.json").read_text(encoding="utf-8"))
        plot_comparison(summary_df, output_dir / "ragas_compare_plot.png", int(summary_payload["sample_count"]))
        print("\n图片已重绘：")
        print(output_dir / "ragas_compare_plot.png")
        return

    qa_samples = load_samples(args.samples, args.limit)
    runner = RagasComparisonRunner()

    artifacts_by_method: dict[str, EvalArtifacts] = {}
    for method_key in ("vector", "keyword", "hybrid_rerank"):
        print(f"\n========== 开始评估：{METHOD_LABELS[method_key]} ==========")
        artifacts_by_method[method_key] = runner.evaluate_mode(method_key, qa_samples, args.max_workers)

    summary_df = build_summary_table(artifacts_by_method)
    summary_df.to_csv(output_dir / "ragas_compare_summary.csv", index=False, encoding="utf-8-sig")

    details_df = pd.concat(
        [enrich_details(method_key, artifacts) for method_key, artifacts in artifacts_by_method.items()],
        ignore_index=True,
    )
    details_df.to_csv(output_dir / "ragas_compare_details.csv", index=False, encoding="utf-8-sig")

    summary_payload = {
        "sample_count": len(qa_samples),
        "metrics": METRIC_LABELS,
        "methods": METHOD_LABELS,
        "scores": {
            method_key: artifacts.summary for method_key, artifacts in artifacts_by_method.items()
        },
    }
    save_json(output_dir / "ragas_compare_summary.json", summary_payload)

    records_payload = {
        method_key: artifacts.records for method_key, artifacts in artifacts_by_method.items()
    }
    save_json(output_dir / "ragas_compare_records.json", records_payload)

    plot_comparison(summary_df, output_dir / "ragas_compare_plot.png", len(qa_samples))
    print("\n输出完成：")
    print(output_dir / "ragas_compare_summary.csv")
    print(output_dir / "ragas_compare_details.csv")
    print(output_dir / "ragas_compare_summary.json")
    print(output_dir / "ragas_compare_records.json")
    print(output_dir / "ragas_compare_plot.png")


if __name__ == "__main__":
    main()






