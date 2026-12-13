import re
from core.brain import ask_ai, ask_ai_async
from core.cache import get_memory_cache, invalidate_all_caches
from core.profiler import get_profiler, profile
from memory.store import (
    initialise,
    remember,
    recall,
    search_memories,
    update_memory,
    forget_memory,
)
from security.session import SecuritySession
from security.permissions import check_permission, ROLES
from tools import registry, Permission


class Jarvis:
    def __init__(self):
        initialise()
        self.name = "Jarvis"
        self.running = True
        self.security = SecuritySession()
        self.profiler = get_profiler()

    def _get_tool_permission(self) -> Permission:
        """Map security role to tool permission."""
        role = self.security.get_role()
        if role == ROLES["OWNER"]:
            return Permission.OWNER
        return Permission.GUEST

    def process(self, command):
        """Process a command with profiling."""
        with profile("jarvis.process", command=command[:50]):
            return self._process_internal(command)

    def _process_internal(self, command):
        command = command.strip()
        lower = command.lower()

        voice_command = re.sub(r"[^a-z0-9 ]", " ", lower)
        words = set(voice_command.split())

        activation_words = {"activate", "enable", "enter", "switch", "start"}
        owner_words = {"owner", "honor", "honour"}
        mode_words = {"mode", "mod", "access"}

        if words & activation_words and words & owner_words and words & mode_words:
            import getpass

            phrase = getpass.getpass("Owner passphrase: ")

            if self.security.authenticate(phrase):
                return "Owner mode activated. Welcome back!"
            return "Authentication failed."

        if lower == "logout":
            self.security.logout()
            return "Returned to Guest mode."

        action = "chat"

        if lower in ["exit", "quit", "shutdown"]:
            action = "chat"
        elif lower.startswith("remember "):
            action = "remember"
        elif lower.startswith(("search ", "update ", "forget ")) or lower in [
            "recall",
            "what do you remember?",
        ]:
            action = "memory"
        elif lower.startswith("tool ") or lower.startswith("tools"):
            action = "tool"

        if not check_permission(self.security.get_role(), action):
            return "Access denied. Owner authentication required."

        if lower == "time":
            from datetime import datetime

            return datetime.now().strftime("%I:%M %p")

        if lower in ["exit", "quit", "shutdown"]:
            self.running = False
            return "Shutting down. Your memories are safe."
        if lower in ["who are you", "what is your name"]:
            return "I'm Jarvis, your personal AI assistant."

        if any(word in lower.split() for word in ["hello", "hi", "hey"]):
            return "Hello! I'm Jarvis. How can I help?"

        if lower.startswith("remember "):
            information = command[9:].strip()

            if not information:
                return "What should I remember?"

            category = "guest" if self.security.get_role() == "guest" else "general"
            remember(category, information)
            invalidate_all_caches()
            return f"I'll remember: {information}"
        if lower in ["recall", "what do you remember?"]:
            # Check memory cache first
            cache = get_memory_cache()
            cache_key = f"recall:{self.security.get_role()}"
            cached = cache.get(cache_key)
            if cached is not None:
                memories = cached
            else:
                if self.security.get_role() == "guest":
                    memories = recall("guest")
                else:
                    memories = recall("general") + recall("auto")
                cache.set(cache_key, memories)

            if not memories:
                return "I don't have any memories yet."

            return "Here's what I remember:\n" + "\n".join(
                f"- {item}" for item in memories
            )

        if lower.startswith("search "):
            keyword = command[7:].strip()
            role = self.security.get_role()
            results = search_memories(keyword, role)

            if not results:
                return "No matching memories found."

            return "I found these memories:\n" + "\n".join(
                f"- ID: {row[0]} | {row[1]}: {row[2]} (importance: {row[3]})"
                for row in results
            )
        if lower.startswith("update "):
            parts = command[7:].split(" | ", 1)

            if len(parts) != 2:
                return "Use: update old memory | new memory"

            old_content, new_content = parts
            role = self.security.get_role()
            count = update_memory(old_content.strip(), new_content.strip(), role=role)

            if count:
                invalidate_all_caches()
                return "Memory updated successfully."
            return "I couldn't find that memory."

        if lower.startswith("forget "):
            content = command[7:].strip()

            if not content:
                return "Which memory should I forget?"

            role = self.security.get_role()
            count = forget_memory(content, role=role)

            if count:
                invalidate_all_caches()
                return "Memory deleted successfully."
            return "I couldn't find that memory."

        if lower.startswith("tool "):
            return self._handle_tool_command(command[5:].strip())

        # Agent auto mode uses find_relevant_memories which needs role
        from memory.store import find_relevant_memories
        # This will be called via agent_run/agent_auto tools, handled there

        if lower == "tools":
            return self._list_tools()

        if lower == "status":
            from memory.store import get_memory_stats

            stats = get_memory_stats()
            profiler_stats = self.profiler.get_stats()
            cache_stats = __import__(
                "core.cache", fromlist=["get_all_cache_stats"]
            ).get_all_cache_stats()
            return (
                f"Assistant: ONLINE | Memory: ONLINE\n"
                f"Total memories: {stats['total_memories']}\n"
                f"By category: {stats['by_category']}\n"
                f"Conversation turns: {stats['conversation_turns']}\n"
                f"Cache: {cache_stats}\n"
                f"Profiler: {profiler_stats}"
            )
        if lower == "help":
            return (
                "Commands: hello, remember, recall, search, update, forget, "
                "status, exit, time, tools, tool <name> [args]"
            )

        role = self.security.get_role()
        return ask_ai(command, role=role)

    async def process_async(self, command):
        """Async version of process for voice mode."""
        with profile("jarvis.process_async", command=command[:50]):
            command = command.strip()
            lower = command.lower()

            voice_command = re.sub(r"[^a-z0-9 ]", " ", lower)
            words = set(voice_command.split())

            activation_words = {"activate", "enable", "enter", "switch", "start"}
            owner_words = {"owner", "honor", "honour"}
            mode_words = {"mode", "mod", "access"}

            if words & activation_words and words & owner_words and words & mode_words:
                import getpass

                phrase = getpass.getpass("Owner passphrase: ")

                if self.security.authenticate(phrase):
                    return "Owner mode activated. Welcome back!"
                return "Authentication failed."

            if lower == "logout":
                self.security.logout()
                return "Returned to Guest mode."

            action = "chat"

            if lower in ["exit", "quit", "shutdown"]:
                action = "chat"
            elif lower.startswith("remember "):
                action = "remember"
            elif lower.startswith(("search ", "update ", "forget ")) or lower in [
                "recall",
                "what do you remember?",
            ]:
                action = "memory"
            elif lower.startswith("tool ") or lower.startswith("tools"):
                action = "tool"

            if not check_permission(self.security.get_role(), action):
                return "Access denied. Owner authentication required."

            if lower == "time":
                from datetime import datetime

                return datetime.now().strftime("%I:%M %p")

            if lower in ["exit", "quit", "shutdown"]:
                self.running = False
                return "Shutting down. Your memories are safe."
            if lower in ["who are you", "what is your name"]:
                return "I'm Jarvis, your personal AI assistant."

            if any(word in lower.split() for word in ["hello", "hi", "hey"]):
                return "Hello! I'm Jarvis. How can I help?"

            if lower.startswith("remember "):
                information = command[9:].strip()
                if not information:
                    return "What should I remember?"
                category = "guest" if self.security.get_role() == "guest" else "general"
                remember(category, information)
                invalidate_all_caches()
                return f"I'll remember: {information}"

            if lower in ["recall", "what do you remember?"]:
                cache = get_memory_cache()
                cache_key = f"recall:{self.security.get_role()}"
                cached = cache.get(cache_key)
                if cached is not None:
                    memories = cached
                else:
                    if self.security.get_role() == "guest":
                        memories = recall("guest")
                    else:
                        memories = recall("general") + recall("auto")
                    cache.set(cache_key, memories)

                if not memories:
                    return "I don't have any memories yet."
                return "Here's what I remember:\n" + "\n".join(
                    f"- {item}" for item in memories
                )

            if lower.startswith("search "):
                keyword = command[7:].strip()
                role = self.security.get_role()
                results = search_memories(keyword, role)
                if not results:
                    return "No matching memories found."
                return "I found these memories:\n" + "\n".join(
                    f"- ID: {row[0]} | {row[1]}: {row[2]} (importance: {row[3]})"
                    for row in results
                )

            if lower.startswith("tool "):
                return self._handle_tool_command(command[5:].strip())

            if lower == "tools":
                return self._list_tools()

            if lower == "status":
                from memory.store import get_memory_stats

                stats = get_memory_stats()
                return f"Assistant: ONLINE | Memory: ONLINE\nTotal: {stats['total_memories']}"

            if lower == "help":
                return "Commands: hello, remember, recall, search, update, forget, status, exit, time, tools, tool <name> [args]"

            role = self.security.get_role()
            return await ask_ai_async(command, role=role)

    def _handle_tool_command(self, args: str) -> str:
        """Handle tool command: tool <name> [key=value ...]"""
        import shlex

        parts = shlex.split(args)
        if not parts:
            return "Usage: tool <name> [key=value ...]"

        tool_name = parts[0]
        tool_obj = registry.get(tool_name)

        if not tool_obj:
            available = ", ".join(t.name for t in registry.list_tools())
            return f"Unknown tool: {tool_name}. Available: {available}"

        # Parse key=value arguments
        kwargs = {}
        for part in parts[1:]:
            if "=" in part:
                key, value = part.split("=", 1)
                # Try to convert value
                for param in tool_obj.parameters:
                    if param.name == key:
                        try:
                            if param.type is int:
                                value = int(value)
                            elif param.type is float:
                                value = float(value)
                            elif param.type is bool:
                                value = value.lower() in ("true", "1", "yes")
                            elif param.type is dict:
                                import json

                                value = json.loads(value)
                        except (ValueError, json.JSONDecodeError):
                            pass
                        break
                kwargs[key] = value

        permission = self._get_tool_permission()
        result = registry.execute(tool_name, permission, **kwargs)

        if result.success:
            return f"Tool result: {result.result}"
        return f"Tool error: {result.error}"

    def _list_tools(self) -> str:
        """List available tools for current permission level."""
        permission = self._get_tool_permission()
        tools = registry.list_tools(permission)

        if not tools:
            return "No tools available for your permission level."

        lines = ["Available tools:"]
        for tool_obj in tools:
            params = ", ".join(
                f"{p.name}:{p.type.__name__}" for p in tool_obj.parameters
            )
            lines.append(f"  - {tool_obj.name} ({params}): {tool_obj.description}")

        return "\n".join(lines)

    def get_memory_stats(self):
        """Get memory statistics for API status."""
        from memory.store import get_memory_stats

        return get_memory_stats()


if __name__ == "__main__":
    jarvis = Jarvis()

    print("JARVIS INITIALISED")
    print("Memory system: ONLINE")

    while jarvis.running:
        try:
            user_input = input("\nYou: ")
            response = jarvis.process(user_input)
            print(f"\nJarvis: {response}")

        except KeyboardInterrupt:
            print("\nJarvis stopped.")
            break
