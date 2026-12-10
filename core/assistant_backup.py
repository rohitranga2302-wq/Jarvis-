from memory.store import (
    initialise, remember, recall,
    search_memories, update_memory, forget_memory
)


class Jarvis:
    def __init__(self):
        initialise()
        self.name = "Jarvis"
        self.running = True

    def process(self, command):
        command = command.strip()
        lower = command.lower()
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

            remember("general", information)
            return f"I'll remember: {information}"
        if lower in ["recall", "what do you remember?"]:
            memories = recall()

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
                f"- ID: {row[0]} | {row[1]}: {row[2]}"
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

            results = search_memories(keyword)

            if not results:
                return "No matching memories found."

            return "I found these memories:\n" + "\n".join(
                f"- ID: {row[0]} | {row[1]}: {row[2]}"
                for row in results
            )


            if not memories:
                return "I don't have any memories yet."

            return "Here's what I remember:\n" + "\n".join(
                f"- {item}" for item in memories
            )

        if lower == "status":
            return "Assistant: ONLINE | Memory: ONLINE"
        if lower == "help":
            return "Commands: hello, remember, recall, search, update, forget, status, exit"

        return "I don't understand that yet. I'm still learning."

        return "I don't understand that yet. I'm still learning."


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


if __name__ == "__main__":
    jarvis = Jarvis()

    print("JARVIS INITIALISED")

    while jarvis.running:
        user_input = input("\nYou: ")
        response = jarvis.process(user_input)
        print(f"Jarvis: {response}")

