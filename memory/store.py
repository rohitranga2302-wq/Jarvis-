import sqlite3
from pathlib import Path
from config import DEFAULT_CONFIG


_db_path = None


def set_db_path(path: str):
    global _db_path
    _db_path = path


def get_db_path() -> Path:
    if _db_path:
        return Path(_db_path)
    return Path(DEFAULT_CONFIG.db_path)


def connect():
    return sqlite3.connect(get_db_path())


def initialise():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                importance INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_memories_category
            ON memories(category)
        """)
        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_memories_importance
            ON memories(importance DESC)
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS conversation_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_conversation_created
            ON conversation_history(created_at DESC)
        """)


def remember(category, content, importance=0):
    with connect() as db:
        db.execute(
            "INSERT INTO memories (category, content, importance) VALUES (?, ?, ?)",
            (category, content, importance),
        )


def recall(category=None, limit=None):
    if category is None:
        category = "general"

    with connect() as db:
        query = "SELECT content FROM memories WHERE category = ? ORDER BY importance DESC, id DESC"
        params = [category]
        if limit:
            query += " LIMIT ?"
            params.append(limit)
        rows = db.execute(query, params).fetchall()

    return [row[0] for row in rows]


def search_memories(keyword, role="guest"):
    """Search memories with role-based category filtering.

    Guests can only search 'guest' category.
    Owners can search 'general' and 'auto' categories.
    """
    with connect() as db:
        if role == "owner":
            # Owner can search general and auto categories
            rows = db.execute(
                "SELECT id, category, content, importance FROM memories "
                "WHERE content LIKE ? AND category IN ('general', 'auto') "
                "ORDER BY importance DESC, id DESC",
                (f"%{keyword}%",),
            ).fetchall()
        else:
            # Guest can only search guest category
            rows = db.execute(
                "SELECT id, category, content, importance FROM memories "
                "WHERE content LIKE ? AND category = 'guest' "
                "ORDER BY importance DESC, id DESC",
                (f"%{keyword}%",),
            ).fetchall()

    return rows


def update_memory(old_content, new_content, role="guest"):
    with connect() as db:
        if role == "owner":
            cursor = db.execute(
                "UPDATE memories SET content = ? WHERE content = ? AND category IN ('general', 'auto')",
                (new_content, old_content),
            )
        else:
            cursor = db.execute(
                "UPDATE memories SET content = ? WHERE content = ? AND category = 'guest'",
                (new_content, old_content),
            )
        return cursor.rowcount


def forget_memory(content, role="guest"):
    with connect() as db:
        if role == "owner":
            cursor = db.execute(
                "DELETE FROM memories WHERE content = ? AND category IN ('general', 'auto')",
                (content,),
            )
        else:
            cursor = db.execute(
                "DELETE FROM memories WHERE content = ? AND category = 'guest'",
                (content,),
            )
        return cursor.rowcount


def get_conversation_history(limit=12):
    with connect() as db:
        rows = db.execute(
            "SELECT role, content FROM conversation_history ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [{"role": role, "content": content} for role, content in reversed(rows)]


def save_conversation_turn(user_message, assistant_message):
    with connect() as db:
        db.executemany(
            "INSERT INTO conversation_history (role, content) VALUES (?, ?)",
            [("user", user_message), ("assistant", assistant_message)],
        )


def find_relevant_memories(query, limit=5, role="guest"):
    """Find relevant memories with role-based category filtering.

    Guests only see 'guest' category memories.
    Owners see 'general' and 'auto' category memories.
    """
    import re
    from difflib import SequenceMatcher

    stop_words = {
        "what",
        "is",
        "my",
        "the",
        "a",
        "an",
        "of",
        "do",
        "does",
        "did",
        "tell",
        "me",
        "about",
        "remember",
        "recall",
        "please",
        "can",
        "you",
        "who",
        "how",
        "which",
        "was",
        "are",
    }

    words = set(re.findall(r"[a-z0-9]+", query.lower()))
    words -= stop_words

    with connect() as db:
        if role == "owner":
            rows = db.execute(
                "SELECT content, importance FROM memories "
                "WHERE category IN ('general', 'auto') "
                "ORDER BY importance DESC, id DESC"
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT content, importance FROM memories "
                "WHERE category = 'guest' "
                "ORDER BY importance DESC, id DESC"
            ).fetchall()

    ranked = []
    for memory, importance in rows:
        content_words = set(re.findall(r"[a-z0-9]+", memory.lower()))

        score = len(words & content_words)
        score += importance

        for word in words:
            for saved_word in content_words:
                if len(word) > 4 and len(saved_word) > 4:
                    similarity = SequenceMatcher(None, word, saved_word).ratio()

                    if similarity >= 0.75:
                        score += 1

        if score:
            ranked.append((score, memory))

    ranked.sort(key=lambda item: item[0], reverse=True)
    return [memory for score, memory in ranked[:limit]]


def get_memory_stats():
    with connect() as db:
        total = db.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
        by_category = db.execute(
            "SELECT category, COUNT(*) FROM memories GROUP BY category"
        ).fetchall()
        conv_count = db.execute("SELECT COUNT(*) FROM conversation_history").fetchone()[
            0
        ]

    return {
        "total_memories": total,
        "by_category": dict(by_category),
        "conversation_turns": conv_count,
    }


if __name__ == "__main__":
    initialise()
    print("Jarvis Memory Engine: ONLINE")
    stats = get_memory_stats()
    print(f"Total memories: {stats['total_memories']}")
    print(f"By category: {stats['by_category']}")
    print(f"Conversation turns: {stats['conversation_turns']}")
