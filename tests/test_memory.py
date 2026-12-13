import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memory.store import (
    remember,
    recall,
    search_memories,
    update_memory,
    forget_memory,
    find_relevant_memories,
    save_conversation_turn,
    get_conversation_history,
    get_memory_stats,
)


def test_initialise_creates_tables(temp_db):
    stats = get_memory_stats()
    assert stats["total_memories"] == 0
    assert stats["conversation_turns"] == 0


def test_remember_and_recall(temp_db):
    remember("general", "Test memory 1")
    remember("general", "Test memory 2")
    remember("auto", "Auto memory")

    memories = recall("general")
    assert len(memories) == 2
    assert "Test memory 1" in memories
    assert "Test memory 2" in memories

    auto_memories = recall("auto")
    assert len(auto_memories) == 1
    assert "Auto memory" in auto_memories


def test_recall_with_limit(temp_db):
    for i in range(5):
        remember("general", f"Memory {i}")

    memories = recall("general", limit=3)
    assert len(memories) == 3


def test_search_memories(temp_db):
    remember("general", "My dream project is to build an AI assistant")
    remember("general", "I like pizza")
    remember("guest", "Guest memory about dreams")

    # Owner can search general and auto
    results = search_memories("dream project", role="owner")
    assert len(results) == 1
    assert results[0][2] == "My dream project is to build an AI assistant"

    results = search_memories("pizza", role="owner")
    assert len(results) == 1

    # Guest can only search guest category
    results = search_memories("dream", role="guest")
    assert len(results) == 1
    assert results[0][2] == "Guest memory about dreams"


def test_update_memory(temp_db):
    remember("general", "Old content")
    count = update_memory("Old content", "New content", role="owner")
    assert count == 1

    memories = recall("general")
    assert "New content" in memories
    assert "Old content" not in memories


def test_forget_memory(temp_db):
    remember("general", "To be forgotten")
    count = forget_memory("To be forgotten", role="owner")
    assert count == 1

    memories = recall("general")
    assert "To be forgotten" not in memories


def test_forget_memory_guest_cannot_forget_owner(temp_db):
    remember("general", "Owner secret")
    count = forget_memory("Owner secret", role="guest")
    assert count == 0

    memories = recall("general")
    assert "Owner secret" in memories


def test_forget_memory_owner_can_forget_owner(temp_db):
    remember("general", "Owner content")
    count = forget_memory("Owner content", role="owner")
    assert count == 1

    memories = recall("general")
    assert "Owner content" not in memories


def test_find_relevant_memories(temp_db):
    remember("general", "My dream project is to build an AI assistant", importance=5)
    remember("general", "I like eating pizza on Fridays", importance=2)
    remember("general", "The weather is nice today", importance=1)
    remember("guest", "Guest dream memory", importance=5)

    # Owner can find from general and auto
    relevant = find_relevant_memories("dream project", role="owner")
    assert len(relevant) >= 1
    assert "dream project" in relevant[0].lower()

    relevant = find_relevant_memories("pizza fridays", role="owner")
    assert len(relevant) >= 1
    assert "pizza" in relevant[0].lower()

    # Guest can only find from guest category
    relevant = find_relevant_memories("dream", role="guest")
    assert len(relevant) >= 1
    assert "dream" in relevant[0].lower()


def test_conversation_history(temp_db):
    save_conversation_turn("Hello", "Hi there!")
    save_conversation_turn("How are you?", "I'm doing well.")

    history = get_conversation_history(limit=10)
    assert len(history) == 4
    assert history[0]["role"] == "user"
    assert history[0]["content"] == "Hello"
    assert history[1]["role"] == "assistant"
    assert history[1]["content"] == "Hi there!"


def test_get_memory_stats(temp_db):
    remember("general", "Memory 1")
    remember("auto", "Memory 2")
    save_conversation_turn("User", "Assistant")

    stats = get_memory_stats()
    assert stats["total_memories"] == 2
    assert stats["conversation_turns"] == 2
    assert "general" in stats["by_category"]
    assert "auto" in stats["by_category"]


def test_importance_ordering(temp_db):
    remember("general", "Low importance", importance=0)
    remember("general", "High importance", importance=10)
    remember("general", "Medium importance", importance=5)

    memories = recall("general")
    assert memories[0] == "High importance"
    assert memories[1] == "Medium importance"
    assert memories[2] == "Low importance"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
