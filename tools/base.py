"""
Base tool framework with permission system.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import inspect


class Permission(Enum):
    GUEST = "guest"
    OWNER = "owner"
    SYSTEM = "system"


@dataclass
class ToolParameter:
    name: str
    type: type
    description: str
    required: bool = True
    default: Any = None


@dataclass
class ToolResult:
    success: bool
    result: Any = None
    error: str = None

    def to_dict(self) -> Dict:
        return {"success": self.success, "result": self.result, "error": self.error}


class Tool(ABC):
    """Base class for all tools."""

    name: str = ""
    description: str = ""
    permission: Permission = Permission.GUEST
    parameters: List[ToolParameter] = []

    @abstractmethod
    def execute(self, **kwargs) -> ToolResult:
        """Execute the tool with given parameters."""
        pass

    def validate_params(self, kwargs: Dict) -> Optional[str]:
        """Validate parameters. Returns error message if invalid."""
        for param in self.parameters:
            if param.required and param.name not in kwargs:
                return f"Missing required parameter: {param.name}"
            if param.name in kwargs:
                value = kwargs[param.name]
                if not isinstance(value, param.type):
                    try:
                        kwargs[param.name] = param.type(value)
                    except (ValueError, TypeError):
                        return f"Parameter {param.name} must be of type {param.type.__name__}"
        return None


class FunctionTool(Tool):
    """Tool created from a function."""

    def __init__(
        self,
        func: Callable,
        name: str = None,
        description: str = None,
        permission: Permission = Permission.GUEST,
        parameters: List[ToolParameter] = None,
    ):
        self._func = func
        self.name = name or func.__name__
        self.description = description or func.__doc__ or ""
        self.permission = permission
        self.parameters = parameters or self._infer_parameters()

    def _infer_parameters(self) -> List[ToolParameter]:
        """Infer parameters from function signature."""
        sig = inspect.signature(self._func)
        params = []
        for name, param in sig.parameters.items():
            if name in ("self", "cls"):
                continue
            param_type = (
                param.annotation if param.annotation != inspect.Parameter.empty else str
            )
            default = (
                param.default if param.default != inspect.Parameter.empty else None
            )
            required = default is None
            params.append(
                ToolParameter(
                    name=name,
                    type=param_type,
                    description=f"Parameter {name}",
                    required=required,
                    default=default,
                )
            )
        return params

    def execute(self, **kwargs) -> ToolResult:
        try:
            error = self.validate_params(kwargs)
            if error:
                return ToolResult(success=False, error=error)

            result = self._func(**kwargs)
            if isinstance(result, ToolResult):
                return result
            return ToolResult(success=True, result=result)
        except Exception as e:
            return ToolResult(success=False, error=str(e))


class ToolRegistry:
    """Registry for managing tools."""

    def __init__(self):
        self._tools: Dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """Register a tool."""
        self._tools[tool.name] = tool

    def unregister(self, name: str) -> None:
        """Unregister a tool."""
        self._tools.pop(name, None)

    def get(self, name: str) -> Optional[Tool]:
        """Get a tool by name."""
        return self._tools.get(name)

    def list_tools(self, permission: Permission = None) -> List[Tool]:
        """List all tools, optionally filtered by permission."""
        tools = list(self._tools.values())
        if permission:
            tools = [t for t in tools if t.permission == permission]
        return tools

    def execute(self, name: str, permission: Permission, **kwargs) -> ToolResult:
        """Execute a tool with permission check."""
        tool = self._tools.get(name)
        if not tool:
            return ToolResult(success=False, error=f"Tool not found: {name}")

        # Check permission
        if not self._check_permission(tool.permission, permission):
            return ToolResult(
                success=False,
                error=f"Permission denied: {tool.permission.value} required",
            )

        return tool.execute(**kwargs)

    def _check_permission(self, required: Permission, actual: Permission) -> bool:
        """Check if actual permission satisfies required."""
        hierarchy = {Permission.GUEST: 0, Permission.OWNER: 1, Permission.SYSTEM: 2}
        return hierarchy[actual] >= hierarchy[required]


def tool(
    name: str = None,
    description: str = None,
    permission: Permission = Permission.GUEST,
    parameters: List[ToolParameter] = None,
):
    """Decorator to create a tool from a function."""

    def decorator(func: Callable) -> FunctionTool:
        return FunctionTool(
            func=func,
            name=name,
            description=description,
            permission=permission,
            parameters=parameters,
        )

    return decorator
