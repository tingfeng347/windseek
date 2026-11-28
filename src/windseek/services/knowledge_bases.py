"""Knowledge base catalog and storage paths. The default entry preserves legacy data."""
import json
import os
import shutil
import threading
import uuid
from pathlib import Path

from windseek.utils.config_handler import chroma_conf
from windseek.utils.path_tools import get_abs_path


class KnowledgeBases:
    _lock = threading.RLock()
    _catalog = Path(get_abs_path("data/knowledge_bases.json"))
    _sessions = Path(get_abs_path("data/knowledge_session_bindings.json"))
    DEFAULT = "default"

    @classmethod
    def _read(cls) -> list[dict]:
        if not cls._catalog.exists():
            return []
        return json.loads(cls._catalog.read_text(encoding="utf-8"))

    @classmethod
    def _write(cls, entries: list[dict]) -> None:
        cls._catalog.parent.mkdir(parents=True, exist_ok=True)
        temporary = cls._catalog.with_suffix(".tmp")
        temporary.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, cls._catalog)

    @classmethod
    def list(cls) -> list[dict]:
        with cls._lock:
            return [{"id": cls.DEFAULT, "name": "默认知识库"}, *cls._read()]

    @classmethod
    def get(cls, base_id: str) -> dict:
        entry = next((item for item in cls.list() if item["id"] == base_id), None)
        if entry is None:
            raise ValueError("知识库不存在")
        return entry

    @classmethod
    def create(cls, name: str) -> dict:
        name = name.strip()
        if not name or len(name) > 80:
            raise ValueError("知识库名称长度需为 1-80 个字符")
        with cls._lock:
            if any(item["name"] == name for item in cls.list()):
                raise ValueError("知识库名称已存在")
            entry = {"id": uuid.uuid4().hex, "name": name}
            entries = cls._read()
            entries.append(entry)
            cls._write(entries)
            return entry

    @classmethod
    def rename(cls, base_id: str, name: str) -> dict:
        name = name.strip()
        if not name or len(name) > 80 or base_id == cls.DEFAULT:
            raise ValueError("无法修改该知识库")
        with cls._lock:
            entries = cls._read()
            if any(item["name"] == name and item["id"] != base_id for item in cls.list()):
                raise ValueError("知识库名称已存在")
            entry = next((item for item in entries if item["id"] == base_id), None)
            if entry is None:
                raise ValueError("知识库不存在")
            entry["name"] = name
            cls._write(entries)
            return entry

    @classmethod
    def delete(cls, base_id: str) -> None:
        if base_id == cls.DEFAULT:
            raise ValueError("默认知识库不能删除")
        with cls._lock:
            entries = cls._read()
            if not any(item["id"] == base_id for item in entries):
                raise ValueError("知识库不存在")
            bindings = json.loads(cls._sessions.read_text(encoding="utf-8")) if cls._sessions.exists() else {}
            if base_id in bindings.values():
                raise ValueError("该知识库仍有关联对话，请先删除这些对话")
            data_path = cls.data_path(base_id)
            chroma_path = cls.chroma_path(base_id)
            cls._write([item for item in entries if item["id"] != base_id])
            shutil.rmtree(data_path, ignore_errors=True)
            shutil.rmtree(chroma_path, ignore_errors=True)

    @classmethod
    def session_base(cls, session_id: str) -> str:
        with cls._lock:
            bindings = json.loads(cls._sessions.read_text(encoding="utf-8")) if cls._sessions.exists() else {}
            return bindings.get(session_id, cls.DEFAULT)

    @classmethod
    def bind_session(cls, session_id: str, base_id: str) -> None:
        cls.get(base_id)
        with cls._lock:
            bindings = json.loads(cls._sessions.read_text(encoding="utf-8")) if cls._sessions.exists() else {}
            bindings[session_id] = base_id
            cls._write_at(cls._sessions, bindings)

    @classmethod
    def unbind_session(cls, session_id: str) -> None:
        with cls._lock:
            if not cls._sessions.exists():
                return
            bindings = json.loads(cls._sessions.read_text(encoding="utf-8"))
            bindings.pop(session_id, None)
            cls._write_at(cls._sessions, bindings)

    @staticmethod
    def _write_at(path: Path, value: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, path)

    @classmethod
    def data_path(cls, base_id: str) -> str:
        cls.get(base_id)
        root = Path(get_abs_path(chroma_conf["data_path"]))
        # 默认知识库用配置里的目录；其余知识库与其同级，例如 data/knowledge_bases/<base_id>。
        return str(root if base_id == cls.DEFAULT else root.parent / base_id)

    @classmethod
    def chroma_path(cls, base_id: str) -> str:
        cls.get(base_id)
        root = Path(get_abs_path(chroma_conf["persist_directory"]))
        return str(root if base_id == cls.DEFAULT else root.parent / "knowledge_vectors" / base_id)

    @classmethod
    def md5_path(cls, base_id: str) -> str:
        cls.get(base_id)
        return (get_abs_path(chroma_conf["md5_hex_store"]) if base_id == cls.DEFAULT
                else str(Path(cls.data_path(base_id)) / ".md5_store.txt"))
