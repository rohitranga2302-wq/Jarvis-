import requests

API_URL = "http://127.0.0.1:8080/v1/chat/completions"

SYSTEM_PROMPT = """
You are Jarvis, Rohit's personal AI assistant.
Be helpful, intelligent, friendly and conversational.
Call the user Rohit.
Give clear and accurate answers.
"""

conversation = []

def ask_ai(message):
    try:
        response = requests.post(
            API_URL,
            json={
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    *conversation,
                    {"role": "user", "content": message}
                ],
                "temperature": 0.7,
                "max_tokens": 300
            },
            timeout=120
        )

        response.raise_for_status()
        data = response.json()
        answer = data["choices"][0]["message"]["content"].strip()

        conversation.append({"role": "user", "content": message})
        conversation.append({"role": "assistant", "content": answer})

        return answer

    except Exception as error:
        return f"My AI brain is unavailable: {error}"
