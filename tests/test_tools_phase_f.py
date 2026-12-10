import pytest
import sys
import os
import json
import time
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.base import ToolRegistry, Permission, ToolResult, Tool, tool
from tools.chaining import ToolChain, ChainResult, ChainStep
from tools.reminders import ReminderManager, parse_time_expression, _reminder_manager
from tools.agents import (
    Agent,
    AgentRegistry,
    agent_registry,
    AgentContext,
    execute_agent,
)


class TestToolChaining:
    def test_chain_creation(self):
        registry = ToolRegistry()

        @tool(name="add", permission=Permission.GUEST)
        def add(a: int, b: int) -> int:
            return a + b

        @tool(name="multiply", permission=Permission.GUEST)
        def multiply(a: int, b: int) -> int:
            return a * b

        registry.register(add)
        registry.register(multiply)

        chain = ToolChain(registry, Permission.GUEST)
        chain.add_step("add", {"a": 2, "b": 3}, output_var="sum")
        chain.add_step("multiply", {"a": "${sum}", "b": 4}, output_var="result")

        result = chain.execute()
        assert result.success is True
        assert result.context["sum"] == 5
        assert result.context["result"] == 20
        assert result.completed_steps == 2

    def test_chain_condition_skip(self):
        registry = ToolRegistry()

        @tool(name="step1", permission=Permission.GUEST)
        def step1() -> str:
            return "done"

        @tool(name="step2", permission=Permission.GUEST)
        def step2() -> str:
            return "done"

        registry.register(step1)
        registry.register(step2)

        chain = ToolChain(registry, Permission.GUEST)
        chain.add_step("step1", {}, output_var="value")
        chain.add_step("step2", {}, condition="value == 'skip'")  # Should skip

        result = chain.execute()
        assert result.success is True
        assert result.completed_steps == 2
        # Second step should be skipped
        assert "Skipped" in str(result.results[1].result)

    def test_chain_failure_stops(self):
        registry = ToolRegistry()

        @tool(name="success_tool", permission=Permission.GUEST)
        def success_tool() -> str:
            return "ok"

        @tool(name="fail_tool", permission=Permission.GUEST)
        def fail_tool() -> ToolResult:
            return ToolResult(success=False, error="Intentional failure")

        registry.register(success_tool)
        registry.register(fail_tool)

        chain = ToolChain(registry, Permission.GUEST)
        chain.add_step("success_tool")
        chain.add_step("fail_tool")
        chain.add_step("success_tool")  # Should not run

        result = chain.execute()
        assert result.success is False
        assert result.completed_steps == 1
        assert "Intentional failure" in result.error

    def test_chain_json_serialization(self):
        registry = ToolRegistry()

        @tool(name="test_tool", permission=Permission.GUEST)
        def test_tool(x: int) -> int:
            return x * 2

        registry.register(test_tool)

        chain = ToolChain(registry, Permission.GUEST)
        chain.add_step("test_tool", {"x": 5}, output_var="doubled")

        json_str = chain.to_json()
        loaded_chain = ToolChain.from_json(json_str, registry, Permission.GUEST)

        result = loaded_chain.execute()
        assert result.success is True
        assert result.context["doubled"] == 10


class TestReminders:
    def setup_method(self):
        # Clear reminders before each test
        _reminder_manager.reminders.clear()

    def test_parse_time_expression_minutes(self):
        result = parse_time_expression("in 10 minutes")
        assert result is not None
        expected = datetime.now() + timedelta(minutes=10)
        assert abs((result - expected).total_seconds()) < 5

    def test_parse_time_expression_hours(self):
        result = parse_time_expression("in 2 hours")
        assert result is not None
        expected = datetime.now() + timedelta(hours=2)
        assert abs((result - expected).total_seconds()) < 5

    def test_parse_time_expression_at_time(self):
        result = parse_time_expression("at 3:30 pm")
        assert result is not None
        assert result.hour == 15
        assert result.minute == 30

    def test_parse_time_expression_tomorrow(self):
        result = parse_time_expression("tomorrow at 9am")
        assert result is not None
        assert result.hour == 9
        assert result.minute == 0
        assert result.date() == (datetime.now() + timedelta(days=1)).date()

    def test_parse_time_expression_invalid(self):
        result = parse_time_expression("not a valid time")
        assert result is None

    def test_reminder_manager_add_and_list(self):
        manager = ReminderManager()
        trigger_time = datetime.now() + timedelta(minutes=5)
        rid = manager.add_reminder("Test reminder", trigger_time)

        reminders = manager.list_reminders()
        assert len(reminders) == 1
        assert reminders[0].id == rid
        assert reminders[0].message == "Test reminder"

    def test_reminder_manager_recurring(self):
        manager = ReminderManager()
        trigger_time = datetime.now() + timedelta(seconds=1)
        rid = manager.add_reminder("Daily reminder", trigger_time, recurring="daily")

        reminder = manager.get_reminder(rid)
        assert reminder.recurring == "daily"

    def test_reminder_manager_remove(self):
        manager = ReminderManager()
        trigger_time = datetime.now() + timedelta(minutes=5)
        rid = manager.add_reminder("Test", trigger_time)

        assert manager.remove_reminder(rid) is True
        assert manager.get_reminder(rid) is None
        assert manager.remove_reminder("nonexistent") is False

    def test_reminder_clear_inactive(self):
        manager = ReminderManager()
        # Add active
        rid1 = manager.add_reminder("Active", datetime.now() + timedelta(minutes=5))
        # Add inactive (past time)
        rid2 = manager.add_reminder("Inactive", datetime.now() - timedelta(minutes=5))
        manager.reminders[rid2].active = False

        cleared = manager.clear_inactive()
        assert cleared == 1
        assert manager.get_reminder(rid1) is not None
        assert manager.get_reminder(rid2) is None


class TestAgents:
    def test_agent_creation(self):
        agent = Agent(
            name="test_agent",
            description="Test agent",
            system_prompt="You are a test agent",
            tools=["get_time"],
            keywords=["test", "keyword"],
        )
        assert agent.name == "test_agent"
        assert agent.permission == Permission.OWNER

    def test_agent_registry(self):
        registry = AgentRegistry()

        agent1 = Agent(
            name="agent1",
            description="Agent 1",
            system_prompt="Prompt 1",
            keywords=["foo"],
        )
        agent2 = Agent(
            name="agent2",
            description="Agent 2",
            system_prompt="Prompt 2",
            keywords=["bar"],
        )

        registry.register(agent1)
        registry.register(agent2)

        assert registry.get("agent1") == agent1
        assert registry.get("nonexistent") is None

        agents = registry.list_agents()
        assert len(agents) == 2

        registry.unregister("agent1")
        assert registry.get("agent1") is None

    def test_agent_keyword_matching(self):
        registry = AgentRegistry()

        agent1 = Agent(
            name="agent1",
            description="Agent 1",
            system_prompt="Prompt 1",
            keywords=["research", "find"],
        )
        agent2 = Agent(
            name="agent2",
            description="Agent 2",
            system_prompt="Prompt 2",
            keywords=["remind", "schedule"],
        )

        registry.register(agent1)
        registry.register(agent2)

        # Should match agent1
        match = registry.find_best_agent("Please research this topic")
        assert match.name == "agent1"

        # Should match agent2
        match = registry.find_best_agent("Remind me to call mom")
        assert match.name == "agent2"

        # No match
        match = registry.find_best_agent("Hello world")
        assert match is None

    def test_agent_default(self):
        registry = AgentRegistry()

        agent1 = Agent(
            name="agent1",
            description="Agent 1",
            system_prompt="Prompt 1",
            keywords=["foo"],
        )
        agent2 = Agent(name="agent2", description="Agent 2", system_prompt="Prompt 2")

        registry.register(agent1)
        registry.register(agent2)
        registry.set_default(agent2)

        match = registry.find_best_agent("Hello world")
        assert match.name == "agent2"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
