"""
Multi-step tool execution engine for complex workflows.
"""

import asyncio
import json
import operator
import re
from dataclasses import dataclass, field
from typing import Any, Optional
from tools.base import (
    ToolRegistry,
    ToolResult,
    Permission,
    FunctionTool,
    tool,
    ToolParameter,
)
from config import DEFAULT_CONFIG


# Safe condition evaluator - supports basic comparisons and logical operators
class ConditionEvaluator:
    """Safely evaluate simple conditions without eval()."""

    # Supported operators
    OPERATORS = {
        "==": operator.eq,
        "!=": operator.ne,
        "<": operator.lt,
        "<=": operator.le,
        ">": operator.gt,
        ">=": operator.ge,
        "and": lambda a, b: a and b,
        "or": lambda a, b: a or b,
        "not": operator.not_,
    }

    # Regex to parse simple conditions like "var < 20" or "var == 'value'"
    CONDITION_PATTERN = re.compile(
        r"""
        ^\s*
        (?P<left>\w+(?:\.\w+)*)\s*
        (?P<op>==|!=|<=|>=|<|>)\s*
        (?P<right>.+?)
        \s*$
    """,
        re.VERBOSE,
    )

    @classmethod
    def evaluate(cls, condition: str, context: dict) -> bool:
        """Safely evaluate a condition string against context."""
        condition = condition.strip()

        # Handle simple boolean context variables
        if condition in context:
            val = context[condition]
            if isinstance(val, bool):
                return val
            # Truthy/falsy for other types
            return bool(val)

        # Handle 'not' prefix
        if condition.startswith("not "):
            return not cls.evaluate(condition[4:].strip(), context)

        # Handle 'and' / 'or' (simple case - split and evaluate recursively)
        if " and " in condition:
            parts = [p.strip() for p in condition.split(" and ")]
            return all(cls.evaluate(p, context) for p in parts)

        if " or " in condition:
            parts = [p.strip() for p in condition.split(" or ")]
            return any(cls.evaluate(p, context) for p in parts)

        # Parse comparison: var op value
        match = cls.CONDITION_PATTERN.match(condition)
        if not match:
            raise ValueError(f"Invalid condition format: {condition}")

        left = match.group("left")
        op = match.group("op")
        right_str = match.group("right").strip()

        # Get left value from context
        left_val = context.get(left)
        if left_val is None:
            # Check for nested access like "battery.percentage"
            if "." in left:
                parts = left.split(".")
                obj = context.get(parts[0])
                for part in parts[1:]:
                    if obj is None:
                        break
                    obj = (
                        getattr(obj, part, None)
                        if hasattr(obj, part)
                        else (obj.get(part) if isinstance(obj, dict) else None)
                    )
                left_val = obj

        if left_val is None:
            raise ValueError(f"Variable not found in context: {left}")

        # Parse right value
        right_val = cls._parse_value(right_str)

        # Apply operator
        if op not in cls.OPERATORS:
            raise ValueError(f"Unsupported operator: {op}")

        try:
            return cls.OPERATORS[op](left_val, right_val)
        except TypeError:
            # Type mismatch - try string comparison
            return cls.OPERATORS[op](str(left_val), str(right_val))

    @classmethod
    def _parse_value(cls, value_str: str) -> Any:
        """Parse a value string into Python value."""
        value_str = value_str.strip()

        # String literals
        if (value_str.startswith("'") and value_str.endswith("'")) or (
            value_str.startswith('"') and value_str.endswith('"')
        ):
            return value_str[1:-1]

        # Numbers
        try:
            if "." in value_str:
                return float(value_str)
            return int(value_str)
        except ValueError:
            pass

        # Booleans
        if value_str.lower() == "true":
            return True
        if value_str.lower() == "false":
            return False

        # None
        if value_str.lower() == "none":
            return None

        # Variable reference
        return value_str


@dataclass
class ChainStep:
    """A single step in a tool chain."""

    tool_name: str
    params: dict = field(default_factory=dict)
    output_var: Optional[str] = None  # Store result in context for later steps
    condition: Optional[str] = None  # Optional condition to skip step


@dataclass
class ChainResult:
    """Result of chain execution."""

    success: bool
    results: list[ToolResult] = field(default_factory=list)
    context: dict = field(default_factory=dict)
    error: Optional[str] = None
    completed_steps: int = 0


class ToolChain:
    """Execute a sequence of tools with shared context."""

    def __init__(self, registry: ToolRegistry, permission: Permission):
        self.registry = registry
        self.permission = permission
        self.steps: list[ChainStep] = []
        self.context: dict = {}

    def add_step(
        self,
        tool_name: str,
        params: Optional[dict] = None,
        output_var: Optional[str] = None,
        condition: Optional[str] = None,
    ) -> "ToolChain":
        """Add a step to the chain."""
        self.steps.append(
            ChainStep(
                tool_name=tool_name,
                params=params or {},
                output_var=output_var,
                condition=condition,
            )
        )
        return self

    def execute(self) -> ChainResult:
        """Execute all steps in sequence (sync wrapper)."""
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        # Force sequential for sync wrapper to maintain test compatibility
        return loop.run_until_complete(self._execute_sequential())

    async def execute_async(self) -> ChainResult:
        """Execute all steps with optional parallel execution."""
        results = []
        self.context = {}

        if DEFAULT_CONFIG.parallel_tools:
            return await self._execute_parallel()
        else:
            return await self._execute_sequential()

    async def _execute_sequential(self) -> ChainResult:
        """Execute steps sequentially."""
        results = []

        for i, step in enumerate(self.steps):
            # Evaluate condition if present
            if step.condition:
                try:
                    if not ConditionEvaluator.evaluate(step.condition, self.context):
                        results.append(
                            ToolResult(
                                success=True, result=f"Skipped (condition false)"
                            )
                        )
                        continue
                except Exception as e:
                    return ChainResult(
                        success=False,
                        results=results,
                        context=self.context,
                        error=f"Condition evaluation failed: {e}",
                        completed_steps=i,
                    )

            # Resolve parameter references from context
            resolved_params = self._resolve_params(step.params, step.tool_name)

            # Execute tool
            result = self.registry.execute(
                step.tool_name, self.permission, **resolved_params
            )
            results.append(result)

            if not result.success:
                return ChainResult(
                    success=False,
                    results=results,
                    context=self.context,
                    error=f"Step {i + 1} ({step.tool_name}) failed: {result.error}",
                    completed_steps=i,  # Only count successfully completed steps
                )

            # Store result in context if output_var specified
            if step.output_var:
                self.context[step.output_var] = result.result

        return ChainResult(
            success=True,
            results=results,
            context=self.context,
            completed_steps=len(self.steps),
        )

    async def _execute_parallel(self) -> ChainResult:
        """Execute independent steps in parallel where possible."""
        results = [None] * len(self.steps)
        completed = 0

        # Group steps by dependency - steps that don't depend on each other can run in parallel
        # For simplicity, we run in batches of max_parallel_tools
        max_parallel = DEFAULT_CONFIG.max_parallel_tools

        i = 0
        while i < len(self.steps):
            # Collect batch of steps that can run in parallel
            batch = []
            batch_indices = []

            for j in range(i, min(i + max_parallel, len(self.steps))):
                step = self.steps[j]

                # Check condition
                skip = False
                if step.condition:
                    try:
                        if not ConditionEvaluator.evaluate(
                            step.condition, self.context
                        ):
                            results[j] = ToolResult(
                                success=True, result=f"Skipped (condition false)"
                            )
                            completed += 1
                            skip = True
                    except Exception as e:
                        return ChainResult(
                            success=False,
                            results=[r for r in results if r is not None],
                            context=self.context,
                            error=f"Condition evaluation failed: {e}",
                            completed_steps=completed,
                        )

                if not skip:
                    # Resolve params
                    resolved_params = self._resolve_params(step.params, step.tool_name)
                    batch.append((j, step.tool_name, resolved_params))
                    batch_indices.append(j)

            if batch:
                # Execute batch in parallel
                tasks = [
                    asyncio.to_thread(
                        self.registry.execute, tool_name, self.permission, **params
                    )
                    for _, tool_name, params in batch
                ]

                batch_results = await asyncio.gather(*tasks, return_exceptions=True)

                for (idx, tool_name, _), result in zip(batch, batch_results):
                    if isinstance(result, Exception):
                        return ChainResult(
                            success=False,
                            results=[r for r in results if r is not None],
                            context=self.context,
                            error=f"Step {idx + 1} ({tool_name}) failed: {result}",
                            completed_steps=completed,
                        )

                    results[idx] = result
                    completed += 1

                    if not result.success:
                        return ChainResult(
                            success=False,
                            results=[r for r in results if r is not None],
                            context=self.context,
                            error=f"Step {idx + 1} ({tool_name}) failed: {result.error}",
                            completed_steps=completed - 1,  # Don't count failed step
                        )

                    # Update context with output_var
                    step = self.steps[idx]
                    if step.output_var:
                        self.context[step.output_var] = result.result

            i += max_parallel

        # Filter out None results (skipped steps)
        final_results = [r for r in results if r is not None]

        return ChainResult(
            success=True,
            results=final_results,
            context=self.context,
            completed_steps=completed,
        )

    def _resolve_params(self, params: dict, tool_name: str = None) -> dict:
        """Resolve ${var} references in parameters from context."""
        resolved = {}
        # Get tool parameter types for conversion
        if tool_name is None and self.steps:
            tool_name = self.steps[0].tool_name
        tool = self.registry.get(tool_name) if tool_name else None
        param_types = {}
        if tool:
            for p in tool.parameters:
                param_types[p.name] = p.type

        for key, value in params.items():
            if (
                isinstance(value, str)
                and value.startswith("${")
                and value.endswith("}")
            ):
                var_name = value[2:-1]
                resolved[key] = self.context.get(var_name, value)
            else:
                resolved[key] = value

            # Convert type if needed
            if key in param_types:
                target_type = param_types[key]
                try:
                    if target_type is int:
                        resolved[key] = int(resolved[key])
                    elif target_type is float:
                        resolved[key] = float(resolved[key])
                    elif target_type is bool:
                        resolved[key] = str(resolved[key]).lower() in (
                            "true",
                            "1",
                            "yes",
                        )
                except (ValueError, TypeError):
                    pass  # Keep original if conversion fails
        return resolved

    def to_json(self) -> str:
        """Serialize chain to JSON."""
        return json.dumps(
            {
                "steps": [
                    {
                        "tool_name": s.tool_name,
                        "params": s.params,
                        "output_var": s.output_var,
                        "condition": s.condition,
                    }
                    for s in self.steps
                ]
            }
        )

    @classmethod
    def from_json(
        cls, json_str: str, registry: ToolRegistry, permission: Permission
    ) -> "ToolChain":
        """Deserialize chain from JSON."""
        data = json.loads(json_str)
        chain = cls(registry, permission)
        for step_data in data.get("steps", []):
            chain.add_step(
                tool_name=step_data["tool_name"],
                params=step_data.get("params", {}),
                output_var=step_data.get("output_var"),
                condition=step_data.get("condition"),
            )
        return chain


# Built-in chain tools
@tool(
    name="chain_create",
    description="Create a new tool chain for multi-step execution",
    permission=Permission.OWNER,
)
def chain_create() -> ToolResult:
    """Create a new empty chain. Returns a chain ID."""
    import uuid

    chain_id = str(uuid.uuid4())[:8]
    return ToolResult(
        success=True,
        result={
            "chain_id": chain_id,
            "message": "Chain created. Use chain_add_step to add steps.",
        },
    )


@tool(
    name="chain_add_step",
    description="Add a step to a tool chain",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("chain_id", str, "Chain identifier"),
        ToolParameter("tool_name", str, "Name of tool to execute"),
        ToolParameter(
            "params",
            dict,
            "Parameters for the tool (use ${var} for context refs)",
            required=False,
            default={},
        ),
        ToolParameter(
            "output_var",
            str,
            "Variable name to store result in context",
            required=False,
            default="",
        ),
        ToolParameter(
            "condition",
            str,
            "Python condition to skip step (e.g., 'battery_level < 20')",
            required=False,
            default="",
        ),
    ],
)
def chain_add_step(
    chain_id: str,
    tool_name: str,
    params: dict = None,
    output_var: str = "",
    condition: str = "",
) -> ToolResult:
    """Add a step to an existing chain."""
    # Note: In a real implementation, chains would be stored in a registry
    # For now, return the step definition for manual chain building
    step = {
        "tool_name": tool_name,
        "params": params or {},
        "output_var": output_var or None,
        "condition": condition or None,
    }
    return ToolResult(
        success=True,
        result={"step": step, "message": f"Step added to chain {chain_id}"},
    )


@tool(
    name="chain_execute",
    description="Execute a tool chain from JSON definition",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("chain_json", str, "JSON string defining the chain steps"),
    ],
)
def chain_execute(chain_json: str) -> ToolResult:
    """Execute a tool chain from JSON definition."""
    from tools import registry
    from security.session import SecuritySession

    session = SecuritySession()
    permission = Permission.OWNER if session.get_role() == "owner" else Permission.GUEST

    try:
        chain = ToolChain.from_json(chain_json, registry, permission)
        result = chain.execute()

        if result.success:
            return ToolResult(
                success=True,
                result={
                    "completed_steps": result.completed_steps,
                    "context": result.context,
                    "results": [r.to_dict() for r in result.results],
                },
            )
        return ToolResult(success=False, error=result.error)
    except Exception as e:
        return ToolResult(success=False, error=str(e))


@tool(
    name="chain_save",
    description="Save a tool chain to memory for later use",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("name", str, "Name to save chain as"),
        ToolParameter("chain_json", str, "JSON string defining the chain"),
    ],
)
def chain_save(name: str, chain_json: str) -> ToolResult:
    """Save a chain to memory store."""
    from memory.store import remember

    remember("chains", f"{name}: {chain_json}")
    return ToolResult(success=True, result=f"Chain '{name}' saved")


@tool(
    name="chain_load",
    description="Load a saved tool chain by name",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("name", str, "Name of saved chain"),
    ],
)
def chain_load(name: str) -> ToolResult:
    """Load a saved chain from memory."""
    from memory.store import search_memories

    results = search_memories(f"chains {name}")
    if results:
        # Extract JSON from memory (format: "name: {json}")
        content = results[0][2]
        if ":" in content:
            json_str = content.split(":", 1)[1].strip()
            return ToolResult(
                success=True, result={"name": name, "chain_json": json_str}
            )
    return ToolResult(success=False, error=f"Chain '{name}' not found")


@tool(
    name="chain_list",
    description="List all saved tool chains",
    permission=Permission.OWNER,
)
def chain_list() -> ToolResult:
    """List all saved chains."""
    from memory.store import search_memories

    results = search_memories("chains ")
    if not results:
        return ToolResult(success=True, result="No saved chains")

    chains = []
    for row in results:
        content = row[2]
        if ":" in content:
            name = content.split(":")[0].replace("chains ", "")
            chains.append(name)

    return ToolResult(
        success=True, result="Saved chains:\n" + "\n".join(f"  - {c}" for c in chains)
    )
