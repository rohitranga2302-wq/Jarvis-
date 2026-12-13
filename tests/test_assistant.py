import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.assistant import Jarvis
from memory.store import initialise


@pytest.fixture
def jarvis():
    initialise()
    return Jarvis()


class TestJarvisAssistant:
    def test_greeting(self, jarvis):
        assert "Hello" in jarvis.process("hello")
        assert "Hello" in jarvis.process("hi")
        assert "Hello" in jarvis.process("hey")

    def test_identity(self, jarvis):
        response = jarvis.process("who are you")
        assert "Jarvis" in response
        assert "assistant" in response.lower()

    def test_time(self, jarvis):
        response = jarvis.process("time")
        assert ":" in response
        assert "AM" in response or "PM" in response

    def test_help(self, jarvis):
        response = jarvis.process("help")
        assert "remember" in response.lower()
        assert "recall" in response.lower()

    def test_status(self, jarvis):
        response = jarvis.process("status")
        assert "ONLINE" in response

    def test_exit_command(self, jarvis):
        response = jarvis.process("exit")
        assert "Shutting down" in response
        assert jarvis.running is False

    def test_remember_and_recall(self, jarvis):
        jarvis.security.authenticate = lambda x: True
        jarvis.security.role = "owner"

        response = jarvis.process("remember my favorite color is blue")
        assert "I'll remember" in response

        response = jarvis.process("recall")
        assert "blue" in response.lower()

    def test_search_memory(self, jarvis):
        jarvis.security.authenticate = lambda x: True
        jarvis.security.role = "owner"

        jarvis.process("remember my dream project is to build Jarvis")
        response = jarvis.process("search dream project")
        assert "dream project" in response.lower()
        assert "Jarvis" in response

    def test_update_memory(self, jarvis):
        jarvis.security.authenticate = lambda x: True
        jarvis.security.role = "owner"

        jarvis.process("remember old information")
        response = jarvis.process("update old information | new information")
        assert "updated successfully" in response.lower()

    def test_forget_memory(self, jarvis):
        jarvis.security.authenticate = lambda x: True
        jarvis.security.role = "owner"

        jarvis.process("remember temporary note")
        response = jarvis.process("forget temporary note")
        assert "deleted successfully" in response.lower()

    def test_owner_mode_activation(self, jarvis, monkeypatch):
        def mock_getpass(prompt):
            return "correct phrase"

        monkeypatch.setattr("getpass.getpass", mock_getpass)
        monkeypatch.setattr("security.auth.verify_passphrase", lambda x: True)

        response = jarvis.process("activate owner mode")
        assert "Owner mode activated" in response
        assert jarvis.security.get_role() == "owner"

    def test_logout(self, jarvis, monkeypatch):
        jarvis.security.role = "owner"
        response = jarvis.process("logout")
        assert "Guest mode" in response
        assert jarvis.security.get_role() == "guest"

    def test_guest_can_access_own_memories(self, jarvis):
        jarvis.security.role = "guest"

        # Guests can recall their own memories
        response = jarvis.process("recall")
        assert "Access denied" not in response

        # Guests can search (returns guest category only)
        response = jarvis.process("search test")
        assert "Access denied" not in response

        # But owner-only tools are still blocked
        response = jarvis.process("tool send_notification title=Test content=Hello")
        assert "Access denied" in response or "Permission denied" in response

    def test_guest_cannot_see_owner_memories_in_chat(self, jarvis, monkeypatch):
        """Test that guests don't see owner memories in AI responses."""
        from memory.store import remember

        # Store an owner memory
        remember("auto", "Owner secret: API key is abc123")
        remember("guest", "Guest memory: hello world")

        jarvis.security.role = "guest"

        # Mock the AI to return whatever memories it was given
        async def mock_ask_ai_async(message, role="guest", **kwargs):
            # The message should include relevant memories if any were found
            return f"Role: {role}, Message: {message}"

        monkeypatch.setattr("core.brain.ask_ai_async", mock_ask_ai_async)

        # Process a message as guest - should not see owner memory
        response = jarvis.process("What do you know about me?")
        assert "Owner secret" not in response
        assert "API key" not in response
        # Should see guest memory or just the role
        assert "guest" in response.lower() or "Role: guest" in response


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
