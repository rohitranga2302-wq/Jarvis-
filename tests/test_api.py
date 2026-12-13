"""
Tests for REST API server.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase, unittest_run_loop

from core.api import JarvisAPI
from core.assistant import Jarvis
from security.auth import verify_passphrase


class TestJarvisAPI(AioHTTPTestCase):
    """Tests for JarvisAPI."""

    async def get_application(self):
        """Create test application."""
        self.jarvis = MagicMock(spec=Jarvis)
        self.jarvis.mode = "NORMAL"
        self.jarvis.session = MagicMock()
        self.jarvis.session.role.value = "owner"
        self.jarvis.get_memory_stats = MagicMock(return_value={"total": 10})
        # Add security mock for chat endpoint
        self.jarvis.security = MagicMock()
        self.jarvis.security.role = "owner"

        self.api = JarvisAPI(self.jarvis, host="127.0.0.1", port=0)
        # Create auth token for tests
        import secrets

        self.test_token = secrets.token_urlsafe(32)
        self.api._auth_sessions[self.test_token] = "owner"
        return self.api.app

    def _auth_headers(self):
        """Return headers with Bearer token for Owner auth."""
        return {"Authorization": f"Bearer {self.test_token}"}

    @unittest_run_loop
    async def test_health_check(self):
        """Test health check endpoint (public)."""
        resp = await self.client.request("GET", "/health")
        assert resp.status == 200
        data = await resp.json()
        assert data["status"] == "ok"
        assert data["service"] == "jarvis-api"

    @unittest_run_loop
    async def test_auth_required_for_chat(self):
        """Test that /chat requires authentication."""
        resp = await self.client.request("POST", "/chat", json={"message": "Hello"})
        assert resp.status == 401
        data = await resp.json()
        assert "Authentication required" in data["error"]

    @unittest_run_loop
    async def test_auth_required_for_tools(self):
        """Test that /tools requires authentication."""
        resp = await self.client.request("GET", "/tools")
        assert resp.status == 401
        data = await resp.json()
        assert "Authentication required" in data["error"]

    @unittest_run_loop
    async def test_auth_required_for_memory(self):
        """Test that /memory requires authentication."""
        resp = await self.client.request("GET", "/memory")
        assert resp.status == 401
        data = await resp.json()
        assert "Authentication required" in data["error"]

    @unittest_run_loop
    async def test_auth_required_for_ws(self):
        """Test that /ws requires authentication."""
        resp = await self.client.request("GET", "/ws")
        # WebSocket upgrade will fail with 401
        assert resp.status == 401

    @unittest_run_loop
    async def test_get_status(self):
        """Test status endpoint."""
        resp = await self.client.request("GET", "/status", headers=self._auth_headers())
        assert resp.status == 200
        data = await resp.json()
        assert "mode" in data
        assert "session_role" in data
        assert "memory_stats" in data

    @unittest_run_loop
    async def test_chat_endpoint(self):
        """Test chat endpoint."""
        self.jarvis.process_async = AsyncMock(return_value="Test response")

        resp = await self.client.request(
            "POST",
            "/chat",
            json={"message": "Hello", "mode": "NORMAL"},
            headers=self._auth_headers(),
        )
        assert resp.status == 200
        data = await resp.json()
        assert data["response"] == "Test response"
        assert data["mode"] == "NORMAL"

    @unittest_run_loop
    async def test_list_tools(self):
        """Test list tools endpoint."""
        from tools import registry
        from tools.base import Tool, Permission

        # Mock tool
        mock_tool = MagicMock(spec=Tool)
        mock_tool.name = "test_tool"
        mock_tool.description = "Test tool"
        mock_tool.permission = Permission.GUEST
        mock_tool.parameters = []

        with patch("core.api.registry.list_tools", return_value=[mock_tool]):
            resp = await self.client.request(
                "GET", "/tools", headers=self._auth_headers()
            )
            assert resp.status == 200
            data = await resp.json()
            assert len(data["tools"]) == 1
            assert data["tools"][0]["name"] == "test_tool"

    @unittest_run_loop
    async def test_execute_tool(self):
        """Test execute tool endpoint."""
        from tools.base import ToolResult, Permission

        mock_result = ToolResult(success=True, result={"output": "test"})
        with patch("core.api.registry.execute", return_value=mock_result):
            resp = await self.client.request(
                "POST",
                "/tools/test_tool",
                json={"params": {"arg": "value"}},
                headers=self._auth_headers(),
            )
            assert resp.status == 200
            data = await resp.json()
            assert data["success"] is True
            assert data["result"]["output"] == "test"

    @unittest_run_loop
    async def test_get_config(self):
        """Test get config endpoint."""
        resp = await self.client.request("GET", "/config", headers=self._auth_headers())
        assert resp.status == 200
        data = await resp.json()
        assert "ollama_host" in data
        assert "ollama_model" in data

    @unittest_run_loop
    async def test_get_cache_stats(self):
        """Test cache stats endpoint."""
        with (
            patch("core.api.get_ai_cache") as mock_ai,
            patch("core.api.get_memory_cache") as mock_mem,
            patch("core.api.get_tool_cache") as mock_tool,
        ):
            mock_ai.return_value.get_stats.return_value = {"hits": 10}
            mock_mem.return_value.get_stats.return_value = {"hits": 5}
            mock_tool.return_value.get_stats.return_value = {"hits": 3}

            resp = await self.client.request(
                "GET", "/cache/stats", headers=self._auth_headers()
            )
            assert resp.status == 200
            data = await resp.json()
            assert "ai_cache" in data
            assert "memory_cache" in data
            assert "tool_cache" in data

    @unittest_run_loop
    async def test_get_profile(self):
        """Test profile endpoint."""
        with patch("core.api.get_profiler") as mock_profiler:
            mock_profiler.return_value.get_stats.return_value = {"calls": 100}
            resp = await self.client.request(
                "GET", "/profile", headers=self._auth_headers()
            )
            assert resp.status == 200
            data = await resp.json()
            assert "calls" in data


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
