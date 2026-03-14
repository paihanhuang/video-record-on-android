"""ADB device detection, selection, property querying, and proxy/cert management."""

from __future__ import annotations

import dataclasses
import re
import subprocess
import sys
from pathlib import Path


# --- Exceptions ---

class AdbError(Exception):
    """Base exception for ADB-related errors."""


class AdbNotFoundError(AdbError):
    """Raised when the adb binary is not found."""

    def __str__(self) -> str:
        return "adb not found. Install: sudo apt install android-tools-adb"


class DeviceNotFoundError(AdbError):
    """Raised when a specific device serial is not found."""

    def __init__(self, serial: str, available: list[str] | None = None) -> None:
        self.serial = serial
        self.available = available or []

    def __str__(self) -> str:
        msg = f"Device '{self.serial}' not found."
        if self.available:
            msg += f" Connected: {', '.join(self.available)}"
        return msg


class NoDevicesError(AdbError):
    """Raised when no devices are connected."""

    def __str__(self) -> str:
        return "No devices connected."


class MultipleDevicesError(AdbError):
    """Raised when multiple devices are connected and none was specified."""

    def __init__(self, serials: list[str]) -> None:
        self.serials = serials

    def __str__(self) -> str:
        return (
            f"Multiple devices connected: {', '.join(self.serials)}. "
            "Use --device to select."
        )


# --- Data ---

@dataclasses.dataclass
class AndroidDevice:
    serial: str
    model: str
    android_version: str
    sdk_version: int
    transport_id: str | None


# --- Internal ---

def _run_adb(*args: str, serial: str | None = None) -> str:
    """Run an adb command and return stdout.

    Raises AdbNotFoundError if adb is not installed.
    Raises AdbError on non-zero exit or timeout.
    """
    cmd = ["adb"]
    if serial is not None:
        cmd.extend(["-s", serial])
    cmd.extend(args)
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except FileNotFoundError:
        raise AdbNotFoundError()
    except subprocess.TimeoutExpired as exc:
        raise AdbError(f"adb command timed out: {' '.join(cmd)}") from exc
    if result.returncode != 0:
        raise AdbError(result.stderr.strip() or f"adb exited with code {result.returncode}")
    return result.stdout


def _parse_devices_output(raw: str) -> list[dict[str, str]]:
    """Parse `adb devices -l` output into a list of device info dicts.

    Only includes devices with state 'device'. Skips unauthorized, offline,
    recovery, no-permissions lines, daemon messages, and blank lines.
    """
    devices: list[dict[str, str]] = []
    past_header = False

    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue

        if line.startswith("List of devices attached"):
            past_header = True
            continue

        if not past_header:
            # Skip daemon startup messages before the header
            continue

        # Format: <serial>\t<state> [key:value ...]
        parts = line.split()
        if len(parts) < 2:
            continue

        serial = parts[0]
        state = parts[1]

        if state != "device":
            continue

        info: dict[str, str] = {"serial": serial}
        for part in parts[2:]:
            if ":" in part:
                key, _, value = part.partition(":")
                info[key] = value

        devices.append(info)

    return devices


def _get_device_props(serial: str) -> dict[str, str]:
    """Query device properties via `adb shell getprop`.

    Returns a dict with keys: model, android_version, sdk_version.
    Falls back to defaults on any failure.
    """
    defaults = {"model": "unknown", "android_version": "unknown", "sdk_version": "0"}
    try:
        raw = _run_adb("shell", "getprop", serial=serial)
    except Exception:
        return defaults

    props: dict[str, str] = {}
    prop_map = {
        "ro.product.model": "model",
        "ro.build.version.release": "android_version",
        "ro.build.version.sdk": "sdk_version",
    }
    for line in raw.splitlines():
        match = re.match(r"\[(.+?)]\s*:\s*\[(.*)]\s*$", line)
        if match:
            key, value = match.group(1), match.group(2)
            if key in prop_map:
                props[prop_map[key]] = value

    for field, default in defaults.items():
        if field not in props or not props[field]:
            props[field] = default

    return props


# --- Public API ---

def list_devices() -> list[AndroidDevice]:
    """List all connected Android devices with their properties."""
    raw = _run_adb("devices", "-l")
    parsed = _parse_devices_output(raw)

    devices: list[AndroidDevice] = []
    for entry in parsed:
        serial = entry["serial"]
        props = _get_device_props(serial)
        sdk = 0
        try:
            sdk = int(props["sdk_version"])
        except (ValueError, KeyError):
            pass
        devices.append(AndroidDevice(
            serial=serial,
            model=props.get("model", "unknown"),
            android_version=props.get("android_version", "unknown"),
            sdk_version=sdk,
            transport_id=entry.get("transport_id"),
        ))

    return devices


def get_device(serial: str) -> AndroidDevice:
    """Get a specific device by serial. Raises DeviceNotFoundError if not found."""
    devices = list_devices()
    for dev in devices:
        if dev.serial == serial:
            return dev
    raise DeviceNotFoundError(serial, [d.serial for d in devices])


def require_single_device(serial: str | None = None) -> AndroidDevice:
    """Select a device: by serial, auto-select if one, or raise on ambiguity.

    Raises:
        DeviceNotFoundError: serial given but not found
        NoDevicesError: no devices connected
        MultipleDevicesError: multiple devices and no serial specified
    """
    if serial is not None:
        return get_device(serial)

    devices = list_devices()
    if len(devices) == 0:
        raise NoDevicesError()
    if len(devices) == 1:
        return devices[0]
    raise MultipleDevicesError([d.serial for d in devices])


# --- Proxy & certificate management ---

def set_device_proxy(serial: str, host: str, port: int) -> None:
    """Set the device HTTP proxy via global settings."""
    _run_adb("shell", "settings", "put", "global", "http_proxy", f"{host}:{port}", serial=serial)


def clear_device_proxy(serial: str) -> None:
    """Remove the device HTTP proxy setting."""
    _run_adb("shell", "settings", "put", "global", "http_proxy", ":0", serial=serial)
    try:
        _run_adb("shell", "settings", "delete", "global", "http_proxy", serial=serial)
    except AdbError:
        pass


def setup_adb_reverse(serial: str, port: int) -> None:
    """Forward device port to host port via adb reverse."""
    _run_adb("reverse", f"tcp:{port}", f"tcp:{port}", serial=serial)


def clear_adb_reverse(serial: str, port: int) -> None:
    """Remove adb reverse port forwarding."""
    try:
        _run_adb("reverse", "--remove", f"tcp:{port}", serial=serial)
    except AdbError:
        pass


def get_mitmproxy_cert_path() -> str:
    """Return path to the mitmproxy CA certificate PEM file.

    If the cert doesn't exist yet, runs mitmdump briefly to generate it.
    """
    cert_dir = Path.home() / ".mitmproxy"
    pem_path = cert_dir / "mitmproxy-ca-cert.pem"
    if not pem_path.exists():
        # Generate certs using mitmproxy's CertStore API
        from mitmproxy.certs import CertStore
        cert_dir.mkdir(parents=True, exist_ok=True)
        CertStore.from_store(str(cert_dir), "mitmproxy", 2048)
    if not pem_path.exists():
        raise AdbError(
            f"mitmproxy CA certificate not found at {pem_path}. "
            "Run 'mitmdump' once to generate certificates."
        )
    return str(pem_path)


def install_user_cert(serial: str, cert_path: str) -> None:
    """Push mitmproxy CA cert to the device for user CA installation."""
    _run_adb("push", cert_path, "/sdcard/Download/mitmproxy-ca-cert.cer", serial=serial)


def remove_device_cert(serial: str) -> None:
    """Remove the pushed CA cert from the device."""
    try:
        _run_adb("shell", "rm", "-f", "/sdcard/Download/mitmproxy-ca-cert.cer", serial=serial)
    except AdbError:
        pass
