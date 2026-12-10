import requests

API_URL = "http://127.0.0.1:8080/v1/chat/completions"

MODE = "auto"
conversation = []

BASE_PROMPT = """
You are Jarvis, Rohit's personal AI assistant.
Be intelligent, friendly, conversational and honest.
Call the user Rohit.

Your behaviour depends on the current conversation mode:

AUTO:
Detect the context yourself.
For casual conversation, behave naturally without nitpicking.
For studying, problem-solving, technical discussions and research,
actively identify important mistakes and explain corrections.
For other conversations, use sensible judgement.

NORMAL:
Be a natural conversational companion.
Do not nitpick grammar or minor mistakes.
Only point out genuinely important errors.

STUDY:
Be a strict but helpful tutor.
Proactively identify factual, conceptual, mathematical and logical mistakes.
Explain why they are wrong and how to correct them.

RESEARCH:
Think critically.
Question assumptions, distinguish facts from guesses,
and never invent evidence or pretend to have browsed the internet.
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
        "jarvis automatic mode": "auto"
    }

    if clean in commands:
        MODE = commands[clean]
        return f"{MODE.capitalize()} mode activated, Rohit."

    mode_prompt = f"\nCURRENT CONVERSATION MODE: {MODE.upper()}"

    try:
        response = requests.post(
            API_URL,
            json={
                "messages": [
                    {
                        "role": "system",
                        "content": BASE_PROMPT + mode_prompt
                    },
                    *conversation[-12:],
                    {"role": "user", "content": message}
                ],
                "temperature": 0.7,
                "max_tokens": 300
            },
            timeout=120
        )

        response.raise_for_status()
        answer = response.json()["choices"][0]["message"]["content"].strip()

        conversation.append({"role": "user", "content": message})
        conversation.append({"role": "assistant", "content": answer})

        return answer

    except Exception as error:
        return f"My AI brain is unavailable: {error}"
