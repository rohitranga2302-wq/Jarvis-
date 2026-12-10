import re
from core.brain import ask_ai
from memory.store import (
    initialise,
    remember,
    recall,
    search_memories,
    update_memory,
    forget_memory,
)
from security.session import SecuritySession
from security.permissions import check_permission


class Jarvis:
    def __init__(self):
        initialise()
        self.name = "Jarvis"
        self.running = True
        self.security = SecuritySession()

    def process(self, command):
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
            return f"I'll remember: {information}"
        if lower in ["recall", "what do you remember?"]:
            if self.security.get_role() == "guest":
                memories = recall("guest")
            else:
                memories = recall("general") + recall("auto")

            if not memories:
                return "I don't have any memories yet."

            return "Here's what I remember:\n" + "\n".join(
                f"- {item}" for item in memories
            )

        if lower.startswith("search "):
            keyword = command[7:].strip()
            results = search_memories(keyword)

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
            count = update_memory(old_content.strip(), new_content.strip())

            if count:
                return "Memory updated successfully."
            return "I couldn't find that memory."

        if lower.startswith("forget "):
            content = command[7:].strip()

            if not content:
                return "Which memory should I forget?"

            count = forget_memory(content)

            if count:
                return "Memory deleted successfully."
            return "I couldn't find that memory."

        if lower == "status":
            from memory.store import get_memory_stats

            stats = get_memory_stats()
            return (
                f"Assistant: ONLINE | Memory: ONLINE\n"
                f"Total memories: {stats['total_memories']}\n"
                f"By category: {stats['by_category']}\n"
                f"Conversation turns: {stats['conversation_turns']}"
            )
        if lower == "help":
            return "Commands: hello, remember, recall, search, update, forget, status, exit, time"

        return ask_ai(command)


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
