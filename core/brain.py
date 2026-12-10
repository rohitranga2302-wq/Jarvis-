import requests
from config import DEFAULT_CONFIG
from memory.store import (
    get_conversation_history,
    save_conversation_turn,
    recall,
    remember,
    search_memories,
    find_relevant_memories,
)
from memory.smart import is_important, importance_score

MODE = "auto"

BASE_PROMPT = """
You are Jarvis, Rohit's personal AI assistant.
Be intelligent, friendly, conversational and honest.
Call the user Rohit.

AUTO: Detect context. Be natural in casual conversation.
During studying and research, identify important mistakes.

NORMAL: Be conversational. Do not nitpick minor mistakes.

STUDY: Be a helpful tutor. Explain concepts, origins,
how things work, why they matter and practical examples.

RESEARCH: Think critically. Question assumptions.
Distinguish facts from guesses. Never invent evidence.
"""


def ask_ai(message):
    global MODE

    clean = message.lower().strip().rstrip(".!?").replace(",", "")

    commands = {
        "study mode": "study",
        "jarvis study mode": "study",
        "enable study mode": "study",
        "normal mode": "normal",
        "jarvis normal mode": "normal",
        "research mode": "research",
        "jarvis research mode": "research",
        "automatic mode": "auto",
        "auto mode": "auto",
        "jarvis automatic mode": "auto",
    }

    if clean in commands:
        MODE = commands[clean]
        return f"{MODE.capitalize()} mode activated, Rohit."

    try:
        relevant = find_relevant_memories(message)
        memories = recall("auto", limit=10)
        if relevant:
            memories = list(dict.fromkeys(relevant + memories))

        system_prompt = (
            BASE_PROMPT
            + f"\nCURRENT MODE: {MODE.upper()}"
            + "\nPERSONAL MEMORY RULES:"
            + "\n1. Saved memories below are facts about Rohit."
            + "\n2. When asked about Rohit's goals, preferences, projects or past statements, check these memories first."
            + "\n3. Use matching memories directly. Do not guess or invent personal facts."
            + "\n4. If no matching memory exists, say you don't know."
            + "\n5. When asked what we just discussed, use recent conversation history."
            + "\nSAVED MEMORIES:\n"
            + "\n".join(memories)
        )
        user_message = message

        if relevant:
            user_message = (
                "Relevant personal memories:\n"
                + "\n".join(relevant)
                + "\n\nCurrent question:\n"
                + message
            )

        response = requests.post(
            DEFAULT_CONFIG.ollama_url,
            json={
                "model": DEFAULT_CONFIG.ollama_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    *get_conversation_history(6),
                    {"role": "user", "content": user_message},
                ],
                "temperature": DEFAULT_CONFIG.ollama_temperature,
                "max_tokens": DEFAULT_CONFIG.ollama_max_tokens,
            },
            timeout=DEFAULT_CONFIG.ollama_timeout,
        )

        response.raise_for_status()
        answer = response.json()["choices"][0]["message"]["content"].strip()

        save_conversation_turn(message, answer)

        if is_important(message) and message not in recall("auto"):
            score = importance_score(message)
            remember("auto", message, importance=score)

        return answer

    except requests.exceptions.ConnectionError:
        return "My AI brain is offline. Please ensure Ollama is running."
    except requests.exceptions.Timeout:
        return "AI request timed out. Try a simpler question."
    except Exception as error:
        return f"My AI brain encountered an error: {error}"


def set_mode(mode: str):
    global MODE
    MODE = mode.lower()


def get_mode() -> str:
    return MODE
