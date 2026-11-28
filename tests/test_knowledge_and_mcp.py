"""Behavior checks for knowledge base isolation and managed MCP connections."""
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from httpx import ASGITransport, AsyncClient

from windseek.agent.mcp.multi_mcp import get_mcp_tools, invalidate_mcp_tools
from windseek.agent.mcp.multi_mcp import test_mcp_connection as check_mcp_connection
from windseek.api.deps import get_current_user
from windseek.main import app
from windseek.services.chat_service import ChatService
from windseek.services.knowledge_bases import KnowledgeBases
from windseek.services.knowledge_service import KnowledgeService
from windseek.services.mcp_configs import MCPConfigs


class KnowledgeBaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.catalog = patch.object(KnowledgeBases, "_catalog", root / "bases.json")
        self.sessions = patch.object(KnowledgeBases, "_sessions", root / "sessions.json")
        self.paths = patch("windseek.services.knowledge_bases.get_abs_path", side_effect=lambda path: str(root / path))
        for context in (self.catalog, self.sessions, self.paths):
            context.start()
            self.addCleanup(context.stop)

    def test_files_vectors_and_md5_records_are_separate(self):
        first = KnowledgeBases.create("产品资料")["id"]
        second = KnowledgeBases.create("内部流程")["id"]
        self.assertEqual(KnowledgeBases.list()[0]["id"], "default")
        self.assertEqual(len({KnowledgeBases.data_path(item) for item in ("default", first, second)}), 3)
        self.assertEqual(len({KnowledgeBases.chroma_path(item) for item in ("default", first, second)}), 3)
        self.assertEqual(len({KnowledgeBases.md5_path(item) for item in ("default", first, second)}), 3)

        for base_id in (first, second):
            path = Path(KnowledgeBases.data_path(base_id))
            path.mkdir(parents=True)
            (path / "same.txt").write_text("same content", encoding="utf-8")
        Path(KnowledgeBases.md5_path(first)).write_text("file-hash\n", encoding="utf-8")
        self.assertEqual(KnowledgeService.get_vectorized_md5_list(first), ["file-hash"])
        self.assertEqual(KnowledgeService.get_vectorized_md5_list(second), [])
        self.assertEqual(len(KnowledgeService.collect_files(KnowledgeBases.data_path(second), ("txt",), [])), 1)

        KnowledgeBases.bind_session("session-1", first)
        self.assertEqual(KnowledgeBases.session_base("legacy-session"), "default")
        self.assertEqual(KnowledgeBases.session_base("session-1"), first)
        with self.assertRaises(ValueError):
            KnowledgeBases.delete(first)
        KnowledgeBases.unbind_session("session-1")
        KnowledgeBases.delete(first)
        self.assertTrue(Path(KnowledgeBases.data_path(second)).exists())
        self.assertEqual(KnowledgeBases.get(second)["name"], "内部流程")


class MCPConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        context = patch.object(MCPConfigs, "_path", Path(self.temp.name) / "servers.json")
        context.start()
        self.addCleanup(context.stop)

    def test_secrets_are_masked_preserved_removed_and_reset_on_transport_change(self):
        local = MCPConfigs.save({
            "name": "local", "transport": "stdio", "enabled": True,
            "command": "python", "args": [], "env": {"TOKEN": "secret"},
            "url": "", "headers": {},
        })
        server_id = local["id"]
        self.assertEqual(MCPConfigs.public(local)["env"], {"TOKEN": ""})
        self.assertEqual(MCPConfigs.connection(local)["env"]["TOKEN"], "secret")
        self.assertEqual(json.loads(MCPConfigs._path.read_text())[0]["env"]["TOKEN"], "secret")
        self.assertEqual(MCPConfigs._path.stat().st_mode & 0o777, 0o600)

        local["env"] = {"TOKEN": "", "EXTRA": "added"}
        updated = MCPConfigs.save({key: value for key, value in local.items() if key != "id"}, server_id)
        self.assertEqual(updated["env"], {"TOKEN": "secret", "EXTRA": "added"})
        updated["env"] = {"TOKEN": None, "EXTRA": ""}
        updated = MCPConfigs.save({key: value for key, value in updated.items() if key != "id"}, server_id)
        self.assertEqual(updated["env"], {"EXTRA": "added"})

        remote = MCPConfigs.save({
            "name": "remote", "transport": "streamable_http", "enabled": True,
            "command": "python", "args": ["-m", "something"], "env": {"OLD": "value"},
            "url": "http://localhost:9000/mcp", "headers": {"Authorization": "Bearer token"},
        }, server_id)
        self.assertEqual(remote["env"], {})
        self.assertEqual(remote["command"], "")
        self.assertEqual(remote["args"], [])
        self.assertEqual(MCPConfigs.public(remote)["headers"], {"Authorization": ""})
        MCPConfigs.delete(server_id)
        self.assertEqual(MCPConfigs.list(), [])


class ChatKnowledgeBaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_session_cannot_switch_knowledge_base(self):
        service = ChatService(user_id=1)
        session = object()
        with patch.object(service, "get_session", new_callable=AsyncMock, return_value=session), \
                patch.object(KnowledgeBases, "session_base", return_value="base-a"):
            self.assertIs(await service.get_or_create_session("session-1", "base-a"), session)
            with self.assertRaisesRegex(ValueError, "已绑定其他知识库"):
                await service.get_or_create_session("session-1", "base-b")


class MCPConnectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_selected_server_only_loads_that_servers_tools(self):
        entries = [
            {"id": "local-id", "name": "local", "transport": "stdio", "command": "local", "args": [], "env": {}},
            {"id": "cloud-id", "name": "cloud", "transport": "streamable_http", "url": "https://example.com/mcp", "headers": {}},
        ]
        client = MagicMock()
        client.return_value.get_tools = AsyncMock(return_value=[SimpleNamespace(name="cloud_tool")])
        with patch("windseek.agent.mcp.multi_mcp.MCPConfigs.list", return_value=entries), \
                patch("windseek.agent.mcp.multi_mcp.MCPConfigs.connection", side_effect=lambda entry: entry), \
                patch("windseek.agent.mcp.multi_mcp.MultiServerMCPClient", client):
            invalidate_mcp_tools()
            tools = await get_mcp_tools("cloud-id")

        self.assertEqual([tool.name for tool in tools], ["cloud_tool"])
        client.assert_called_once_with({"cloud": entries[1]})
        client.return_value.get_tools.assert_awaited_once()

    async def test_stdio_connection_lists_tools(self):
        server_code = (
            "from mcp.server.fastmcp import FastMCP\n"
            "app = FastMCP('test')\n"
            "@app.tool()\n"
            "def ping() -> str:\n"
            "    return 'pong'\n"
            "app.run(transport='stdio')\n"
        )
        entry = {
            "name": "local-test", "transport": "stdio", "command": sys.executable,
            "args": ["-c", server_code], "env": {},
        }
        tools = await asyncio.wait_for(check_mcp_connection(entry), timeout=20)
        self.assertIn("ping", tools)


class APIWorkflowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        for context in (
            patch.object(KnowledgeBases, "_catalog", root / "bases.json"),
            patch.object(KnowledgeBases, "_sessions", root / "sessions.json"),
            patch("windseek.services.knowledge_bases.get_abs_path", side_effect=lambda path: str(root / path)),
            patch.object(MCPConfigs, "_path", root / "mcp.json"),
        ):
            context.start()
            self.addCleanup(context.stop)
        self.user = SimpleNamespace(id=1, is_superuser=True)
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.addCleanup(app.dependency_overrides.pop, get_current_user, None)

    async def asyncSetUp(self):
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def test_knowledge_routes_isolate_same_named_files_and_reject_cross_base_chat(self):
        first = (await self.client.post("/api/v1/knowledge/bases", json={"name": "甲"})).json()["data"]["id"]
        second = (await self.client.post("/api/v1/knowledge/bases", json={"name": "乙"})).json()["data"]["id"]
        for base_id, content in ((first, b"first"), (second, b"second")):
            response = await self.client.post(
                "/api/v1/knowledge/upload", params={"base_id": base_id},
                files={"file": ("same.txt", content, "text/plain")},
            )
            self.assertEqual(response.status_code, 200, response.text)
        first_files = (await self.client.get("/api/v1/knowledge/files", params={"base_id": first})).json()["data"]["files"]
        second_files = (await self.client.get("/api/v1/knowledge/files", params={"base_id": second})).json()["data"]["files"]
        self.assertEqual([item["name"] for item in first_files], ["same.txt"])
        self.assertEqual([item["name"] for item in second_files], ["same.txt"])
        self.assertNotEqual(first_files[0]["md5"], second_files[0]["md5"])
        self.assertEqual(Path(KnowledgeBases.data_path(first), "same.txt").read_bytes(), b"first")
        self.assertEqual(Path(KnowledgeBases.data_path(second), "same.txt").read_bytes(), b"second")

        KnowledgeBases.bind_session("bound-session", first)
        with patch.object(ChatService, "get_session", new_callable=AsyncMock, return_value=object()):
            response = await self.client.post("/api/v1/chat/stream", json={
                "message": "查找资料", "session_id": "bound-session", "knowledge_base_id": second,
            })
        self.assertEqual(response.status_code, 400)
        self.assertIn("知识库不匹配", response.json()["detail"])
        self.assertEqual((await self.client.get("/api/v1/knowledge/files", params={"base_id": "missing"})).status_code, 404)

    async def test_mcp_routes_mask_secrets_check_connection_and_enforce_admin(self):
        config = {
            "name": "remote", "transport": "streamable_http", "url": "https://example.com/mcp",
            "headers": {"Authorization": "Bearer private-token"},
        }
        with patch("windseek.api.v1.mcp.refresh_tools", new_callable=AsyncMock), \
                patch("windseek.api.v1.mcp.test_mcp_connection", new_callable=AsyncMock, return_value=["search"]) as check:
            created = await self.client.post("/api/v1/admin/mcp", json=config)
            self.assertEqual(created.status_code, 200, created.text)
            server_id = created.json()["data"]["id"]
            self.assertEqual(created.json()["data"]["headers"], {"Authorization": ""})
            self.assertEqual(MCPConfigs.get(server_id)["headers"], config["headers"])
            listed = (await self.client.get("/api/v1/admin/mcp")).json()["data"]
            self.assertEqual(listed[0]["headers"], {"Authorization": ""})
            tested = (await self.client.post(f"/api/v1/admin/mcp/{server_id}/test")).json()["data"]
            self.assertEqual(tested, {"connected": True, "tools": ["search"]})
            check.assert_awaited_once()
            check.side_effect = TimeoutError()
            timed_out = (await self.client.post(f"/api/v1/admin/mcp/{server_id}/test")).json()["data"]
            self.assertFalse(timed_out["connected"])
            self.assertIn("15 秒", timed_out["error"])

            self.user.is_superuser = False
            for method, path in (("get", "/api/v1/admin/mcp"),
                                 ("post", "/api/v1/admin/mcp"),
                                 ("post", f"/api/v1/admin/mcp/{server_id}/test"),
                                 ("post", "/api/v1/knowledge/bases")):
                response = await self.client.request(method.upper(), path)
                self.assertEqual(response.status_code, 403, response.text)
            self.assertEqual((await self.client.get("/api/v1/knowledge/bases")).status_code, 200)


if __name__ == "__main__":
    unittest.main()
