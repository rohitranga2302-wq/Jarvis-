import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memory.smart import importance_score, is_important, IMPORTANT_PATTERNS


class TestImportanceScore:
    def test_personal_info_patterns(self):
        assert importance_score("My name is Rohit") >= 3
        assert importance_score("My favourite color is blue") >= 3
        assert importance_score("My favorite color is blue") >= 3
        assert importance_score("My goal is to build Jarvis") >= 3
        assert importance_score("I want to learn Python") >= 3
        assert importance_score("I am working on a project") >= 3
        assert importance_score("My project is Jarvis") >= 3
        assert importance_score("My dream project is AI") >= 3
        assert importance_score("Dream project is to build Jarvis") >= 3
        assert importance_score("Remember that I like coffee") >= 3
        assert importance_score("I prefer dark mode") >= 3
        assert importance_score("My preferred editor is VS Code") >= 3
        assert importance_score("I always wake up early") >= 3
        assert importance_score("I never eat meat") >= 3

    def test_length_bonus(self):
        short = "I like cats"
        long_msg = (
            "I want to build a very advanced AI assistant that can do many things"
        )
        assert importance_score(long_msg) > importance_score(short)

    def test_max_score(self):
        assert (
            importance_score(
                "My name is Rohit and my dream project is to build Jarvis and I always code"
            )
            <= 10
        )


class TestIsImportant:
    def test_questions_not_important(self):
        assert not is_important("What is my name?")
        assert not is_important("Who are you?")
        assert not is_important("When is my birthday?")
        assert not is_important("Where do I live?")
        assert not is_important("Why did you do that?")
        assert not is_important("How does this work?")
        assert not is_important("Do you know me?")
        assert not is_important("Does this make sense?")
        assert not is_important("Did you hear that?")
        assert not is_important("Can you help me?")
        assert not is_important("Could you do that?")
        assert not is_important("Is this correct?")
        assert not is_important("Are you ready?")
        assert not is_important("Tell me about yourself")

    def test_statements_can_be_important(self):
        assert is_important("My name is Rohit")
        assert is_important("My dream project is to build Jarvis")
        assert is_important("I want to learn machine learning")
        assert is_important("Remember that I prefer tea over coffee")

    def test_short_statements_not_important(self):
        assert not is_important("Hello")
        assert not is_important("Hi there")
        assert not is_important("OK")


class TestImportantPatterns:
    def test_all_patterns_valid(self):
        import re

        test_text = "test my name is rohit and my favourite color is blue and my favorite food is pizza and my goal is to build and i want to learn and i am working on my project and my dream project and dream project and remember that i prefer dark mode and my preferred editor and i always wake early and i never sleep"
        for pattern in IMPORTANT_PATTERNS:
            assert re.search(pattern, test_text), f"Pattern failed: {pattern}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
