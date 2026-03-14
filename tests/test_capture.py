"""Tests for recorder.capture module."""

from __future__ import annotations

import json
import os
import signal
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from recorder.capture import (
    NoActiveSessionError,
    SessionAlreadyRunningError,
    SessionInfo,
    _is_pid_alive,
    _session_file_path,
    get_active_session,
    start_session,
    stop_session,
)
from recorder.device import AndroidDevice


MOCK_DEVICE = AndroidDevice(
    serial="HA2C7G2F",
    model="TB321FU",
    android_version="16",
    sdk_version=36,
    transport_id="1",
)


def _write_session_file(capture_dir: str, session_info: dict) -> None:
    sf = Path(capture_dir) / ".recorder-session.json"
    sf.parent.mkdir(parents=True, exist_ok=True)
    sf.write_text(json.dumps(session_info))


def _make_session_dict(pid: int = 12345, port: int = 8080) -> dict:
    return {
        "pid": pid,
        "port": port,
        "session_id": "20260313T120000Z_HA2C7G2F",
        "device_serial": "HA2C7G2F",
        "started": "20260313T120000Z",
        "capture_dir": "captures",
        "url_filter": None,
    }


# --- start_session ---

class TestStartSession:
    @patch("recorder.capture.subprocess.Popen")
    def test_spawns_proxy_and_writes_session_file(self, mock_popen: MagicMock, tmp_path: Path) -> None:
        mock_proc = MagicMock()
        mock_proc.pid = 99999
        mock_popen.return_value = mock_proc

        session = start_session(MOCK_DEVICE, port=8080, capture_dir=str(tmp_path))

        assert session.pid == 99999
        assert session.port == 8080
        assert session.device_serial == "HA2C7G2F"
        assert "HA2C7G2F" in session.session_id

        # Session file written
        sf = tmp_path / ".recorder-session.json"
        assert sf.exists()
        data = json.loads(sf.read_text())
        assert data["pid"] == 99999

        # subprocess.Popen called with correct args
        call_args = mock_popen.call_args[0][0]
        assert "-m" in call_args
        assert "recorder.proxy" in call_args
        assert "--port" in call_args
        assert "8080" in call_args

    @patch("recorder.capture.subprocess.Popen")
    def test_includes_url_filter(self, mock_popen: MagicMock, tmp_path: Path) -> None:
        mock_proc = MagicMock()
        mock_proc.pid = 99999
        mock_popen.return_value = mock_proc

        session = start_session(MOCK_DEVICE, url_filter=r"cdn\.example", capture_dir=str(tmp_path))

        assert session.url_filter == r"cdn\.example"
        call_args = mock_popen.call_args[0][0]
        assert "--url-filter" in call_args

    @patch("recorder.capture._is_pid_alive", return_value=True)
    @patch("recorder.capture.subprocess.Popen")
    def test_raises_if_session_already_running(self, mock_popen: MagicMock, mock_alive: MagicMock, tmp_path: Path) -> None:
        _write_session_file(str(tmp_path), _make_session_dict(pid=12345))

        with pytest.raises(SessionAlreadyRunningError) as exc_info:
            start_session(MOCK_DEVICE, capture_dir=str(tmp_path))

        assert "20260313T120000Z_HA2C7G2F" in str(exc_info.value)
        mock_popen.assert_not_called()


# --- stop_session ---

class TestStopSession:
    @patch("recorder.capture._is_pid_alive", return_value=True)
    @patch("recorder.capture.os.kill")
    def test_stops_and_removes_session_file(self, mock_kill: MagicMock, mock_alive: MagicMock, tmp_path: Path) -> None:
        _write_session_file(str(tmp_path), _make_session_dict(pid=12345))

        # Make _is_pid_alive return False after SIGTERM
        mock_alive.side_effect = [True, False]

        session = stop_session(str(tmp_path))

        assert session.pid == 12345
        assert session.session_id == "20260313T120000Z_HA2C7G2F"
        mock_kill.assert_called_with(12345, signal.SIGTERM)

        # Session file removed
        sf = tmp_path / ".recorder-session.json"
        assert not sf.exists()

    def test_raises_if_no_session(self, tmp_path: Path) -> None:
        with pytest.raises(NoActiveSessionError):
            stop_session(str(tmp_path))

    def test_raises_if_corrupt_session_file(self, tmp_path: Path) -> None:
        sf = tmp_path / ".recorder-session.json"
        sf.write_text("not json")
        with pytest.raises(NoActiveSessionError):
            stop_session(str(tmp_path))


# --- get_active_session ---

class TestGetActiveSession:
    @patch("recorder.capture._is_pid_alive", return_value=True)
    def test_returns_session_if_alive(self, mock_alive: MagicMock, tmp_path: Path) -> None:
        _write_session_file(str(tmp_path), _make_session_dict(pid=12345))

        session = get_active_session(str(tmp_path))
        assert session is not None
        assert session.pid == 12345

    @patch("recorder.capture._is_pid_alive", return_value=False)
    def test_returns_none_and_cleans_stale(self, mock_alive: MagicMock, tmp_path: Path) -> None:
        _write_session_file(str(tmp_path), _make_session_dict(pid=12345))

        session = get_active_session(str(tmp_path))
        assert session is None

        # Stale file removed
        sf = tmp_path / ".recorder-session.json"
        assert not sf.exists()

    def test_returns_none_if_no_file(self, tmp_path: Path) -> None:
        session = get_active_session(str(tmp_path))
        assert session is None

    def test_returns_none_and_cleans_corrupt_file(self, tmp_path: Path) -> None:
        sf = tmp_path / ".recorder-session.json"
        sf.write_text("corrupt data")

        session = get_active_session(str(tmp_path))
        assert session is None
        assert not sf.exists()
