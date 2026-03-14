"""Recording session lifecycle management."""

from __future__ import annotations

import dataclasses
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from recorder.device import AndroidDevice

SESSION_FILE = ".recorder-session.json"


# --- Exceptions ---

class RecorderError(Exception):
    """Base exception for recorder errors."""


class SessionAlreadyRunningError(RecorderError):
    """Raised when attempting to start a session while one is already active."""

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id

    def __str__(self) -> str:
        return f"Session already running: {self.session_id}. Use 'recorder stop' first."


class NoActiveSessionError(RecorderError):
    """Raised when attempting to stop but no session is active."""

    def __str__(self) -> str:
        return "No active recording session."


# --- Data ---

@dataclasses.dataclass
class SessionInfo:
    pid: int
    port: int
    session_id: str
    device_serial: str
    started: str
    capture_dir: str
    url_filter: str | None


# --- Internal ---

def _session_file_path(capture_dir: str) -> Path:
    return Path(capture_dir) / SESSION_FILE


def _is_pid_alive(pid: int) -> bool:
    """Check if a process with the given PID is still running."""
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError):
        return False


# --- Public API ---

def get_active_session(capture_dir: str = "captures") -> SessionInfo | None:
    """Read session file and verify the process is still alive.

    Returns None if no session file or if the PID is dead (stale session).
    Removes stale session files automatically.
    """
    sf = _session_file_path(capture_dir)
    if not sf.exists():
        return None

    try:
        data = json.loads(sf.read_text())
        session = SessionInfo(**data)
    except (json.JSONDecodeError, TypeError, KeyError):
        sf.unlink(missing_ok=True)
        return None

    if not _is_pid_alive(session.pid):
        # Stale session — process died
        sf.unlink(missing_ok=True)
        return None

    return session


def start_session(
    device: AndroidDevice,
    port: int = 8080,
    url_filter: str | None = None,
    capture_dir: str = "captures",
) -> SessionInfo:
    """Start a new recording session by spawning the proxy subprocess.

    Raises SessionAlreadyRunningError if a session is already active.
    """
    existing = get_active_session(capture_dir)
    if existing is not None:
        raise SessionAlreadyRunningError(existing.session_id)

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    session_id = f"{ts}_{device.serial}"

    cmd = [
        sys.executable, "-m", "recorder.proxy",
        "--port", str(port),
        "--capture-dir", capture_dir,
        "--session-id", session_id,
    ]
    if url_filter:
        cmd.extend(["--url-filter", url_filter])
    if device.serial:
        cmd.extend(["--device-serial", device.serial])

    proc = subprocess.Popen(
        cmd,
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    session = SessionInfo(
        pid=proc.pid,
        port=port,
        session_id=session_id,
        device_serial=device.serial,
        started=ts,
        capture_dir=capture_dir,
        url_filter=url_filter,
    )

    # Write session file
    sf = _session_file_path(capture_dir)
    sf.parent.mkdir(parents=True, exist_ok=True)
    sf.write_text(json.dumps(dataclasses.asdict(session), indent=2))

    return session


def stop_session(capture_dir: str = "captures") -> SessionInfo:
    """Stop the active recording session.

    Sends SIGTERM, waits up to 5 seconds, then SIGKILL if needed.
    Removes the session file.

    Raises NoActiveSessionError if no session is active.
    """
    sf = _session_file_path(capture_dir)
    if not sf.exists():
        raise NoActiveSessionError()

    try:
        data = json.loads(sf.read_text())
        session = SessionInfo(**data)
    except (json.JSONDecodeError, TypeError, KeyError):
        sf.unlink(missing_ok=True)
        raise NoActiveSessionError()

    # Terminate the process
    if _is_pid_alive(session.pid):
        try:
            os.kill(session.pid, signal.SIGTERM)
        except OSError:
            pass

        # Wait up to 5 seconds for graceful shutdown
        for _ in range(50):
            if not _is_pid_alive(session.pid):
                break
            time.sleep(0.1)
        else:
            # Force kill
            try:
                os.kill(session.pid, signal.SIGKILL)
            except OSError:
                pass

    # Remove session file
    sf.unlink(missing_ok=True)

    return session
