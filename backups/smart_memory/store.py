import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "jarvis_memory.db"


def connect():
    return sqlite3.connect(DB_PATH)


def initialise():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)


def remember(category, content):
    with connect() as db:
        db.execute(
            "INSERT INTO memories (category, content) VALUES (?, ?)",
            (category, content)
        )


def recall(category=None):
    with connect() as db:
        if category:
            rows = db.execute(
                "SELECT content FROM memories WHERE category = ?",
                (category,)
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT content FROM memories ORDER BY id DESC"
            ).fetchall()

    return [row[0] for row in rows]


if __name__ == "__main__":
    initialise()
    print("Jarvis Memory Engine: ONLINE")
def search_memories(keyword):
    with connect() as db:
        rows = db.execute(
            "SELECT id, category, content FROM memories "
            "WHERE content LIKE ? ORDER BY id DESC",
            (f"%{keyword}%",)
        ).fetchall()

    return rows


def update_memory(old_content, new_content):
    with connect() as db:
        cursor = db.execute(
            "UPDATE memories SET content = ? WHERE content = ?",
            (new_content, old_content)
        )
        return cursor.rowcount


def forget_memory(content):
    with connect() as db:
        cursor = db.execute(
            "DELETE FROM memories WHERE content = ?",
            (content,)
        )
        return cursor.rowcount



def get_conversation_history(limit=12):
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS conversation_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL
            )
        """)
        rows = db.execute(
            "SELECT role, content FROM conversation_history "
            "ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [
        {"role": role, "content": content}
        for role, content in reversed(rows)
    ]


def save_conversation_turn(user_message, assistant_message):
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS conversation_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL
            )
        """)
        db.executemany(
            "INSERT INTO conversation_history (role, content) VALUES (?, ?)",
            [("user", user_message), ("assistant", assistant_message)]
        )
