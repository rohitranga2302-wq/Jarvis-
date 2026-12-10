import requests

API_URL = "http://127.0.0.1:8080/v1/chat/completions"

SYSTEM_PROMPT = """
You are Jarvis, Rohit's personal AI assistant.
Be helpful, intelligent, friendly and conversational.
Call the user Rohit.
Give clear and accurate answers.
"""

def ask_ai(message):
    try:
        response = requests.post(
            API_URL,
            json={
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": message}
                ],
                "temperature": 0.7,
                "max_tokens": 300
            },
            timeout=120
        )

        response.raise_for_status()

        data = response.json()
        return data["choices"][0]["message"]["content"].strip()

    except Exception as error:
        return f"My AI brain is unavailable: {error}"

