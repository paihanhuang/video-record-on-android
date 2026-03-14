"""Tests for recorder.cli module."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from click.testing import CliRunner

from recorder.capture import (
    NoActiveSessionError,
    SessionAlreadyRunningError,
    SessionInfo,
)
from recorder.cli import main
from recorder.device import (
    AdbNotFoundError,
    AndroidDevice,
    NoDevicesError,
)
from recorder.output import CaptureMetadata


MOCK_DEVICE = AndroidDevice(
    serial="HA2C7G2F",
    model="TB321FU",
    android_version="16",
    sdk_version=36,
    transport_id="1",
)

MOCK_SESSION = SessionInfo(
    pid=12345,
    port=8080,
    session_id="20260313T120000Z_HA2C7G2F",
    device_serial="HA2C7G2F",
    started="20260313T120000Z",
    capture_dir="captures",
    url_filter=None,
)


class TestHelp:
    def test_help_lists_all_subcommands(self) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["--help"])
        assert result.exit_code == 0
        for cmd in ("devices", "setup", "start", "stop", "list"):
            assert cmd in result.output


class TestDevicesCommand:
    @patch("recorder.cli.list_devices", return_value=[MOCK_DEVICE])
    def test_with_device(self, mock_list: object) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["devices"])
        assert result.exit_code == 0
        assert "HA2C7G2F" in result.output
        assert "TB321FU" in result.output
        assert "SERIAL" in result.output
        assert "MODEL" in result.output

    @patch("recorder.cli.list_devices", return_value=[])
    def test_no_devices(self, mock_list: object) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["devices"])
        assert result.exit_code == 1
        assert "No devices connected." in result.output

    @patch("recorder.cli.list_devices", side_effect=AdbNotFoundError())
    def test_no_adb(self, mock_list: object) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["devices"])
        assert result.exit_code == 1
        assert "adb not found" in result.output


class TestSetupCommand:
    @patch("recorder.cli.set_device_proxy")
    @patch("recorder.cli.setup_adb_reverse")
    @patch("recorder.cli.install_user_cert")
    @patch("recorder.cli.get_mitmproxy_cert_path", return_value="/home/user/.mitmproxy/mitmproxy-ca-cert.pem")
    @patch("recorder.cli.require_single_device", return_value=MOCK_DEVICE)
    def test_setup_configures_device(
        self, mock_dev: object, mock_cert: object, mock_install: object,
        mock_reverse: object, mock_proxy: object,
    ) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["setup"])
        assert result.exit_code == 0
        assert "proxy configured" in result.output
        mock_install.assert_called_once()
        mock_reverse.assert_called_once_with("HA2C7G2F", 8080)
        mock_proxy.assert_called_once_with("HA2C7G2F", "127.0.0.1", 8080)

    @patch("recorder.cli.remove_device_cert")
    @patch("recorder.cli.clear_adb_reverse")
    @patch("recorder.cli.clear_device_proxy")
    @patch("recorder.cli.require_single_device", return_value=MOCK_DEVICE)
    def test_setup_clean(
        self, mock_dev: object, mock_clear_proxy: object,
        mock_clear_reverse: object, mock_remove_cert: object,
    ) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["setup", "--clean"])
        assert result.exit_code == 0
        assert "removed" in result.output
        mock_clear_proxy.assert_called_once_with("HA2C7G2F")
        mock_clear_reverse.assert_called_once_with("HA2C7G2F", 8080)
        mock_remove_cert.assert_called_once_with("HA2C7G2F")

    @patch("recorder.cli.require_single_device", side_effect=NoDevicesError())
    def test_setup_no_device(self, mock_dev: object) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["setup"])
        assert result.exit_code == 1


class TestStartCommand:
    @patch("recorder.cli.start_session", return_value=MOCK_SESSION)
    @patch("recorder.cli.require_single_device", return_value=MOCK_DEVICE)
    def test_start_begins_session(self, mock_dev: object, mock_start: object) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["start"])
        assert result.exit_code == 0
        assert "Recording started" in result.output
        assert "20260313T120000Z_HA2C7G2F" in result.output

    @patch("recorder.cli.start_session", side_effect=SessionAlreadyRunningError("existing"))
    @patch("recorder.cli.require_single_device", return_value=MOCK_DEVICE)
    def test_start_already_running(self, mock_dev: object, mock_start: object) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["start"])
        assert result.exit_code == 1
        assert "already running" in result.output.lower()

    @patch("recorder.cli.require_single_device", side_effect=NoDevicesError())
    def test_start_no_device(self, mock_dev: object) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["start"])
        assert result.exit_code == 1

    @patch("recorder.cli.start_session", return_value=MOCK_SESSION)
    @patch("recorder.cli.require_single_device", return_value=MOCK_DEVICE)
    def test_start_with_filter(self, mock_dev: object, mock_start: object) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["start", "--filter", r"cdn\.example"])
        assert result.exit_code == 0
        assert "Filter" in result.output


class TestStopCommand:
    @patch("recorder.cli.CaptureStore.list_captures", return_value=[])
    @patch("recorder.cli.clear_adb_reverse")
    @patch("recorder.cli.clear_device_proxy")
    @patch("recorder.cli.stop_session", return_value=MOCK_SESSION)
    def test_stop_ends_session(
        self, mock_stop: object, mock_clear_proxy: object,
        mock_clear_reverse: object, mock_captures: object,
    ) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["stop"])
        assert result.exit_code == 0
        assert "Recording stopped" in result.output
        mock_clear_proxy.assert_called_once_with("HA2C7G2F")
        mock_clear_reverse.assert_called_once_with("HA2C7G2F", 8080)

    @patch("recorder.cli.stop_session", side_effect=NoActiveSessionError())
    def test_stop_no_session(self, mock_stop: object) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["stop"])
        assert result.exit_code == 1
        assert "No active" in result.output


class TestListCommand:
    @patch("recorder.cli.CaptureStore.list_captures")
    def test_list_with_captures(self, mock_list: MagicMock) -> None:
        mock_list.return_value = [
            CaptureMetadata(
                url="https://example.com/video.mp4",
                mime_type="video/mp4",
                size=1024,
                timestamp="20260313T120000Z",
                filepath="session1/file.mp4",
                response_headers={},
                device_serial="HA2C7G2F",
                session_id="session1",
            ),
        ]
        runner = CliRunner()
        result = runner.invoke(main, ["list"])
        assert result.exit_code == 0
        assert "TIMESTAMP" in result.output
        assert "SIZE" in result.output
        assert "MIME" in result.output
        assert "URL" in result.output
        assert "video/mp4" in result.output
        assert "1 capture(s)" in result.output

    @patch("recorder.cli.CaptureStore.list_captures", return_value=[])
    def test_list_empty(self, mock_list: object) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["list"])
        assert result.exit_code == 0
        assert "No captures found" in result.output

    @patch("recorder.cli.CaptureStore.list_captures")
    def test_list_with_session_filter(self, mock_list: MagicMock) -> None:
        mock_list.return_value = []
        runner = CliRunner()
        result = runner.invoke(main, ["list", "--session", "session1"])
        mock_list.assert_called_once_with("captures", "session1")
