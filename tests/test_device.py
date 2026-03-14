"""Tests for recorder.device module."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from recorder.device import (
    AdbError,
    AdbNotFoundError,
    AndroidDevice,
    DeviceNotFoundError,
    MultipleDevicesError,
    NoDevicesError,
    _get_device_props,
    _parse_devices_output,
    clear_adb_reverse,
    clear_device_proxy,
    get_device,
    get_mitmproxy_cert_path,
    install_user_cert,
    list_devices,
    remove_device_cert,
    require_single_device,
    set_device_proxy,
    setup_adb_reverse,
)


# --- Fixtures ---

SINGLE_DEVICE_OUTPUT = """\
List of devices attached
HA2C7G2F               device usb:1-1 product:TB321FU model:TB321FU device:TB321FU transport_id:1

"""

MULTIPLE_DEVICES_OUTPUT = """\
List of devices attached
HA2C7G2F               device usb:1-1 product:TB321FU model:TB321FU device:TB321FU transport_id:1
ABCD1234               device usb:1-2 product:Pixel_6 model:Pixel_6 device:Pixel_6 transport_id:2

"""

NO_DEVICES_OUTPUT = """\
List of devices attached

"""

MIXED_STATE_OUTPUT = """\
List of devices attached
HA2C7G2F               device usb:1-1 product:TB321FU model:TB321FU device:TB321FU transport_id:1
UNAUTH01               unauthorized usb:1-2
OFFLINE1               offline usb:1-3

"""

DAEMON_PREAMBLE_OUTPUT = """\
* daemon not running; starting now at tcp:5037
* daemon started successfully
List of devices attached
HA2C7G2F               device usb:1-1 product:TB321FU model:TB321FU device:TB321FU transport_id:1

"""

GETPROP_OUTPUT = """\
[ro.product.model]: [TB321FU]
[ro.build.version.release]: [16]
[ro.build.version.sdk]: [36]
[ro.build.display.id]: [AP4A.250305.001]
"""


def _mock_run_adb_factory(devices_output: str, getprop_output: str = GETPROP_OUTPUT):
    """Create a side_effect function for _run_adb mocking."""
    def side_effect(*args: str, serial: str | None = None) -> str:
        if args == ("devices", "-l"):
            return devices_output
        if args == ("shell", "getprop"):
            return getprop_output
        raise ValueError(f"Unexpected adb call: {args}")
    return side_effect


# --- _parse_devices_output ---

class TestParseDevicesOutput:
    def test_single_device(self) -> None:
        result = _parse_devices_output(SINGLE_DEVICE_OUTPUT)
        assert len(result) == 1
        assert result[0]["serial"] == "HA2C7G2F"
        assert result[0]["transport_id"] == "1"

    def test_multiple_devices(self) -> None:
        result = _parse_devices_output(MULTIPLE_DEVICES_OUTPUT)
        assert len(result) == 2
        assert result[0]["serial"] == "HA2C7G2F"
        assert result[1]["serial"] == "ABCD1234"

    def test_no_devices(self) -> None:
        result = _parse_devices_output(NO_DEVICES_OUTPUT)
        assert result == []

    def test_skips_unauthorized_and_offline(self) -> None:
        result = _parse_devices_output(MIXED_STATE_OUTPUT)
        assert len(result) == 1
        assert result[0]["serial"] == "HA2C7G2F"

    def test_daemon_preamble(self) -> None:
        result = _parse_devices_output(DAEMON_PREAMBLE_OUTPUT)
        assert len(result) == 1
        assert result[0]["serial"] == "HA2C7G2F"

    def test_emulator_serial(self) -> None:
        raw = "List of devices attached\nemulator-5554          device product:sdk_phone transport_id:3\n"
        result = _parse_devices_output(raw)
        assert len(result) == 1
        assert result[0]["serial"] == "emulator-5554"

    def test_ip_serial(self) -> None:
        raw = "List of devices attached\n192.168.1.100:5555     device product:Pixel transport_id:4\n"
        result = _parse_devices_output(raw)
        assert len(result) == 1
        assert result[0]["serial"] == "192.168.1.100:5555"

    def test_recovery_state(self) -> None:
        raw = "List of devices attached\nABC123    recovery usb:1-1\n"
        result = _parse_devices_output(raw)
        assert result == []

    def test_no_permissions(self) -> None:
        raw = "List of devices attached\nABC123    no permissions (reason); see [URL]\n"
        result = _parse_devices_output(raw)
        assert result == []

    def test_blank_lines(self) -> None:
        raw = "\n\nList of devices attached\n\nHA2C7G2F  device model:TB321FU\n\n"
        result = _parse_devices_output(raw)
        assert len(result) == 1


# --- _get_device_props ---

class TestGetDeviceProps:
    @patch("recorder.device._run_adb", return_value=GETPROP_OUTPUT)
    def test_parses_props(self, mock_run: MagicMock) -> None:
        props = _get_device_props("HA2C7G2F")
        assert props["model"] == "TB321FU"
        assert props["android_version"] == "16"
        assert props["sdk_version"] == "36"

    @patch("recorder.device._run_adb", side_effect=Exception("connection failed"))
    def test_returns_defaults_on_failure(self, mock_run: MagicMock) -> None:
        props = _get_device_props("DEAD0000")
        assert props["model"] == "unknown"
        assert props["android_version"] == "unknown"
        assert props["sdk_version"] == "0"


# --- list_devices ---

class TestListDevices:
    @patch("recorder.device._run_adb", side_effect=_mock_run_adb_factory(SINGLE_DEVICE_OUTPUT))
    def test_single(self, mock_run: MagicMock) -> None:
        devices = list_devices()
        assert len(devices) == 1
        assert devices[0].serial == "HA2C7G2F"
        assert devices[0].model == "TB321FU"
        assert devices[0].android_version == "16"
        assert devices[0].sdk_version == 36

    @patch("recorder.device._run_adb", side_effect=_mock_run_adb_factory(MULTIPLE_DEVICES_OUTPUT))
    def test_multiple(self, mock_run: MagicMock) -> None:
        devices = list_devices()
        assert len(devices) == 2

    @patch("recorder.device._run_adb", side_effect=_mock_run_adb_factory(NO_DEVICES_OUTPUT))
    def test_none(self, mock_run: MagicMock) -> None:
        devices = list_devices()
        assert devices == []

    @patch("recorder.device._run_adb", side_effect=_mock_run_adb_factory(MIXED_STATE_OUTPUT))
    def test_skips_unauthorized(self, mock_run: MagicMock) -> None:
        devices = list_devices()
        assert len(devices) == 1
        assert devices[0].serial == "HA2C7G2F"


# --- get_device ---

class TestGetDevice:
    @patch("recorder.device._run_adb", side_effect=_mock_run_adb_factory(SINGLE_DEVICE_OUTPUT))
    def test_found(self, mock_run: MagicMock) -> None:
        dev = get_device("HA2C7G2F")
        assert dev.serial == "HA2C7G2F"

    @patch("recorder.device._run_adb", side_effect=_mock_run_adb_factory(SINGLE_DEVICE_OUTPUT))
    def test_not_found(self, mock_run: MagicMock) -> None:
        with pytest.raises(DeviceNotFoundError) as exc_info:
            get_device("NONEXIST")
        assert "NONEXIST" in str(exc_info.value)
        assert "HA2C7G2F" in str(exc_info.value)


# --- require_single_device ---

class TestRequireSingleDevice:
    @patch("recorder.device._run_adb", side_effect=_mock_run_adb_factory(SINGLE_DEVICE_OUTPUT))
    def test_auto_select(self, mock_run: MagicMock) -> None:
        dev = require_single_device()
        assert dev.serial == "HA2C7G2F"

    @patch("recorder.device._run_adb", side_effect=_mock_run_adb_factory(MULTIPLE_DEVICES_OUTPUT))
    def test_by_serial(self, mock_run: MagicMock) -> None:
        dev = require_single_device("ABCD1234")
        assert dev.serial == "ABCD1234"

    @patch("recorder.device._run_adb", side_effect=_mock_run_adb_factory(NO_DEVICES_OUTPUT))
    def test_none_connected(self, mock_run: MagicMock) -> None:
        with pytest.raises(NoDevicesError):
            require_single_device()

    @patch("recorder.device._run_adb", side_effect=_mock_run_adb_factory(MULTIPLE_DEVICES_OUTPUT))
    def test_multiple_no_serial(self, mock_run: MagicMock) -> None:
        with pytest.raises(MultipleDevicesError) as exc_info:
            require_single_device()
        msg = str(exc_info.value)
        assert "HA2C7G2F" in msg
        assert "ABCD1234" in msg
        assert "--device" in msg


# --- ADB not found ---

class TestAdbNotFound:
    @patch("subprocess.run", side_effect=FileNotFoundError())
    def test_raises_adb_not_found(self, mock_run: MagicMock) -> None:
        with pytest.raises(AdbNotFoundError) as exc_info:
            list_devices()
        assert "adb not found" in str(exc_info.value)
        assert "sudo apt install" in str(exc_info.value)


# --- Proxy & cert management ---

class TestSetDeviceProxy:
    @patch("recorder.device._run_adb")
    def test_sets_proxy(self, mock_run: MagicMock) -> None:
        set_device_proxy("HA2C7G2F", "127.0.0.1", 8080)
        mock_run.assert_called_once_with(
            "shell", "settings", "put", "global", "http_proxy", "127.0.0.1:8080",
            serial="HA2C7G2F",
        )


class TestClearDeviceProxy:
    @patch("recorder.device._run_adb")
    def test_clears_proxy(self, mock_run: MagicMock) -> None:
        clear_device_proxy("HA2C7G2F")
        assert mock_run.call_count == 2
        # First call sets to :0
        mock_run.assert_any_call(
            "shell", "settings", "put", "global", "http_proxy", ":0",
            serial="HA2C7G2F",
        )
        # Second call deletes
        mock_run.assert_any_call(
            "shell", "settings", "delete", "global", "http_proxy",
            serial="HA2C7G2F",
        )

    @patch("recorder.device._run_adb")
    def test_clears_proxy_delete_error_ignored(self, mock_run: MagicMock) -> None:
        def side_effect(*args, serial=None):
            if "delete" in args:
                raise AdbError("delete not supported")
            return ""
        mock_run.side_effect = side_effect
        # Should not raise
        clear_device_proxy("HA2C7G2F")


class TestSetupAdbReverse:
    @patch("recorder.device._run_adb")
    def test_setup_reverse(self, mock_run: MagicMock) -> None:
        setup_adb_reverse("HA2C7G2F", 8080)
        mock_run.assert_called_once_with(
            "reverse", "tcp:8080", "tcp:8080",
            serial="HA2C7G2F",
        )


class TestClearAdbReverse:
    @patch("recorder.device._run_adb")
    def test_clear_reverse(self, mock_run: MagicMock) -> None:
        clear_adb_reverse("HA2C7G2F", 8080)
        mock_run.assert_called_once_with(
            "reverse", "--remove", "tcp:8080",
            serial="HA2C7G2F",
        )

    @patch("recorder.device._run_adb", side_effect=AdbError("no reverse"))
    def test_clear_reverse_error_ignored(self, mock_run: MagicMock) -> None:
        # Should not raise
        clear_adb_reverse("HA2C7G2F", 8080)


class TestInstallUserCert:
    @patch("recorder.device._run_adb")
    def test_pushes_cert(self, mock_run: MagicMock) -> None:
        install_user_cert("HA2C7G2F", "/tmp/cert.pem")
        mock_run.assert_called_once_with(
            "push", "/tmp/cert.pem", "/sdcard/Download/mitmproxy-ca-cert.cer",
            serial="HA2C7G2F",
        )


class TestRemoveDeviceCert:
    @patch("recorder.device._run_adb")
    def test_removes_cert(self, mock_run: MagicMock) -> None:
        remove_device_cert("HA2C7G2F")
        mock_run.assert_called_once_with(
            "shell", "rm", "-f", "/sdcard/Download/mitmproxy-ca-cert.cer",
            serial="HA2C7G2F",
        )

    @patch("recorder.device._run_adb", side_effect=AdbError("file not found"))
    def test_removes_cert_error_ignored(self, mock_run: MagicMock) -> None:
        # Should not raise
        remove_device_cert("HA2C7G2F")


class TestGetMitmproxyCertPath:
    @patch("recorder.device.Path.home")
    def test_returns_path_if_exists(self, mock_home: MagicMock, tmp_path: pytest.TempPathFactory) -> None:
        mock_home.return_value = tmp_path
        cert_dir = tmp_path / ".mitmproxy"
        cert_dir.mkdir()
        pem = cert_dir / "mitmproxy-ca-cert.pem"
        pem.write_text("CERT DATA")

        result = get_mitmproxy_cert_path()
        assert result == str(pem)

    @patch("recorder.device.Path.home")
    def test_generates_cert_if_missing(self, mock_home: MagicMock, tmp_path: pytest.TempPathFactory) -> None:
        mock_home.return_value = tmp_path
        # No cert exists yet — CertStore.from_store should generate it
        result = get_mitmproxy_cert_path()
        assert "mitmproxy-ca-cert.pem" in result
        assert Path(result).exists()
