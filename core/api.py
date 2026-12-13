"""
REST API server for Jarvis using aiohttp.
"""

import asyncio
import json
import hashlib
import hmac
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
from security.auth import verify_passphrase
from security.permissions import ROLES, check_permission


class JarvisAPI:
    """REST API server for Jarvis."""

    def __init__(self, jarvis: Jarvis, host: str = "0.0.0.0", port: int = 8080):
        self.jarvis = jarvis
        self.host = host
        self.port = port
        self.app = web.Application()
        self._auth_sessions: Dict[str, str] = {}  # token -> role
        self._failed_attempts: Dict[str, int] = {}  # IP -> count
        self._setup_routes()
        self._setup_middleware()

    def _setup_middleware(self):
        """Add CORS, auth, and rate limiting middleware."""

        @web.middleware
        async def cors_middleware(request: Request, handler):
            # Restrict CORS to localhost for security
            origin = request.headers.get("Origin", "")
            allowed_origins = [
                "http://127.0.0.1:8080",
                "http://localhost:8080",
                "http://127.0.0.1:3000",
            ]
            cors_origin = (
                origin if origin in allowed_origins else "http://127.0.0.1:8080"
            )

            if request.method == "OPTIONS":
                return Response(
                    status=200,
                    headers={
                        "Access-Control-Allow-Origin": cors_origin,
                        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                        "Access-Control-Allow-Headers": "Content-Type, Authorization",
                        "Access-Control-Allow-Credentials": "true",
                    },
                )
            response = await handler(request)
            response.headers["Access-Control-Allow-Origin"] = cors_origin
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = (
                "Content-Type, Authorization"
            )
            response.headers["Access-Control-Allow-Credentials"] = "true"
            return response

        @web.middleware
        async def auth_middleware(request: Request, handler):
            # Skip auth for health check, login, and static files
            if request.path in [
                "/health",
                "/auth/login",
                "/ui",
            ] or request.path.startswith("/ui/"):
                return await handler(request)

            # Extract auth token from header
            auth_header = request.headers.get("Authorization", "")
            role = None
            token = None

            if auth_header.startswith("Bearer "):
                token = auth_header[7:]
                role = self._auth_sessions.get(token)
            elif auth_header.startswith("Basic "):
                # Support basic auth with passphrase
                import base64

                try:
                    credentials = base64.b64decode(auth_header[6:]).decode("utf-8")
                    if ":" in credentials:
                        _, passphrase = credentials.split(":", 1)
                        if verify_passphrase(passphrase):
                            role = ROLES["OWNER"]
                except Exception:
                    pass

            # Reject if no valid authentication
            if role is None:
                return web.json_response(
                    {
                        "error": "Authentication required. Provide Bearer token or Basic auth."
                    },
                    status=401,
                )

            # Check rate limiting for auth attempts
            client_ip = request.remote or "unknown"
            if (
                client_ip in self._failed_attempts
                and self._failed_attempts[client_ip] >= DEFAULT_CONFIG.max_auth_attempts
            ):
                return web.json_response(
                    {
                        "error": "Too many failed authentication attempts. Try again later."
                    },
                    status=429,
                )

            # Attach role to request
            request["user_role"] = role
            request["auth_token"] = token

            return await handler(request)

        self.app.middlewares.append(cors_middleware)
        self.app.middlewares.append(auth_middleware)

    def _setup_routes(self):
        """Setup API routes."""
        # Health check
        self.app.router.add_get("/health", self.health_check)
        self.app.router.add_get("/status", self.get_status)

        # Auth endpoints
        self.app.router.add_post("/auth/login", self.auth_login)
        self.app.router.add_post("/auth/logout", self.auth_logout)
        self.app.router.add_get("/auth/status", self.auth_status)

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

        # Static files for Web UI - add explicit index routes FIRST
        import os

        web_ui_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "web_ui")
        # Serve index.html for /ui and /ui/ (must be before static route)
        self.app.router.add_get("/ui", self.serve_ui_index)
        self.app.router.add_get("/ui/", self.serve_ui_index)
        # Static files (css, js, etc.)
        self.app.router.add_static("/ui", path=web_ui_path, name="web_ui")

    async def serve_ui_index(self, request: Request) -> Response:
        """Serve the Web UI index.html."""
        import os

        web_ui_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "web_ui")
        index_path = os.path.join(web_ui_path, "index.html")
        return web.FileResponse(index_path)

    async def health_check(self, request: Request) -> Response:
        """Health check endpoint."""
        return web.json_response({"status": "ok", "service": "jarvis-api"})

    async def auth_login(self, request: Request) -> Response:
        """Authenticate with passphrase and get Bearer token."""
        try:
            data = await request.json()
            passphrase = data.get("passphrase", "")

            if not passphrase:
                return web.json_response({"error": "Passphrase required"}, status=400)

            client_ip = request.remote or "unknown"
            failed = self._failed_attempts.get(client_ip, 0)

            if verify_passphrase(passphrase):
                # Generate token
                import secrets

                token = secrets.token_urlsafe(32)
                self._auth_sessions[token] = ROLES["OWNER"]
                # Reset failed attempts on success
                if client_ip in self._failed_attempts:
                    del self._failed_attempts[client_ip]
                return web.json_response(
                    {
                        "success": True,
                        "token": token,
                        "role": ROLES["OWNER"],
                        "message": "Owner mode activated",
                    }
                )
            else:
                # Increment failed attempts
                self._failed_attempts[client_ip] = failed + 1
                remaining = DEFAULT_CONFIG.max_auth_attempts - (failed + 1)
                if remaining <= 0:
                    return web.json_response(
                        {
                            "error": "Too many failed attempts. Access temporarily blocked."
                        },
                        status=429,
                    )
                return web.json_response(
                    {"error": "Invalid passphrase", "attempts_remaining": remaining},
                    status=401,
                )
        except json.JSONDecodeError:
            return web.json_response({"error": "Invalid JSON"}, status=400)
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def auth_logout(self, request: Request) -> Response:
        """Invalidate auth token."""
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
            self._auth_sessions.pop(token, None)
        return web.json_response({"success": True, "message": "Logged out"})

    async def auth_status(self, request: Request) -> Response:
        """Get current auth status."""
        role = request.get("user_role", "guest")
        return web.json_response(
            {"authenticated": role == ROLES["OWNER"], "role": role}
        )

    async def get_status(self, request: Request) -> Response:
        """Get Jarvis status."""
        profiler = get_profiler()
        role = request.get("user_role", "guest")
        return web.json_response(
            {
                "mode": getattr(self.jarvis, "mode", "normal"),
                "session_role": role,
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

            # Set the security role for this request
            role = request.get("user_role", "guest")
            self.jarvis.security.role = role

            response = await self.jarvis.process_async(message)
            return web.json_response(
                {"response": response, "mode": getattr(self.jarvis, "mode", "normal")}
            )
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

            # Set the security role for this request
            role = request.get("user_role", "guest")
            self.jarvis.security.role = role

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
        """List memory stats with role-based filtering."""
        from memory.store import get_memory_stats

        role = request.get("user_role", "guest")
        stats = get_memory_stats()
        # Filter categories by role
        if role != ROLES["OWNER"]:
            # Guest only sees guest category
            filtered = {k: v for k, v in stats["by_category"].items() if k == "guest"}
            stats = {
                "total_memories": filtered.get("guest", 0),
                "by_category": filtered,
                "conversation_turns": stats["conversation_turns"],
            }
        return web.json_response(stats)

    async def add_memory(self, request: Request) -> Response:
        """Add a new memory (role-enforced category)."""
        try:
            data = await request.json()
            content = data.get("content", "")
            category = data.get("category", "general")
            importance = data.get("importance", 0.5)

            from memory.store import remember
            from security.permissions import ROLES

            role = request.get("user_role", "guest")

            # Enforce role-based category for writing
            if role != ROLES["OWNER"]:
                category = "guest"
            else:
                if category not in ("general", "auto"):
                    category = "general"

            remember(category, content, importance)
            return web.json_response(
                {"success": True, "message": "Memory added", "category": category}
            )
        except Exception as e:
            return web.json_response({"error": str(e)}, status=500)

    async def get_memories_by_category(self, request: Request) -> Response:
        """Get memories by category (role-enforced)."""
        from memory.store import recall
        from security.permissions import ROLES

        role = request.get("user_role", "guest")
        category = request.match_info["category"]

        # Enforce role-based category access
        if role != ROLES["OWNER"]:
            if category != "guest":
                return web.json_response(
                    {"error": "Guests can only access 'guest' category"}, status=403
                )
        else:
            # Owner can access general and auto, but not guest (separate namespace)
            if category not in ("general", "auto"):
                return web.json_response(
                    {"error": "Owners can only access 'general' or 'auto' categories"},
                    status=403,
                )

        memories = recall(category=category)
        return web.json_response({"category": category, "memories": memories})

    async def delete_memory(self, request: Request) -> Response:
        """Delete a memory (owner only)."""
        role = request.get("user_role", "guest")
        if role != ROLES["OWNER"]:
            return web.json_response(
                {"error": "Owner authentication required"}, status=403
            )

        try:
            from memory.store import forget_memory

            # The key in URL is actually the content to delete
            content = request.match_info["key"]
            role = request.get("user_role", "guest")
            forget_memory(content, role=role)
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
        """Execute a tool with proper permission check."""
        try:
            tool_name = request.match_info["name"]
            data = await request.json()
            kwargs = data.get("params", {})

            # Get permission from authenticated role
            role = request.get("user_role", "guest")
            permission = (
                Permission.OWNER if role == ROLES["OWNER"] else Permission.GUEST
            )

            result = registry.execute(tool_name, permission, **kwargs)
            return web.json_response(result.to_dict())
        except json.JSONDecodeError:
            return web.json_response({"error": "Invalid JSON"}, status=400)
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
        """Update configuration (limited fields, owner only)."""
        role = request.get("user_role", "guest")
        if role != ROLES["OWNER"]:
            return web.json_response(
                {"error": "Owner authentication required"}, status=403
            )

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
        """Reset profiling statistics (owner only)."""
        role = request.get("user_role", "guest")
        if role != ROLES["OWNER"]:
            return web.json_response(
                {"error": "Owner authentication required"}, status=403
            )
        profiler = get_profiler()
        profiler.clear()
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
        """Invalidate all caches (owner only)."""
        role = request.get("user_role", "guest")
        if role != ROLES["OWNER"]:
            return web.json_response(
                {"error": "Owner authentication required"}, status=403
            )
        invalidate_all_caches()
        return web.json_response({"success": True, "message": "All caches invalidated"})

    async def websocket_handler(self, request: Request) -> WebSocketResponse:
        """WebSocket handler for real-time updates."""
        ws = WebSocketResponse()
        await ws.prepare(request)

        # Get role from auth middleware
        role = request.get("user_role", "guest")

        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                    if data.get("type") == "chat":
                        message = data.get("message", "")
                        # Set security role for this request
                        self.jarvis.security.role = role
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


async def main():
    """Run API server standalone."""
    import argparse
    import signal

    parser = argparse.ArgumentParser(description="Jarvis API Server")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8080, help="Port to bind to")
    args = parser.parse_args()

    from core.assistant import Jarvis
    from config import Config

    config = Config.load()
    config.ensure_directories()

    jarvis = Jarvis()
    api = JarvisAPI(jarvis, args.host, args.port)
    runner = await api.start()

    # Set up signal handlers
    shutdown_event = asyncio.Event()

    def signal_handler():
        shutdown_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, signal_handler)
        except NotImplementedError:
            pass

    try:
        await shutdown_event.wait()
    except KeyboardInterrupt:
        pass
    finally:
        await api.stop(runner)


if __name__ == "__main__":
    import signal

    asyncio.run(main())
