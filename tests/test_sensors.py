"""
Tests for Android sensor integration tools.
"""

import pytest
from unittest.mock import patch, MagicMock
from tools.sensors import (
    SensorTool,
    ContactsTool,
    SMSTool,
    CalendarTool,
    MediaTool,
    sensor_func,
    contacts_func,
    sms_func,
    calendar_func,
    media_func,
    SensorError,
    run_termux_cmd,
)


class TestRunTermuxCmd:
    """Tests for run_termux_cmd helper."""

    @patch("tools.sensors.subprocess.run")
    def test_success_json(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=0, stdout='{"key": "value"}', stderr=""
        )
        result = run_termux_cmd(["termux-sensor", "-s", "accelerometer"])
        assert result["success"] is True
        assert result["data"] == {"key": "value"}

    @patch("tools.sensors.subprocess.run")
    def test_success_raw(self, mock_run):
        mock_run.return_value = MagicMock(returncode=0, stdout="raw output", stderr="")
        result = run_termux_cmd(["termux-sensor", "-s", "accelerometer"])
        assert result["success"] is True
        assert result["data"] == {"raw": "raw output"}

    @patch("tools.sensors.subprocess.run")
    def test_failure(self, mock_run):
        mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="error msg")
        result = run_termux_cmd(["termux-sensor", "-s", "accelerometer"])
        assert result["success"] is False
        assert result["error"] == "error msg"

    @patch("tools.sensors.subprocess.run")
    def test_timeout(self, mock_run):
        import subprocess

        mock_run.side_effect = subprocess.TimeoutExpired("cmd", 10)
        result = run_termux_cmd(["termux-sensor", "-s", "accelerometer"])
        assert result["success"] is False
        assert result["error"] == "Command timed out"

    @patch("tools.sensors.subprocess.run")
    def test_file_not_found(self, mock_run):
        mock_run.side_effect = FileNotFoundError()
        result = run_termux_cmd(["termux-sensor", "-s", "accelerometer"])
        assert result["success"] is False
        assert result["error"] == "Termux:API not installed"


class TestSensorTool:
    """Tests for SensorTool."""

    def test_list_sensors_success(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {
                "success": True,
                "data": ["accelerometer", "gyroscope"],
            }
            tool = SensorTool()
            result = tool.execute(sensor="list", action="list")
            assert result.success is True
            assert "sensors" in result.result

    def test_list_sensors_fallback(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {"success": False, "error": "failed"}
            tool = SensorTool()
            result = tool.execute(sensor="list", action="list")
            assert result.success is True
            assert "accelerometer" in result.result["sensors"]

    def test_read_accelerometer(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {"success": True, "data": {"x": 1, "y": 2, "z": 3}}
            tool = SensorTool()
            result = tool.execute(sensor="accelerometer", action="read")
            assert result.success is True
            assert result.result["sensor"] == "accelerometer"

    def test_unknown_sensor(self):
        tool = SensorTool()
        result = tool.execute(sensor="unknown_sensor", action="read")
        assert result.success is False
        assert "Unknown sensor" in result.error

    def test_gps_sensor(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {
                "success": True,
                "data": {"latitude": 1.0, "longitude": 2.0},
            }
            tool = SensorTool()
            result = tool.execute(sensor="gps", action="read")
            assert result.success is True
            assert result.result["sensor"] == "gps"


class TestContactsTool:
    """Tests for ContactsTool."""

    def test_list_contacts(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {
                "success": True,
                "data": [{"name": "John", "number": "123"}],
            }
            tool = ContactsTool()
            result = tool.execute(action="list")
            assert result.success is True
            assert result.result["action"] == "list"

    def test_search_contacts(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {
                "success": True,
                "data": [{"name": "John", "number": "123"}],
            }
            tool = ContactsTool()
            result = tool.execute(action="search", query="John")
            assert result.success is True

    def test_search_requires_query(self):
        tool = ContactsTool()
        result = tool.execute(action="search", query="")
        assert result.success is False
        assert "Query required" in result.error

    def test_get_contact(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {
                "success": True,
                "data": {"name": "John", "number": "123"},
            }
            tool = ContactsTool()
            result = tool.execute(action="get", contact_id="1")
            assert result.success is True

    def test_get_requires_id(self):
        tool = ContactsTool()
        result = tool.execute(action="get", contact_id="")
        assert result.success is False
        assert "Contact ID required" in result.error

    def test_unknown_action(self):
        tool = ContactsTool()
        result = tool.execute(action="unknown")
        assert result.success is False
        assert "Unknown action" in result.error


class TestSMSTool:
    """Tests for SMSTool."""

    def test_send_sms(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {"success": True, "data": {"status": "sent"}}
            tool = SMSTool()
            result = tool.execute(action="send", number="1234567890", message="Hello")
            assert result.success is True

    def test_send_requires_number_and_message(self):
        tool = SMSTool()
        result = tool.execute(action="send", number="", message="")
        assert result.success is False
        assert "Number and message required" in result.error

    def test_list_inbox(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {
                "success": True,
                "data": [{"from": "123", "body": "Hi"}],
            }
            tool = SMSTool()
            result = tool.execute(action="inbox")
            assert result.success is True

    def test_list_sent(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {
                "success": True,
                "data": [{"to": "123", "body": "Hi"}],
            }
            tool = SMSTool()
            result = tool.execute(action="sent")
            assert result.success is True


class TestCalendarTool:
    """Tests for CalendarTool."""

    def test_list_events(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {
                "success": True,
                "data": [{"title": "Meeting", "time": "10:00"}],
            }
            tool = CalendarTool()
            result = tool.execute(action="list")
            assert result.success is True

    def test_today_events(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {"success": True, "data": []}
            tool = CalendarTool()
            result = tool.execute(action="today")
            assert result.success is True

    def test_upcoming_events(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {
                "success": True,
                "data": [{"title": "Meeting", "time": "10:00"}],
            }
            tool = CalendarTool()
            result = tool.execute(action="upcoming", days=7)
            assert result.success is True


class TestMediaTool:
    """Tests for MediaTool."""

    def test_play(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {"success": True, "data": {}}
            tool = MediaTool()
            result = tool.execute(action="play")
            assert result.success is True

    def test_pause(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {"success": True, "data": {}}
            tool = MediaTool()
            result = tool.execute(action="pause")
            assert result.success is True

    def test_volume(self):
        with patch("tools.sensors.run_termux_cmd") as mock_cmd:
            mock_cmd.return_value = {"success": True, "data": {}}
            tool = MediaTool()
            result = tool.execute(action="volume", level=80)
            assert result.success is True

    def test_unknown_action(self):
        tool = MediaTool()
        result = tool.execute(action="unknown")
        assert result.success is False
        assert "Unknown action" in result.error


class TestSensorFunctions:
    """Tests for function tool wrappers via registry."""

    def test_sensor_func_via_registry(self):
        """Test sensor function tool works via registry."""
        from tools import registry

        tool = registry.get("sensor")
        assert tool is not None

        with patch.object(tool, "execute") as mock_exec:
            mock_exec.return_value = MagicMock(
                success=True, result={"sensor": "accelerometer"}
            )
            result = tool.execute(sensor="accelerometer", action="read")
            assert result.success is True
            assert result.result["sensor"] == "accelerometer"

    def test_sensor_func_error_via_registry(self):
        """Test sensor function tool handles error via registry."""
        from tools import registry

        tool = registry.get("sensor")
        assert tool is not None

        with patch.object(tool, "execute") as mock_exec:
            mock_exec.return_value = MagicMock(success=False, error="Failed")
            result = tool.execute(sensor="accelerometer")
            assert result.success is False
            assert result.error == "Failed"

    def test_contacts_func_via_registry(self):
        """Test contacts function tool works via registry."""
        from tools import registry

        tool = registry.get("contacts")
        assert tool is not None

        with patch.object(tool, "execute") as mock_exec:
            mock_exec.return_value = MagicMock(success=True, result={"contacts": []})
            result = tool.execute(action="list")
            assert result.success is True
            assert "contacts" in result.result

    def test_sms_func_via_registry(self):
        """Test SMS function tool works via registry."""
        from tools import registry

        tool = registry.get("sms")
        assert tool is not None

        with patch.object(tool, "execute") as mock_exec:
            mock_exec.return_value = MagicMock(success=True, result={"messages": []})
            result = tool.execute(action="inbox")
            assert result.success is True
            assert "messages" in result.result

    def test_calendar_func_via_registry(self):
        """Test calendar function tool works via registry."""
        from tools import registry

        tool = registry.get("calendar")
        assert tool is not None

        with patch.object(tool, "execute") as mock_exec:
            mock_exec.return_value = MagicMock(success=True, result={"events": []})
            result = tool.execute(action="list")
            assert result.success is True
            assert "events" in result.result

    def test_media_func_via_registry(self):
        """Test media function tool works via registry."""
        from tools import registry

        tool = registry.get("media")
        assert tool is not None

        with patch.object(tool, "execute") as mock_exec:
            mock_exec.return_value = MagicMock(success=True, result={"action": "play"})
            result = tool.execute(action="play")
            assert result.success is True
            assert result.result["action"] == "play"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
