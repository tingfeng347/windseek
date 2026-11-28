"""
知识库服务 - 文件扫描、MD5 记录、向量删除与向量库维护。

与 HTTP 层解耦：路由只负责参数校验和响应封装，这里负责实际的文件与向量操作。
"""
import os
import shutil
import sqlite3

from langchain_chroma import Chroma

from windseek.services.knowledge_bases import KnowledgeBases
from windseek.utils.config_handler import chroma_conf
from windseek.utils.file_handler import get_file_md5_hex


class KnowledgeService:
    """知识库文件与向量数据的业务逻辑。"""

    @staticmethod
    def allowed_types() -> tuple[str, ...]:
        """允许入库的文件扩展名。"""
        return tuple(chroma_conf.get("allow_knowledge_file_type", ["txt", "pdf", "csv", "md"]))

    @staticmethod
    def get_data_path(base_id: str = "default") -> str:
        """知识库文件目录。"""
        return KnowledgeBases.data_path(base_id)

    @staticmethod
    def get_chroma_path(base_id: str = "default") -> str:
        """向量库持久化目录。"""
        return KnowledgeBases.chroma_path(base_id)

    @staticmethod
    def get_md5_store_path(base_id: str = "default") -> str:
        """MD5 记录文件路径。"""
        return KnowledgeBases.md5_path(base_id)

    @staticmethod
    def get_vectorized_md5_list(base_id: str = "default") -> list[str]:
        """获取已向量化文件的 MD5 列表。"""
        md5_path = KnowledgeService.get_md5_store_path(base_id)
        if not os.path.exists(md5_path):
            return []
        with open(md5_path, "r", encoding="utf-8") as f:
            return [line.strip() for line in f if line.strip()]

    @staticmethod
    def copy_upload_to_path(src, filepath: str) -> None:
        """把上传的流分块写入目标文件。"""
        with open(filepath, "wb") as dst:
            shutil.copyfileobj(src, dst, length=1024 * 1024)

    @staticmethod
    def collect_files(
        data_path: str,
        allowed_types: tuple[str, ...],
        vectorized_md5_list: list[str],
    ) -> list[dict]:
        """扫描知识库目录，返回文件信息列表（含 MD5 与是否已向量化）。"""
        files = []
        if not os.path.exists(data_path):
            return files

        vectorized_set = set(vectorized_md5_list)
        for filename in os.listdir(data_path):
            if filename.startswith("."):  # 跳过 .md5_store.txt 一类的元数据文件
                continue
            filepath = os.path.join(data_path, filename)
            if os.path.isdir(filepath):
                continue
            ext = filename.split('.')[-1].lower() if '.' in filename else ''
            if ext not in allowed_types:
                continue
            stat = os.stat(filepath)
            md5 = get_file_md5_hex(filepath) or ""
            files.append({
                "name": filename,
                "size": stat.st_size,
                "modified_time": stat.st_mtime,
                "md5": md5,
                "is_vectorized": bool(md5 and md5 in vectorized_set),
                "type": '.' + ext if ext else '',
            })
        files.sort(key=lambda x: x["modified_time"], reverse=True)
        return files

    @staticmethod
    def remove_md5_from_store(md5_to_remove: str, base_id: str = "default") -> None:
        """从 MD5 记录文件中删除指定 MD5。"""
        md5_path = KnowledgeService.get_md5_store_path(base_id)
        if not os.path.exists(md5_path):
            return

        with open(md5_path, "r", encoding="utf-8") as f:
            md5_list = [line.strip() for line in f if line.strip()]

        md5_list = [md5 for md5 in md5_list if md5 != md5_to_remove]

        with open(md5_path, "w", encoding="utf-8") as f:
            f.writelines(md5 + "\n" for md5 in md5_list)

    @staticmethod
    def delete_vectors_by_source(filepath: str, base_id: str = "default") -> int:
        """
        从向量数据库中删除指定文件的向量数据。

        优化点：
        1. 不加载 Embedding 模型（仅做元数据操作）。
        2. 尝试多种路径格式（绝对/相对）以防止路径不匹配导致的删除失败。
        3. 直接使用 delete(where=...) 避免先查询后删除。
        """
        try:
            chroma_path = KnowledgeService.get_chroma_path(base_id)
            if not os.path.exists(chroma_path):
                return 0

            # 仅进行元数据/ID 操作时 embedding_function 可以为 None，避免加载模型
            vector_store = Chroma(
                collection_name=chroma_conf["collection_name"],
                embedding_function=None,
                persist_directory=chroma_path,
            )

            collection = vector_store._collection

            abs_path = os.path.abspath(filepath)
            rel_path = os.path.relpath(filepath, start=os.getcwd())
            deleted_count = 0
            try:
                target_ids = []
                results_abs = collection.get(where={"source": abs_path})
                if results_abs and results_abs['ids']:
                    target_ids.extend(results_abs['ids'])

                # 防止入库时存的是相对路径
                if rel_path != abs_path:
                    results_rel = collection.get(where={"source": rel_path})
                    if results_rel and results_rel['ids']:
                        target_ids.extend(results_rel['ids'])

                target_ids = list(set(target_ids))

                if target_ids:
                    collection.delete(ids=target_ids)
                    deleted_count = len(target_ids)
                    print(f"已删除向量数据: {deleted_count} 条 (Source: {filepath})")
                else:
                    print(f"未找到相关向量数据: {filepath}")

            except Exception as e:  # noqa: BLE001 - 删除向量失败时记录并继续清理文件
                print(f"执行删除操作失败: {e}")

            return deleted_count

        except Exception as e:  # noqa: BLE001 - 向量库不可用时降级为不删除向量
            print(f"连接向量库失败: {e!s}")
            return 0

    @staticmethod
    def delete_file_sync(filepath: str, base_id: str = "default") -> int:
        """删除文件对应的向量、MD5 记录和文件本身，返回删除的向量条数。"""
        file_md5 = get_file_md5_hex(filepath) or ""
        deleted_vectors = KnowledgeService.delete_vectors_by_source(filepath, base_id)
        if file_md5:
            KnowledgeService.remove_md5_from_store(file_md5, base_id)
        os.remove(filepath)
        return deleted_vectors

    @staticmethod
    def count_files(data_path: str, allowed_types: tuple[str, ...]) -> int:
        """统计目录下允许类型的文件数量。"""
        count = 0
        if os.path.exists(data_path):
            for filename in os.listdir(data_path):
                if filename.startswith("."):  # 跳过 .md5_store.txt 一类的元数据文件
                    continue
                filepath = os.path.join(data_path, filename)
                ext = filename.split('.')[-1].lower() if '.' in filename else ''
                if os.path.isfile(filepath) and ext in allowed_types:
                    count += 1
        return count

    @staticmethod
    def knowledge_stats_sync(
        data_path: str,
        chroma_path: str,
        allowed_types: tuple[str, ...],
        base_id: str = "default",
    ) -> tuple[int, int, int, int]:
        """返回 (文件数, 文件总大小, 已向量化数, 向量库占用字节数)。"""
        file_count = 0
        total_size = 0
        if os.path.exists(data_path):
            for filename in os.listdir(data_path):
                if filename.startswith("."):  # 跳过 .md5_store.txt 一类的元数据文件
                    continue
                filepath = os.path.join(data_path, filename)
                ext = filename.split('.')[-1].lower() if '.' in filename else ''
                if os.path.isfile(filepath) and ext in allowed_types:
                    file_count += 1
                    total_size += os.path.getsize(filepath)

        vectorized_count = len(KnowledgeService.get_vectorized_md5_list(base_id))

        chroma_size = 0
        if os.path.exists(chroma_path):
            for dirpath, _, filenames in os.walk(chroma_path):
                for filename in filenames:
                    chroma_size += os.path.getsize(os.path.join(dirpath, filename))
        return file_count, total_size, vectorized_count, chroma_size

    @staticmethod
    def optimize_vector_db_sync(chroma_path: str) -> int | None:
        """VACUUM 向量库 SQLite，返回压缩后的字节数（库不存在返回 None）。"""
        sqlite_path = os.path.join(chroma_path, "chroma.sqlite3")
        if not os.path.exists(sqlite_path):
            return None
        with sqlite3.connect(sqlite_path) as conn:
            conn.execute("VACUUM")

        new_size = 0
        for dirpath, _, filenames in os.walk(chroma_path):
            for filename in filenames:
                new_size += os.path.getsize(os.path.join(dirpath, filename))
        return new_size
