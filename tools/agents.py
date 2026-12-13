"""
Context-aware agent framework for specialized task handling.
"""

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any, Optional
from tools.base import tool, ToolResult, Permission, ToolParameter, ToolRegistry
from core.brain import ask_ai_async
from config import DEFAULT_CONFIG


@dataclass
class AgentContext:
    """Context passed to agents for task execution."""

    user_input: str
    conversation_history: list[dict] = field(default_factory=list)
    memory_results: list = field(default_factory=list)
    tool_results: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)


@dataclass
class Agent:
    """A specialized agent for handling specific types of tasks."""

    name: str
    description: str
    system_prompt: str
    tools: list[str] = field(default_factory=list)  # Tool names this agent can use
    keywords: list[str] = field(
        default_factory=list
    )  # Keywords that trigger this agent
    permission: Permission = Permission.OWNER


class AgentRegistry:
    """Registry for managing specialized agents."""

    def __init__(self):
        self._agents: dict[str, Agent] = {}
        self._default_agent: Optional[Agent] = None

    def register(self, agent: Agent) -> None:
        """Register an agent."""
        self._agents[agent.name] = agent

    def unregister(self, name: str) -> None:
        """Unregister an agent."""
        self._agents.pop(name, None)

    def get(self, name: str) -> Optional[Agent]:
        """Get an agent by name."""
        return self._agents.get(name)

    def list_agents(self) -> list[Agent]:
        """List all registered agents."""
        return list(self._agents.values())

    def find_best_agent(self, user_input: str) -> Optional[Agent]:
        """Find the best agent for the given input based on keywords."""
        input_lower = user_input.lower()
        best_match = None
        best_score = 0

        for agent in self._agents.values():
            score = sum(1 for kw in agent.keywords if kw.lower() in input_lower)
            if score > best_score:
                best_score = score
                best_match = agent

        return best_match if best_score > 0 else self._default_agent

    def set_default(self, agent: Agent) -> None:
        """Set the default agent."""
        self._default_agent = agent


# Global agent registry
agent_registry = AgentRegistry()


def create_agent_prompt(agent: Agent, context: AgentContext) -> str:
    """Create a prompt for the agent with context."""
    prompt_parts = [
        agent.system_prompt,
        "",
        "=== CONTEXT ===",
        f"User input: {context.user_input}",
    ]

    if context.conversation_history:
        prompt_parts.append("\nRecent conversation:")
        for turn in context.conversation_history[-5:]:
            prompt_parts.append(
                f"  {turn.get('role', 'user')}: {turn.get('content', '')}"
            )

    if context.memory_results:
        prompt_parts.append("\nRelevant memories:")
        for mem in context.memory_results[:5]:
            prompt_parts.append(f"  - {mem}")

    if context.tool_results:
        prompt_parts.append("\nTool results:")
        for tool_name, result in context.tool_results.items():
            prompt_parts.append(f"  {tool_name}: {result}")

    if context.metadata:
        prompt_parts.append("\nMetadata:")
        for key, value in context.metadata.items():
            prompt_parts.append(f"  {key}: {value}")

    prompt_parts.append("\n=== YOUR RESPONSE ===")
    return "\n".join(prompt_parts)


async def execute_agent_async(
    agent: Agent, context: AgentContext, registry: ToolRegistry, permission: Permission
) -> ToolResult:
    """Execute an agent with the given context (async)."""
    # Build prompt with context
    prompt = create_agent_prompt(agent, context)

    # Get AI response (async)
    response = await ask_ai_async(prompt)

    # Check if response contains tool calls (simple format: TOOL: tool_name args)
    tool_results = {}
    lines = response.split("\n")
    cleaned_lines = []

    # Collect tool calls for parallel execution
    tool_calls = []
    for line in lines:
        if line.startswith("TOOL: "):
            # Parse tool call
            parts = line[6:].strip().split(" ", 1)
            tool_name = parts[0]
            args_str = parts[1] if len(parts) > 1 else "{}"
            try:
                args = json.loads(args_str)
            except json.JSONDecodeError:
                args = {}

            if tool_name in agent.tools:
                tool_calls.append((tool_name, args))
                cleaned_lines.append(f"[Tool {tool_name} queued]")
            else:
                cleaned_lines.append(f"[Tool {tool_name} not available to this agent]")
        else:
            cleaned_lines.append(line)

    # Execute tool calls in parallel if enabled
    if tool_calls and DEFAULT_CONFIG.parallel_tools:
        tasks = [
            asyncio.to_thread(registry.execute, tool_name, permission, **args)
            for tool_name, args in tool_calls
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for (tool_name, _), result in zip(tool_calls, results):
            if isinstance(result, Exception):
                tool_results[tool_name] = {"success": False, "error": str(result)}
                cleaned_lines.append(f"[Tool {tool_name} failed: {result}]")
            else:
                tool_results[tool_name] = result.to_dict()
                cleaned_lines.append(f"[Tool {tool_name} executed: {result.success}]")
    else:
        # Sequential execution
        for tool_name, args in tool_calls:
            result = registry.execute(tool_name, permission, **args)
            tool_results[tool_name] = result.to_dict()
            cleaned_lines.append(f"[Tool {tool_name} executed: {result.success}]")

    return ToolResult(
        success=True,
        result={
            "response": "\n".join(cleaned_lines),
            "tool_results": tool_results,
            "agent": agent.name,
        },
    )


def execute_agent(
    agent: Agent, context: AgentContext, registry: ToolRegistry, permission: Permission
) -> ToolResult:
    """Sync wrapper for backward compatibility."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(
        execute_agent_async(agent, context, registry, permission)
    )


# Built-in agents
def create_default_agents():
    """Create and register default agents."""

    # Research Agent
    research_agent = Agent(
        name="researcher",
        description="Deep research and fact-finding agent",
        system_prompt=(
            "You are a research agent. Your job is to find accurate, up-to-date information. "
            "Use available tools to gather data. When you need to use a tool, respond with: "
            'TOOL: tool_name {"param": "value"}'
        ),
        tools=["search_memories", "get_wifi_status", "run_shell_command"],
        keywords=["research", "find out", "look up", "investigate", "search for"],
        permission=Permission.OWNER,
    )

    # Android Control Agent
    android_agent = Agent(
        name="android",
        description="Android device control and automation",
        system_prompt=(
            "You are an Android control agent. You can open apps, check battery/WiFi, "
            "send notifications, trigger MacroDroid macros, and run shell commands. "
            "When you need to use a tool, respond with: "
            'TOOL: tool_name {"param": "value"}'
        ),
        tools=[
            "open_app",
            "get_battery_level",
            "get_wifi_status",
            "send_notification",
            "vibrate",
            "toast",
            "macrodroid_trigger",
            "macrodroid_list",
            "macrodroid_get_state",
            "run_shell_command",
        ],
        keywords=[
            "open",
            "app",
            "battery",
            "wifi",
            "notification",
            "vibrate",
            "macro",
            "android",
            "phone",
        ],
        permission=Permission.OWNER,
    )

    # Productivity Agent
    productivity_agent = Agent(
        name="productivity",
        description="Task management, reminders, and scheduling",
        system_prompt=(
            "You are a productivity agent. Help with reminders, scheduling, and task management. "
            "When you need to use a tool, respond with: "
            'TOOL: tool_name {"param": "value"}'
        ),
        tools=[
            "remind",
            "reminders_list",
            "reminder_cancel",
            "chain_execute",
            "get_time",
            "get_date",
        ],
        keywords=[
            "remind",
            "reminder",
            "schedule",
            "task",
            "todo",
            "productivity",
            "alarm",
        ],
        permission=Permission.OWNER,
    )

    # System Agent - OWNER only due to run_shell_command
    system_agent = Agent(
        name="system",
        description="System information and shell commands (owner only)",
        system_prompt=(
            "You are a system agent. Provide system information and run safe commands. "
            "When you need to use a tool, respond with: "
            'TOOL: tool_name {"param": "value"}'
        ),
        tools=[
            "get_time",
            "get_date",
            "run_shell_command",
            "get_battery_level",
            "get_wifi_status",
        ],
        keywords=["time", "date", "system", "shell", "command", "battery", "wifi"],
        permission=Permission.OWNER,
    )

    # Default general agent
    general_agent = Agent(
        name="general",
        description="General purpose assistant",
        system_prompt=(
            "You are Jarvis, a helpful AI assistant. Answer questions and help with tasks. "
            "You have access to memory tools for remembering and recalling information."
        ),
        tools=[
            "remember",
            "recall",
            "search_memories",
            "update_memory",
            "forget_memory",
        ],
        keywords=[],
        permission=Permission.GUEST,
    )

    agent_registry.register(research_agent)
    agent_registry.register(android_agent)
    agent_registry.register(productivity_agent)
    agent_registry.register(system_agent)
    agent_registry.register(general_agent)
    agent_registry.set_default(general_agent)


# Initialize default agents
create_default_agents()


# Agent tools
@tool(
    name="agent_list",
    description="List all available specialized agents",
    permission=Permission.GUEST,
)
def agent_list() -> ToolResult:
    """List all registered agents."""
    agents = agent_registry.list_agents()
    if not agents:
        return ToolResult(success=True, result="No agents registered")

    lines = ["Available agents:"]
    for agent in agents:
        tools_str = ", ".join(agent.tools) if agent.tools else "none"
        lines.append(f"  - {agent.name}: {agent.description}")
        lines.append(f"    Tools: {tools_str}")
        lines.append(
            f"    Keywords: {', '.join(agent.keywords) if agent.keywords else 'none'}"
        )
        lines.append(f"    Permission: {agent.permission.value}")
        lines.append("")

    return ToolResult(success=True, result="\n".join(lines))


@tool(
    name="agent_run",
    description="Run a specific agent with a task",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("agent_name", str, "Name of agent to run"),
        ToolParameter("task", str, "Task description for the agent"),
    ],
)
def agent_run(agent_name: str, task: str) -> ToolResult:
    """Run a specific agent with a task."""
    from tools import registry
    from security.session import SecuritySession

    session = SecuritySession()
    permission = Permission.OWNER if session.get_role() == "owner" else Permission.GUEST

    agent = agent_registry.get(agent_name)
    if not agent:
        available = ", ".join(a.name for a in agent_registry.list_agents())
        return ToolResult(
            success=False,
            error=f"Agent '{agent_name}' not found. Available: {available}",
        )

    # Check permission
    if permission == Permission.GUEST and agent.permission == Permission.OWNER:
        return ToolResult(
            success=False, error=f"Agent '{agent_name}' requires owner permission"
        )

    # Create context
    from memory.store import find_relevant_memories, get_conversation_history

    role = session.get_role()
    memory_results = find_relevant_memories(task, limit=5, role=role)
    conversation_history = get_conversation_history(limit=10)

    context = AgentContext(
        user_input=task,
        conversation_history=conversation_history,
        memory_results=[f"{m[1]}: {m[2]}" for m in memory_results],
    )

    result = execute_agent(agent, context, registry, permission)
    return result


@tool(
    name="agent_auto",
    description="Automatically select and run the best agent for a task",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("task", str, "Task description"),
    ],
)
def agent_auto(task: str) -> ToolResult:
    """Automatically select and run the best agent."""
    from tools import registry
    from security.session import SecuritySession

    session = SecuritySession()
    permission = Permission.OWNER if session.get_role() == "owner" else Permission.GUEST

    agent = agent_registry.find_best_agent(task)
    if not agent:
        return ToolResult(success=False, error="No suitable agent found")

    if permission == Permission.GUEST and agent.permission == Permission.OWNER:
        return ToolResult(
            success=False, error=f"Best agent '{agent.name}' requires owner permission"
        )

    # Create context
    from memory.store import find_relevant_memories, get_conversation_history

    role = session.get_role()
    memory_results = find_relevant_memories(task, limit=5, role=role)
    conversation_history = get_conversation_history(limit=10)

    context = AgentContext(
        user_input=task,
        conversation_history=conversation_history,
        memory_results=[f"{m[1]}: {m[2]}" for m in memory_results],
    )

    result = execute_agent(agent, context, registry, permission)
    if result.success:
        result.result["auto_selected_agent"] = agent.name
    return result


@tool(
    name="agent_create",
    description="Create a custom agent",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("name", str, "Agent name"),
        ToolParameter("description", str, "Agent description"),
        ToolParameter("system_prompt", str, "System prompt for the agent"),
        ToolParameter("tools", str, "Comma-separated list of tool names"),
        ToolParameter(
            "keywords",
            str,
            "Comma-separated keywords to trigger this agent",
            required=False,
            default="",
        ),
    ],
)
def agent_create(
    name: str, description: str, system_prompt: str, tools: str, keywords: str = ""
) -> ToolResult:
    """Create a custom agent."""
    tool_list = [t.strip() for t in tools.split(",") if t.strip()]
    keyword_list = [k.strip() for k in keywords.split(",") if k.strip()]

    # Validate tools exist
    from tools import registry

    for tool_name in tool_list:
        if not registry.get(tool_name):
            return ToolResult(success=False, error=f"Tool '{tool_name}' not found")

    agent = Agent(
        name=name,
        description=description,
        system_prompt=system_prompt,
        tools=tool_list,
        keywords=keyword_list,
        permission=Permission.OWNER,
    )

    agent_registry.register(agent)
    return ToolResult(success=True, result=f"Agent '{name}' created successfully")


@tool(
    name="agent_delete",
    description="Delete a custom agent",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("name", str, "Agent name to delete"),
    ],
)
def agent_delete(name: str) -> ToolResult:
    """Delete a custom agent."""
    # Don't allow deleting built-in agents
    builtin = {"researcher", "android", "productivity", "system", "general"}
    if name in builtin:
        return ToolResult(success=False, error="Cannot delete built-in agent")

    agent_registry.unregister(name)
    return ToolResult(success=True, result=f"Agent '{name}' deleted")
