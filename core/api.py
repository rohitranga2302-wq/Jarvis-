"""
REST API server for Jarvis using aiohttp.
"""

import asyncio
import json
from typing import Dict, Any, Optional
from aiohttp import web
from aiohttp.web import Request, Response, WebSocketResponse

from core.assistant import Jarvis
from core.brain import ask_ai_async, ask_ai_stream
from core.cache import (
    get_ai_cache,
    get_memory_cache,
    get_tool_cache,
    invalidate_all_caches,
)
from core.profiler import get_profiler
from config import DEFAULT_CONFIG
from tools import registry, Permission
from security.session import SecuritySession


class JarvisAPI:
    """REST API server for Jarvis."""

    def __init__(self, jarvis: Jarvis, host: str = "0.0.0.0", port: int = 8080):
        self.jarvis = jarvis
        self.host = host
        self.port = port
        self.app = web.Application()
        self._setup_routes()
        self._setup_middleware()

    def _setup_middleware(self):
        """Add CORS and logging middleware."""

        @web.middleware
        async def cors_middleware(request: Request, handler):
            if request.method == "OPTIONS":
                return Response(
                    status=200,
                    headers={
                        "Access-Control-Allow-Origin": "*",
                        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                        "Access-Control-Allow-Headers": "Content-Type, Authorization",
                    },
                )
            response = await handler(request)
            response.headers["Access-Control-Allow-Origin"] = "*"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = (
                "Content-Type, Authorization"
            )
            return response

        self.app.middlewares.append(cors_middleware)

    def _setup_routes(self):
        """Setup API routes."""
        # Health check
        self.app.router.add_get("/health", self.health_check)
        self.app.router.add_get("/status", self.get_status)

        # Chat endpoints
        self.app.router.add_post("/chat", self.chat)
        self.app.router.add_post("/chat/stream", self.chat_stream)

        # Memory endpoints
        self.app.router.add_get("/memory", self.list_memories)
        self.app.router.add_post("/memory", self.add_memory)
        self.app.router.add_get("/memory/{category}", self.get_memories_by_category)
        self.app.router.add_delete("/memory/{category}/{key}", self.delete_memory)

        # Tool endpoints
        self.app.router.add_get("/tools", self.list_tools)
        self.app.router.add_post("/tools/{name}", self.execute_tool)

        # Config endpoints
        self.app.router.add_get("/config", self.get_config)
        self.app.router.add_post("/config", self.update_config)

        # Profiling endpoints
        self.app.router.add_get("/profile", self.get_profile)
        self.app.router.add_post("/profile/reset", self.reset_profile)

        # Cache endpoints
        self.app.router.add_get("/cache/stats", self.get_cache_stats)
        self.app.router.add_post("/cache/invalidate", self.invalidate_cache)

        # WebSocket for real-time updates
        self.app.router.add_get("/ws", self.websocket_handler)

        # Static files for Web UI
        self.app.router.add_static("/ui", path="web_ui", name="web_ui")

    async def health_check(self, request: Request) -> Response:
        """Health check endpoint."""
        return web.json_response({"status": "ok", "service": "jarvis-api"})

    async def get_status(self, request: Request) -> Response:
        """Get Jarvis status."""
        profiler = get_profiler()
        return web.json_response(
            {
                "mode": self.jarvis.mode,
                "session_role": self.jarvis.session.role.value,
                "memory_stats": self.jarvis.get_memory_stats(),
                "profiler_enabled": profiler.enabled,
                "tools_count": len(registry.list_tools()),
            }
        )

    async def chat(self, request: Request) -> Response:
        """Process a chat message (non-streaming)."""
        try:
            data = await request.json()
            message = data.get("message", "")
            include_reasoning = data.get("include_reasoning", True)
            mode = data.get("mode", None)

            if mode:
                self.jarvis.mode = mode

            response = await self.jarvis.process_async(message)
            return web.json_response({"response": response, "mode": self.jarvis.mode})
        except json.JSONDecodeError:
            return web.json_response({"error": "Invalid JSON"}, status=400)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def chat_stream(self, request: Request) -> Response:
        """Stream chat response token by token."""
        try:
            data = await request.json()
            message = data.get("message", "")
            include_reasoning = data.get("include_reasoning", True)
            mode = data.get("mode", None)

            if mode:
                self.jarvis.mode = mode

            response = web.StreamResponse(
                status=200,
                reason="OK",
                headers={
                    "Content-Type": "text/event-stream",
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                },
            )
            await response.prepare(request)

            # Get streaming response from brain
            from core.brain import ask_ai_stream

            async for chunk in ask_ai_stream(
                message, include_reasoning=include_reasoning
            ):
                await response.write(
                    f"data: {json.dumps({'chunk': chunk})}\n\n".encode()
                )

            await response.write(b"data: [DONE]\n\n")
            return response
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def list_memories(self, request: Request) -> Response:
        """List all memories."""
        from memory.store import get_memory_stats

        stats = get_memory_stats()
        return web.json_response(stats)

    async def add_memory(self, request: Request) -> Response:
        """Add a new memory."""
        try:
            data = await request.json()
            content = data.get("content", "")
            category = data.get("category", "general")
            importance = data.get("importance", 0.5)

            from memory.store import remember

            remember(content, category=category, importance=importance)
            return web.json_response({"success": True, "message": "Memory added"})
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def get_memories_by_category(self, request: Request) -> Response:
        """Get memories by category."""
        from memory.store import recall

        category = request.match_info["category"]
        memories = recall(category=category)
        return web.json_response({"category": category, "memories": memories})

    async def delete_memory(self, request: Request) -> Response:
        """Delete a memory."""
        try:
            from memory.store import forget_memory

            category = request.match_info["category"]
            key = request.match_info["key"]
            forget_memory(key, category=category)
            return web.json_response({"success": True, "message": "Memory deleted"})
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def list_tools(self, request: Request) -> Response:
        """List available tools."""
        tools = []
        for tool in registry.list_tools():
            tools.append(
                {
                    "name": tool.name,
                    "description": tool.description,
                    "permission": tool.permission.value,
                    "parameters": [
                        {
                            "name": p.name,
                            "type": p.type.__name__,
                            "description": p.description,
                            "required": p.required,
                        }
                        for p in tool.parameters
                    ],
                }
            )
        return web.json_response({"tools": tools})

    async def execute_tool(self, request: Request) -> Response:
        """Execute a tool."""
        try:
            tool_name = request.match_info["name"]
            data = await request.json()
            kwargs = data.get("params", {})

            # Determine permission from auth header (simplified)
            permission = Permission.OWNER  # In production, extract from auth
            result = registry.execute(tool_name, permission, **kwargs)
            return web.json_response(result.to_dict())
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def get_config(self, request: Request) -> Response:
        """Get current configuration."""
        config_dict = {
            "ollama_host": DEFAULT_CONFIG.ollama_host,
            "ollama_model": DEFAULT_CONFIG.ollama_model,
            "ollama_num_ctx": DEFAULT_CONFIG.ollama_num_ctx,
            "ollama_num_predict": DEFAULT_CONFIG.ollama_num_predict,
            "ollama_stream": DEFAULT_CONFIG.ollama_stream,
            "max_cache_size": DEFAULT_CONFIG.max_cache_size,
            "cache_ttl_seconds": DEFAULT_CONFIG.cache_ttl_seconds,
            "parallel_tools": DEFAULT_CONFIG.parallel_tools,
            "profile_enabled": DEFAULT_CONFIG.profile_enabled,
        }
        return web.json_response(config_dict)

    async def update_config(self, request: Request) -> Response:
        """Update configuration (limited fields)."""
        try:
            data = await request.json()
            # Only allow updating certain fields at runtime
            allowed_fields = ["ollama_num_ctx", "ollama_num_predict", "ollama_stream"]
            for field in allowed_fields:
                if field in data:
                    setattr(DEFAULT_CONFIG, field, data[field])
            return web.json_response({"success": True, "message": "Config updated"})
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def get_profile(self, request: Request) -> Response:
        """Get profiling statistics."""
        profiler = get_profiler()
        return web.json_response(profiler.get_stats())

    async def reset_profile(self, request: Request) -> Response:
        """Reset profiling statistics."""
        profiler = get_profiler()
        profiler.reset()
        return web.json_response({"success": True, "message": "Profiler reset"})

    async def get_cache_stats(self, request: Request) -> Response:
        """Get cache statistics."""
        ai_cache = get_ai_cache()
        memory_cache = get_memory_cache()
        tool_cache = get_tool_cache()

        return web.json_response(
            {
                "ai_cache": ai_cache.get_stats(),
                "memory_cache": memory_cache.get_stats(),
                "tool_cache": tool_cache.get_stats(),
            }
        )

    async def invalidate_cache(self, request: Request) -> Response:
        """Invalidate all caches."""
        invalidate_all_caches()
        return web.json_response({"success": True, "message": "All caches invalidated"})

    async def websocket_handler(self, request: Request) -> WebSocketResponse:
        """WebSocket handler for real-time updates."""
        ws = WebSocketResponse()
        await ws.prepare(request)

        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                    if data.get("type") == "chat":
                        message = data.get("message", "")
                        response = await self.jarvis.process_async(message)
                        await ws.send_json({"type": "response", "content": response})
                    elif data.get("type") == "ping":
                        await ws.send_json({"type": "pong"})
                except Exception as e:
                    await ws.send_json({"type": "error", "message": str(e)})
            elif msg.type == web.WSMsgType.ERROR:
                break

        return ws

    async def start(self):
        """Start the API server."""
        runner = web.AppRunner(self.app)
        await runner.setup()
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()
        print(f"Jarvis API server running on http://{self.host}:{self.port}")
        return runner

    async def stop(self, runner):
        """Stop the API server."""
        await runner.cleanup()


async def create_api_server(
    jarvis: Jarvis, host: str = "0.0.0.0", port: int = 8080
) -> JarvisAPI:
    """Create and start the API server."""
    api = JarvisAPI(jarvis, host, port)
    await api.start()
    return api


__all__ = ["JarvisAPI", "create_api_server"]
