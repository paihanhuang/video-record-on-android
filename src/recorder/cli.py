"""Click CLI entry point for the recorder tool."""

from __future__ import annotations

import sys

import click

from recorder.capture import (
    NoActiveSessionError,
    SessionAlreadyRunningError,
    start_session,
    stop_session,
)
from recorder.device import (
    AdbError,
    clear_adb_reverse,
    clear_device_proxy,
    get_mitmproxy_cert_path,
    install_user_cert,
    list_devices,
    remove_device_cert,
    require_single_device,
    set_device_proxy,
    setup_adb_reverse,
)
from recorder.output import CaptureStore


@click.group()
def main() -> None:
    """CLI tool for intercepting raw video streams from Android apps."""


@main.command()
def devices() -> None:
    """List connected Android devices."""
    try:
        devs = list_devices()
    except AdbError as e:
        click.echo(str(e), err=True)
        sys.exit(1)

    if not devs:
        click.echo("No devices connected.", err=True)
        sys.exit(1)

    # Print aligned table
    headers = ("SERIAL", "MODEL", "ANDROID", "SDK")
    rows = [(d.serial, d.model, d.android_version, str(d.sdk_version)) for d in devs]

    widths = [
        max(len(h), *(len(r[i]) for r in rows))
        for i, h in enumerate(headers)
    ]

    header_line = "  ".join(h.ljust(w) for h, w in zip(headers, widths))
    click.echo(header_line)
    for row in rows:
        click.echo("  ".join(v.ljust(w) for v, w in zip(row, widths)))


@main.command()
@click.option("--device", "-d", default=None, help="Device serial number.")
@click.option("--clean", is_flag=True, default=False, help="Remove proxy/cert configuration.")
@click.option("--port", "-p", default=8080, type=int, help="Proxy port (default: 8080).")
def setup(device: str | None, clean: bool, port: int) -> None:
    """Configure device for video capture (proxy + cert)."""
    try:
        dev = require_single_device(device)
    except AdbError as e:
        click.echo(str(e), err=True)
        sys.exit(1)

    if clean:
        clear_device_proxy(dev.serial)
        clear_adb_reverse(dev.serial, port)
        remove_device_cert(dev.serial)
        click.echo(f"Device {dev.serial}: proxy, reverse, and cert removed.")
        return

    try:
        cert_path = get_mitmproxy_cert_path()
    except AdbError as e:
        click.echo(str(e), err=True)
        sys.exit(1)

    install_user_cert(dev.serial, cert_path)
    setup_adb_reverse(dev.serial, port)
    set_device_proxy(dev.serial, "127.0.0.1", port)
    click.echo(f"Device {dev.serial} ({dev.model}): proxy configured on port {port}.")
    click.echo(
        "Note: User CA cert pushed to /sdcard/Download/. "
        "Install it manually via Settings > Security > Install certificate. "
        "Apps with cert pinning require pinning to be disabled in QA builds."
    )


@main.command()
@click.option("--device", "-d", default=None, help="Device serial number.")
@click.option("--filter", "-f", "url_filter", default=None, help="URL filter regex pattern.")
@click.option("--port", "-p", default=8080, type=int, help="Proxy port (default: 8080).")
def start(device: str | None, url_filter: str | None, port: int) -> None:
    """Start capturing video streams."""
    try:
        dev = require_single_device(device)
    except AdbError as e:
        click.echo(str(e), err=True)
        sys.exit(1)

    try:
        session = start_session(dev, port=port, url_filter=url_filter)
    except SessionAlreadyRunningError as e:
        click.echo(str(e), err=True)
        sys.exit(1)

    click.echo(f"Recording started: {session.session_id}")
    click.echo(f"  Device: {dev.serial} ({dev.model})")
    click.echo(f"  Port: {port}")
    if url_filter:
        click.echo(f"  Filter: {url_filter}")
    click.echo("Use 'recorder stop' to end the session.")


@main.command()
def stop() -> None:
    """Stop the current capture session."""
    try:
        session = stop_session()
    except NoActiveSessionError as e:
        click.echo(str(e), err=True)
        sys.exit(1)

    # Clear device proxy and adb reverse
    clear_device_proxy(session.device_serial)
    clear_adb_reverse(session.device_serial, session.port)

    # Show summary
    captures = CaptureStore.list_captures(session.capture_dir, session.session_id)
    total_size = sum(c.size for c in captures)
    click.echo(f"Recording stopped: {session.session_id}")
    click.echo(f"  Captures: {len(captures)}")
    click.echo(f"  Total size: {_format_size(total_size)}")


@main.command("list")
@click.option("--session", "-s", default=None, help="Filter by session ID.")
def list_captures(session: str | None) -> None:
    """List captured video files."""
    captures = CaptureStore.list_captures("captures", session)

    if not captures:
        click.echo("No captures found.")
        return

    # Print table
    headers = ("TIMESTAMP", "SIZE", "MIME", "URL")
    rows = [
        (c.timestamp, _format_size(c.size), c.mime_type, c.url)
        for c in captures
    ]

    widths = [
        max(len(h), *(len(r[i]) for r in rows))
        for i, h in enumerate(headers)
    ]
    # Cap URL column width at 60
    widths[3] = min(widths[3], 60)

    header_line = "  ".join(h.ljust(w) for h, w in zip(headers, widths))
    click.echo(header_line)
    for row in rows:
        parts = []
        for i, (v, w) in enumerate(zip(row, widths)):
            if i == 3:  # URL — truncate
                parts.append(v[:w])
            else:
                parts.append(v.ljust(w))
        click.echo("  ".join(parts))

    total_size = sum(c.size for c in captures)
    click.echo(f"\n{len(captures)} capture(s), {_format_size(total_size)} total")


def _format_size(size: int) -> str:
    """Format byte size to human-readable string."""
    if size < 1024:
        return f"{size}B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f}KB"
    if size < 1024 * 1024 * 1024:
        return f"{size / (1024 * 1024):.1f}MB"
    return f"{size / (1024 * 1024 * 1024):.1f}GB"


if __name__ == "__main__":
    main()
