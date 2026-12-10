"""
Tests for plugin system.
"""

import pytest
import sys
import os
from pathlib import Path
from unittest.mock import patch, MagicMock

from tools.plugin import PluginManager, PluginMetadata, Plugin, create_plugin_manager
from tools.base import ToolRegistry


class TestPluginManager:
    """Tests for PluginManager."""

    def test_plugin_manager_initialization(self):
        """Test plugin manager initializes correctly."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")
        assert pm.plugins_dir == Path("plugins")
        assert pm.plugins == {}
        assert pm._load_order == []

    def test_discover_plugins(self):
        """Test plugin discovery."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")
        plugins = pm.discover_plugins()

        # Should find our example plugin
        assert len(plugins) >= 1
        plugin_names = [p.name for p in plugins]
        assert "example_plugin" in plugin_names

    def test_load_plugin(self):
        """Test loading a plugin."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")

        # Find the plugin path
        plugins = pm.discover_plugins()
        example_plugin_path = next(p for p in plugins if p.name == "example_plugin")

        result = pm.load_plugin(example_plugin_path)

        assert result is True
        assert "example_plugin" in pm.plugins
        plugin = pm.plugins["example_plugin"]
        assert plugin.metadata.name == "example_plugin"
        assert plugin.metadata.version == "1.0.0"
        assert len(plugin.tools) >= 4  # weather, timezone, unix_time, calc

    def test_unload_plugin(self):
        """Test unloading a plugin."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")

        plugins = pm.discover_plugins()
        example_plugin_path = next(p for p in plugins if p.name == "example_plugin")
        pm.load_plugin(example_plugin_path)

        result = pm.unload_plugin("example_plugin")

        assert result is True
        assert "example_plugin" not in pm.plugins

    def test_load_all(self):
        """Test loading all plugins."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")
        count = pm.load_all()
        assert count >= 1

    def test_list_plugins(self):
        """Test listing loaded plugins."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")

        plugins = pm.discover_plugins()
        example_plugin_path = next(p for p in plugins if p.name == "example_plugin")
        pm.load_plugin(example_plugin_path)

        plugins_list = pm.list_plugins()
        assert len(plugins_list) >= 1
        plugin_info = next(p for p in plugins_list if p["name"] == "example_plugin")
        assert plugin_info["version"] == "1.0.0"
        assert plugin_info["description"] == "Weather and time utilities plugin"
        assert "weather" in plugin_info["tools"]
        assert "timezone" in plugin_info["tools"]
        assert "unix_time" in plugin_info["tools"]
        assert "calc" in plugin_info["tools"]

    def test_get_plugin(self):
        """Test getting a plugin by name."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")

        plugins = pm.discover_plugins()
        example_plugin_path = next(p for p in plugins if p.name == "example_plugin")
        pm.load_plugin(example_plugin_path)

        plugin = pm.get_plugin("example_plugin")
        assert plugin is not None
        assert plugin.metadata.name == "example_plugin"

        # Non-existent
        plugin = pm.get_plugin("nonexistent")
        assert plugin is None

    def test_load_nonexistent_plugin(self):
        """Test loading nonexistent plugin fails gracefully."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")
        result = pm.load_plugin(Path("plugins/nonexistent"))
        assert result is False

    def test_unload_not_loaded_plugin(self):
        """Test unloading not-loaded plugin fails gracefully."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")
        result = pm.unload_plugin("example_plugin")
        assert result is False


class TestPluginTools:
    """Tests for plugin tools functionality."""

    def test_weather_tool_registered(self):
        """Test weather tool is registered after plugin load."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")

        plugins = pm.discover_plugins()
        example_plugin_path = next(p for p in plugins if p.name == "example_plugin")
        pm.load_plugin(example_plugin_path)

        # Check tool is in registry
        tool = registry.get("weather")
        assert tool is not None
        assert tool.name == "weather"
        assert tool.permission.value == "guest"
        param_names = [p.name for p in tool.parameters]
        assert "location" in param_names
        assert "api_key" in param_names

    def test_timezone_tool(self):
        """Test timezone tool."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")

        plugins = pm.discover_plugins()
        example_plugin_path = next(p for p in plugins if p.name == "example_plugin")
        pm.load_plugin(example_plugin_path)

        tool = registry.get("timezone")
        assert tool is not None
        result = tool.execute(timezone_str="UTC")
        assert result.success is True
        assert "current_time" in result.result
        assert result.result["timezone"] == "UTC"

    def test_unix_time_tool(self):
        """Test unix_time tool."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")

        plugins = pm.discover_plugins()
        example_plugin_path = next(p for p in plugins if p.name == "example_plugin")
        pm.load_plugin(example_plugin_path)

        tool = registry.get("unix_time")
        assert tool is not None

        # Test 'now' action
        result = tool.execute(action="now")
        assert result.success is True
        assert "unix_timestamp" in result.result
        assert isinstance(result.result["unix_timestamp"], int)

        # Test 'from_unix' action
        result = tool.execute(action="from_unix", value="0")
        assert result.success is True
        assert result.result["unix_timestamp"] == 0

        # Test 'to_unix' action
        result = tool.execute(action="to_unix", value="1970-01-01T00:00:00+00:00")
        assert result.success is True
        assert result.result["unix_timestamp"] == 0

    def test_calculator_tool(self):
        """Test calculator class-based tool."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")

        plugins = pm.discover_plugins()
        example_plugin_path = next(p for p in plugins if p.name == "example_plugin")
        pm.load_plugin(example_plugin_path)

        tool = registry.get("calc")
        assert tool is not None

        result = tool.execute(operation="add", a=5, b=3)
        assert result.success is True
        assert result.result["result"] == 8

        result = tool.execute(operation="div", a=10, b=2)
        assert result.success is True
        assert result.result["result"] == 5

        result = tool.execute(operation="div", a=10, b=0)
        assert result.success is False
        assert "Division by zero" in result.error

    def test_plugin_unload_removes_tools(self):
        """Test unloading plugin removes its tools from registry."""
        registry = ToolRegistry()
        pm = PluginManager(registry, plugins_dir="plugins")

        plugins = pm.discover_plugins()
        example_plugin_path = next(p for p in plugins if p.name == "example_plugin")
        pm.load_plugin(example_plugin_path)

        # Tool should exist
        assert registry.get("weather") is not None
        assert registry.get("timezone") is not None
        assert registry.get("unix_time") is not None
        assert registry.get("calc") is not None

        # Unload
        pm.unload_plugin("example_plugin")

        # Tools should be removed
        assert registry.get("weather") is None
        assert registry.get("timezone") is None
        assert registry.get("unix_time") is None
        assert registry.get("calc") is None


class TestCreatePluginManager:
    """Tests for create_plugin_manager helper."""

    def test_create_plugin_manager(self):
        """Test create_plugin_manager attaches to registry."""
        registry = ToolRegistry()
        pm = create_plugin_manager(registry, "plugins")

        assert pm is not None
        assert hasattr(registry, "plugin_manager")
        assert registry.plugin_manager is pm


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
