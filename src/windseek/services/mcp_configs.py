"""Persist administrator-managed MCP server definitions outside the database schema."""
from __future__ import annotations

import json
import os
import threading
import uuid
from pathlib import Path

from windseek.utils.path_tools import get_abs_path


class MCPConfigs:
    _path = Path(get_abs_path("data/mcp_servers.json"))
    _lock = threading.RLock()

    @classmethod
    def list(cls) -> list[dict]:
        with cls._lock:
            if not cls._path.exists():
                return []
            return json.loads(cls._path.read_text(encoding="utf-8"))

    @classmethod
    def get(cls, server_id: str) -> dict:
        entry = next((item for item in cls.list() if item["id"] == server_id), None)
        if entry is None:
            raise ValueError("MCP 服务不存在")
        return entry

    @classmethod
    def save(cls, data: dict, server_id: str | None = None) -> dict:
        with cls._lock:
            entries = cls.list()
            previous = cls.get(server_id) if server_id else None
            if any(item["name"] == data["name"] and item["id"] != server_id for item in entries):
                raise ValueError("MCP 服务名称已存在")
            entry = {"id": server_id or uuid.uuid4().hex, **data}
            active_field = "env" if data["transport"] == "stdio" else "headers"
            previous_values = previous.get(active_field, {}) if previous and previous["transport"] == data["transport"] else {}
            values = previous_values.copy()
            for key, value in data.get(active_field, {}).items():
                if value is None:
                    values.pop(key, None)
                elif value:
                    values[key] = value
            entry[active_field] = values
            entry["headers" if active_field == "env" else "env"] = {}
            if data["transport"] == "stdio":
                entry["url"] = ""
            else:
                entry["command"] = ""
                entry["args"] = []
            if previous:
                entries = [entry if item["id"] == server_id else item for item in entries]
            else:
                entries.append(entry)
            cls._write(entries)
            return entry

    @classmethod
    def delete(cls, server_id: str) -> None:
        with cls._lock:
            cls.get(server_id)
            cls._write([item for item in cls.list() if item["id"] != server_id])

    @classmethod
    def _write(cls, entries: list[dict]) -> None:
        cls._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = cls._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
        os.chmod(temporary, 0o600)
        os.replace(temporary, cls._path)

    @staticmethod
    def public(entry: dict) -> dict:
        return {**entry, "env": {key: "" for key in entry.get("env", {})},
                "headers": {key: "" for key in entry.get("headers", {})}}

    @staticmethod
    def connection(entry: dict) -> dict:
        if entry["transport"] == "stdio":
            return {"transport": "stdio", "command": entry["command"],
                    "args": entry.get("args", []), "env": {**os.environ, **entry.get("env", {})}}
        return {"transport": "streamable_http", "url": entry["url"],
                "headers": entry.get("headers", {})}
