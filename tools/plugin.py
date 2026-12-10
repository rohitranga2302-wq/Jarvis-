#!/usr/bin/env python3
"""
Plugin system for extending Jarvis with custom tools, agents, and behaviors.
"""

import importlib.util
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from tools.base import (
    Tool,
    ToolRegistry,
    ToolResult,
    Permission,
    FunctionTool,
    tool,
    ToolParameter,
)


@dataclass
class PluginMetadata:
    """Metadata for a plugin."""

    name: str
    version: str
    description: str
    author: str = ""
    dependencies: List[str] = field(default_factory=list)
    permissions: List[str] = field(default_factory=list)  # Required permissions
    entry_point: str = "register"  # Function name to call


@dataclass
class Plugin:
    """A loaded plugin."""

    metadata: PluginMetadata
    module: Any = None
    tools: List[Tool] = field(default_factory=list)
    enabled: bool = True


class PluginManager:
    """Manages loading, unloading, and registering plugins."""

    def __init__(self, tool_registry: ToolRegistry, plugins_dir: str = "plugins"):
        self.tool_registry = tool_registry
        self.plugins_dir = Path(plugins_dir)
        self.plugins: Dict[str, Plugin] = {}
        self._load_order: List[str] = []

    def discover_plugins(self) -> List[Path]:
        """Find all plugin directories."""
        if not self.plugins_dir.exists():
            return []
        return [
            p
            for p in self.plugins_dir.iterdir()
            if p.is_dir() and (p / "plugin.json").exists()
        ]

    def load_plugin(self, plugin_path: Path) -> bool:
        """Load a single plugin from directory."""
        try:
            # Read metadata
            with open(plugin_path / "plugin.json") as f:
                metadata_dict = json.load(f)
            metadata = PluginMetadata(**metadata_dict)

            # Check if already loaded
            if metadata.name in self.plugins:
                return False

            # Add to Python path
            sys.path.insert(0, str(plugin_path))

            # Load module
            spec = importlib.util.spec_from_file_location(
                f"jarvis_plugin_{metadata.name}", plugin_path / "plugin.py"
            )
            if spec is None or spec.loader is None:
                return False

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            # Call entry point
            entry_func = getattr(module, metadata.entry_point, None)
            if not entry_func:
                return False

            # Create plugin object
            plugin = Plugin(metadata=metadata, module=module)

            # Register tools from TOOLS list
            if hasattr(module, "TOOLS"):
                for tool_obj in module.TOOLS:
                    self.tool_registry.register(tool_obj)
                    plugin.tools.append(tool_obj)

            # Also register any FunctionTool objects created by @tool decorator
            # that are in the module's namespace
            from tools.base import FunctionTool

            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if isinstance(attr, FunctionTool):
                    self.tool_registry.register(attr)
                    plugin.tools.append(attr)

            # Register agents if available
            if hasattr(module, "AGENTS"):
                from tools.agents import agent_registry

                for agent in module.AGENTS:
                    agent_registry.register(agent)

            self.plugins[metadata.name] = plugin
            self._load_order.append(metadata.name)
            return True

        except Exception as e:
            print(f"Failed to load plugin {plugin_path.name}: {e}")
            return False

    def unload_plugin(self, name: str) -> bool:
        """Unload a plugin by name."""
        if name not in self.plugins:
            return False

        plugin = self.plugins[name]

        # Unregister tools
        for tool_obj in plugin.tools:
            self.tool_registry.unregister(tool_obj.name)

        # Remove from Python path
        plugin_dir = self.plugins_dir / name
        if str(plugin_dir) in sys.path:
            sys.path.remove(str(plugin_dir))

        del self.plugins[name]
        self._load_order.remove(name)
        return True

    def load_all(self) -> int:
        """Load all discovered plugins."""
        count = 0
        for plugin_path in self.discover_plugins():
            if self.load_plugin(plugin_path):
                count += 1
        return count

    def list_plugins(self) -> List[Dict]:
        """List all loaded plugins."""
        return [
            {
                "name": p.metadata.name,
                "version": p.metadata.version,
                "description": p.metadata.description,
                "author": p.metadata.author,
                "enabled": p.enabled,
                "tools": [t.name for t in p.tools],
            }
            for p in self.plugins.values()
        ]

    def get_plugin(self, name: str) -> Optional[Plugin]:
        """Get a plugin by name."""
        return self.plugins.get(name)


# Built-in plugin tools
@tool(
    name="plugin_list",
    description="List all loaded plugins",
    permission=Permission.GUEST,
)
def plugin_list() -> ToolResult:
    """List all loaded plugins."""
    from tools import registry

    # Plugin manager would be attached to registry
    if hasattr(registry, "plugin_manager"):
        plugins = registry.plugin_manager.list_plugins()
        if not plugins:
            return ToolResult(success=True, result="No plugins loaded")
        lines = ["Loaded plugins:"]
        for p in plugins:
            lines.append(f"  - {p['name']} v{p['version']}: {p['description']}")
            if p["tools"]:
                lines.append(f"    Tools: {', '.join(p['tools'])}")
        return ToolResult(success=True, result="\n".join(lines))
    return ToolResult(success=True, result="Plugin system not initialized")


@tool(
    name="plugin_load",
    description="Load a plugin by directory name",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("name", str, "Plugin directory name"),
    ],
)
def plugin_load(name: str) -> ToolResult:
    """Load a plugin."""
    from tools import registry

    if hasattr(registry, "plugin_manager"):
        pm = registry.plugin_manager
        plugin_path = pm.plugins_dir / name
        if pm.load_plugin(plugin_path):
            return ToolResult(success=True, result=f"Plugin '{name}' loaded")
        return ToolResult(success=False, error=f"Failed to load plugin '{name}'")
    return ToolResult(success=False, error="Plugin system not initialized")


@tool(
    name="plugin_unload",
    description="Unload a plugin by name",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("name", str, "Plugin name"),
    ],
)
def plugin_unload(name: str) -> ToolResult:
    """Unload a plugin."""
    from tools import registry

    if hasattr(registry, "plugin_manager"):
        pm = registry.plugin_manager
        if pm.unload_plugin(name):
            return ToolResult(success=True, result=f"Plugin '{name}' unloaded")
        return ToolResult(success=False, error=f"Plugin '{name}' not found")
    return ToolResult(success=False, error="Plugin system not initialized")


@tool(
    name="plugin_reload",
    description="Reload a plugin",
    permission=Permission.OWNER,
    parameters=[
        ToolParameter("name", str, "Plugin name"),
    ],
)
def plugin_reload(name: str) -> ToolResult:
    """Reload a plugin (unload then load)."""
    from tools import registry

    if hasattr(registry, "plugin_manager"):
        pm = registry.plugin_manager
        pm.unload_plugin(name)
        plugin_path = pm.plugins_dir / name
        if pm.load_plugin(plugin_path):
            return ToolResult(success=True, result=f"Plugin '{name}' reloaded")
        return ToolResult(success=False, error=f"Failed to reload plugin '{name}'")
    return ToolResult(success=False, error="Plugin system not initialized")


def create_plugin_manager(
    tool_registry: ToolRegistry, plugins_dir: str = "plugins"
) -> PluginManager:
    """Create and initialize plugin manager."""
    pm = PluginManager(tool_registry, plugins_dir)
    # Attach to registry for tool access
    tool_registry.plugin_manager = pm
    return pm
