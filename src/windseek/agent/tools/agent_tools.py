from __future__ import annotations

import asyncio
import os
from collections.abc import Iterable
from contextvars import ContextVar
from pathlib import Path

from langchain_core.tools import tool

from windseek.services.knowledge_bases import KnowledgeBases
from windseek.utils.config_handler import chroma_conf

active_knowledge_base: ContextVar[str | None] = ContextVar("active_knowledge_base", default=None)


def _iter_knowledge_files(path: str, allowed_exts: Iterable[str]) -> list[Path]:
    if not os.path.exists(path):
        return []

    normalized_exts = {ext.lower().lstrip(".") for ext in allowed_exts}
    files: list[Path] = []
    for name in os.listdir(path):
        if name.startswith("."):  # 跳过 .md5_store.txt 一类的元数据文件
            continue
        file_path = Path(path) / name
        if not file_path.is_file():
            continue
        ext = file_path.suffix.lower().lstrip(".")
        if ext not in normalized_exts:
            continue
        files.append(file_path)

    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return files


def _get_knowledge_data_path() -> str:
    base_id = active_knowledge_base.get()
    if base_id is None:
        raise ValueError("知识库上下文未设置")
    return KnowledgeBases.data_path(base_id)


@tool(description="查询知识库中有多少个文件，并返回文件名称列表。")
async def query_knowledge_file_summary(limit: int = 50) -> str:
    """
    Args:
        limit: 返回的文件名数量，1-200
    """
    if limit <= 0:
        limit = 50
    limit = min(limit, 200)

    data_path = _get_knowledge_data_path()
    allowed_types = chroma_conf.get("allow_knowledge_file_type", ["txt", "pdf", "csv", "md"])

    files = await asyncio.to_thread(_iter_knowledge_files, data_path, allowed_types)
    total = len(files)
    selected = files[:limit]

    lines: list[str] = []
    lines.append(f"知识库当前共有 **{total}** 个文件。")
    lines.append(f"数据目录：`{data_path}`")
    lines.append("")

    if total == 0:
        lines.append("当前没有可用知识库文件。")
        return "\n".join(lines)

    lines.append(f"以下为最近文件（最多返回 {len(selected)} 个）：")
    for file_path in selected:
        lines.append(f"- {file_path.name}")

    if total > len(selected):
        lines.append(f"- 其余 {total - len(selected)} 个文件未展示，可提高 limit 查看更多。")
    return "\n".join(lines)
