"""
Jarvis Tool System
Permission-controlled tools for Android integration.
"""

from tools.base import Tool, ToolRegistry, tool, Permission
from tools.android import (
    open_app,
    get_battery_level,
    get_wifi_status,
    send_notification,
    vibrate,
    toast,
)
from tools.system import (
    get_time,
    get_date,
    run_shell_command,
    get_battery_level as system_get_battery_level,
    battery_saver,
    reduce_polling,
    system_status,
)
from tools.macrodroid import (
    macrodroid_trigger,
    macrodroid_list,
    macrodroid_get_state,
    macrodroid_set_state,
)
from tools.chaining import (
    chain_create,
    chain_add_step,
    chain_execute,
    chain_save,
    chain_load,
    chain_list,
    ToolChain,
    ChainResult,
)
from tools.reminders import (
    remind,
    reminders_list,
    reminder_cancel,
    reminder_clear_done,
    reminder_test,
    ReminderManager,
    parse_time_expression,
)
from tools.agents import (
    agent_list,
    agent_run,
    agent_auto,
    agent_create,
    agent_delete,
    Agent,
    AgentRegistry,
    agent_registry,
)
from tools.web_search import web_search_func
from tools.files import file_ops_func
from tools.code_exec import code_exec_func
from tools.sensors import (
    sensor_func,
    contacts_func,
    sms_func,
    calendar_func,
    media_func,
)
from tools.plugin import (
    plugin_list,
    plugin_load,
    plugin_unload,
    plugin_reload,
    create_plugin_manager,
    PluginManager,
)

__all__ = [
    "Tool",
    "ToolRegistry",
    "tool",
    "Permission",
    "open_app",
    "get_battery_level",
    "get_wifi_status",
    "send_notification",
    "vibrate",
    "toast",
    "get_time",
    "get_date",
    "run_shell_command",
    "system_get_battery_level",
    "battery_saver",
    "reduce_polling",
    "system_status",
    "macrodroid_trigger",
    "macrodroid_list",
    "macrodroid_get_state",
    "macrodroid_set_state",
    "chain_create",
    "chain_add_step",
    "chain_execute",
    "chain_save",
    "chain_load",
    "chain_list",
    "ToolChain",
    "ChainResult",
    "remind",
    "reminders_list",
    "reminder_cancel",
    "reminder_clear_done",
    "reminder_test",
    "ReminderManager",
    "parse_time_expression",
    "agent_list",
    "agent_run",
    "agent_auto",
    "agent_create",
    "agent_delete",
    "Agent",
    "AgentRegistry",
    "agent_registry",
    "web_search_func",
    "file_ops_func",
    "code_exec_func",
    "sensor_func",
    "contacts_func",
    "sms_func",
    "calendar_func",
    "media_func",
    "plugin_list",
    "plugin_load",
    "plugin_unload",
    "plugin_reload",
    "create_plugin_manager",
    "PluginManager",
]

# Default registry instance
registry = ToolRegistry()

# Register built-in tools
registry.register(open_app)
registry.register(get_battery_level)
registry.register(get_wifi_status)
registry.register(send_notification)
registry.register(vibrate)
registry.register(toast)
registry.register(get_time)
registry.register(get_date)
registry.register(run_shell_command)
registry.register(system_get_battery_level)
registry.register(battery_saver)
registry.register(reduce_polling)
registry.register(system_status)
registry.register(macrodroid_trigger)
registry.register(macrodroid_list)
registry.register(macrodroid_get_state)
registry.register(macrodroid_set_state)
registry.register(chain_create)
registry.register(chain_add_step)
registry.register(chain_execute)
registry.register(chain_save)
registry.register(chain_load)
registry.register(chain_list)
registry.register(remind)
registry.register(reminders_list)
registry.register(reminder_cancel)
registry.register(reminder_clear_done)
registry.register(reminder_test)
registry.register(agent_list)
registry.register(agent_run)
registry.register(agent_auto)
registry.register(agent_create)
registry.register(agent_delete)
registry.register(web_search_func)
registry.register(file_ops_func)
registry.register(code_exec_func)
registry.register(sensor_func)
registry.register(contacts_func)
registry.register(sms_func)
registry.register(calendar_func)
registry.register(media_func)

# Register plugin tools
registry.register(plugin_list)
registry.register(plugin_load)
registry.register(plugin_unload)
registry.register(plugin_reload)

# Initialize plugin manager
create_plugin_manager(registry, "plugins")
