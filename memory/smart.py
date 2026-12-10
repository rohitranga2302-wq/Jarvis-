import re

IMPORTANT_PATTERNS = [
    r"\bmy name is\b",
    r"\bmy favou?rite\b",
    r"\bmy goal is\b",
    r"\bi want to\b",
    r"\bi am working on\b",
    r"\bmy project\b",
    r"\bmy dream project\b",
    r"\bdream project\b",
    r"\bremember that\b",
    r"\bi prefer\b",
    r"\bmy preferred\b",
    r"\bi always\b",
    r"\bi never\b",
]


def importance_score(message):
    text = message.lower()
    score = 0

    for pattern in IMPORTANT_PATTERNS:
        if re.search(pattern, text):
            score += 3

    if len(text.split()) > 8:
        score += 1

    return min(score, 10)


def is_important(message):
    text = message.strip().lower()
    if text.endswith("?") or text.startswith(
        (
            "what ",
            "who ",
            "when ",
            "where ",
            "why ",
            "how ",
            "do ",
            "does ",
            "did ",
            "can ",
            "could ",
            "is ",
            "are ",
            "tell me ",
        )
    ):
        return False
    return importance_score(message) >= 3
