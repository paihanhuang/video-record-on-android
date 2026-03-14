"""Tests for recorder.output module."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from recorder.output import (
    CaptureMetadata,
    CaptureStore,
    _guess_extension,
    _sanitize_url,
)


# --- _sanitize_url ---

class TestSanitizeUrl:
    def test_simple_url(self) -> None:
        result = _sanitize_url("https://example.com/video.mp4")
        assert result == "example.com_video.mp4"

    def test_url_with_query_params(self) -> None:
        result = _sanitize_url("https://cdn.example.com/path/to/video.mp4?token=abc&ts=123")
        assert result == "cdn.example.com_path_to_video.mp4"

    def test_url_with_special_chars(self) -> None:
        result = _sanitize_url("https://example.com/path/with spaces/file.mp4")
        assert "spaces" in result
        # No slashes, question marks, or spaces
        assert "/" not in result
        assert "?" not in result
        assert " " not in result

    def test_long_url(self) -> None:
        result = _sanitize_url("https://example.com/" + "a" * 200 + ".mp4")
        # _sanitize_url itself doesn't truncate; truncation happens in CaptureStore
        assert len(result) > 80

    def test_preserves_dots_dashes_underscores(self) -> None:
        result = _sanitize_url("https://cdn-1.example.com/v2/file_name.mp4")
        assert "cdn-1.example.com" in result
        assert "file_name.mp4" in result


# --- _guess_extension ---

class TestGuessExtension:
    def test_video_mp4(self) -> None:
        assert _guess_extension("video/mp4", "https://example.com/v") == "mp4"

    def test_video_webm(self) -> None:
        assert _guess_extension("video/webm", "https://example.com/v") == "webm"

    def test_dash_xml(self) -> None:
        assert _guess_extension("application/dash+xml", "https://example.com/m") == "mpd"

    def test_hls_manifest(self) -> None:
        assert _guess_extension("application/vnd.apple.mpegurl", "https://x.com/m") == "m3u8"

    def test_mime_with_params(self) -> None:
        assert _guess_extension("video/mp4; codecs=avc1", "https://x.com/v") == "mp4"

    def test_fallback_to_url_extension(self) -> None:
        assert _guess_extension("application/octet-stream", "https://x.com/file.mkv") == "mkv"

    def test_fallback_to_bin(self) -> None:
        assert _guess_extension("application/octet-stream", "https://x.com/stream") == "bin"

    def test_empty_mime(self) -> None:
        assert _guess_extension("", "https://x.com/file.mp4") == "mp4"

    def test_unknown_mime_url_ext(self) -> None:
        assert _guess_extension("application/x-unknown", "https://x.com/file.ts") == "ts"


# --- CaptureStore ---

class TestCaptureStore:
    def test_save_capture_writes_file_and_sidecar(self, tmp_path: Path) -> None:
        store = CaptureStore(str(tmp_path), "session1", "SERIAL1")
        content = b"\x00\x01\x02\x03" * 100

        meta = store.save_capture(
            url="https://example.com/video.mp4",
            content=content,
            mime_type="video/mp4",
            response_headers={"content-type": "video/mp4", "content-length": "400"},
        )

        assert meta.size == 400
        assert meta.mime_type == "video/mp4"
        assert meta.url == "https://example.com/video.mp4"
        assert meta.session_id == "session1"
        assert meta.device_serial == "SERIAL1"

        # File exists
        session_dir = tmp_path / "session1"
        video_files = [f for f in session_dir.iterdir() if f.suffix == ".mp4"]
        assert len(video_files) == 1
        assert video_files[0].read_bytes() == content

        # Sidecar exists
        sidecar = video_files[0].with_suffix(".mp4.json")
        assert sidecar.exists()
        sidecar_data = json.loads(sidecar.read_text())
        assert sidecar_data["url"] == "https://example.com/video.mp4"
        assert sidecar_data["size"] == 400

    def test_save_capture_byte_identical(self, tmp_path: Path) -> None:
        """Verify captured content is byte-identical to original."""
        import hashlib

        store = CaptureStore(str(tmp_path), "session1")
        original = b"This is the exact original content \xff\xfe\xfd"
        original_hash = hashlib.sha256(original).hexdigest()

        meta = store.save_capture(
            url="https://cdn.example.com/stream.webm",
            content=original,
            mime_type="video/webm",
            response_headers={},
        )

        session_dir = tmp_path / "session1"
        saved_files = [f for f in session_dir.iterdir() if f.suffix == ".webm"]
        saved_hash = hashlib.sha256(saved_files[0].read_bytes()).hexdigest()
        assert saved_hash == original_hash

    def test_filename_format(self, tmp_path: Path) -> None:
        store = CaptureStore(str(tmp_path), "session1")
        meta = store.save_capture(
            url="https://example.com/video.mp4",
            content=b"\x00",
            mime_type="video/mp4",
            response_headers={},
        )

        session_dir = tmp_path / "session1"
        video_files = [f for f in session_dir.iterdir() if f.suffix == ".mp4"]
        name = video_files[0].name
        # Format: {timestamp}_{sanitized_url}.{ext}
        # Timestamp is 16 chars like 20260313T120000Z
        parts = name.split("_", 1)
        assert len(parts[0]) == 16  # YYYYMMDDTHHMMSSz
        assert name.endswith(".mp4")

    def test_sanitized_url_truncated_to_80(self, tmp_path: Path) -> None:
        store = CaptureStore(str(tmp_path), "session1")
        long_url = "https://example.com/" + "a" * 200 + ".mp4"
        meta = store.save_capture(
            url=long_url,
            content=b"\x00",
            mime_type="video/mp4",
            response_headers={},
        )

        session_dir = tmp_path / "session1"
        video_files = [f for f in session_dir.iterdir() if f.suffix == ".mp4"]
        name = video_files[0].name
        # Remove timestamp prefix (16 chars + underscore) and extension
        url_part = name[17:].rsplit(".", 1)[0]
        assert len(url_part) <= 80


class TestListCaptures:
    def test_list_captures_reads_sidecars(self, tmp_path: Path) -> None:
        store = CaptureStore(str(tmp_path), "session1", "SERIAL1")
        store.save_capture("https://a.com/1.mp4", b"\x00", "video/mp4", {})
        store.save_capture("https://a.com/2.webm", b"\x01\x02", "video/webm", {})

        captures = CaptureStore.list_captures(str(tmp_path), "session1")
        assert len(captures) == 2
        urls = {c.url for c in captures}
        assert "https://a.com/1.mp4" in urls
        assert "https://a.com/2.webm" in urls

    def test_list_captures_empty_dir(self, tmp_path: Path) -> None:
        captures = CaptureStore.list_captures(str(tmp_path), "nonexistent")
        assert captures == []

    def test_list_captures_nonexistent_base(self) -> None:
        captures = CaptureStore.list_captures("/nonexistent/path")
        assert captures == []

    def test_list_captures_all_sessions(self, tmp_path: Path) -> None:
        store1 = CaptureStore(str(tmp_path), "session1")
        store1.save_capture("https://a.com/1.mp4", b"\x00", "video/mp4", {})
        store2 = CaptureStore(str(tmp_path), "session2")
        store2.save_capture("https://a.com/2.mp4", b"\x01", "video/mp4", {})

        captures = CaptureStore.list_captures(str(tmp_path))
        assert len(captures) == 2


class TestListSessions:
    def test_list_sessions(self, tmp_path: Path) -> None:
        store1 = CaptureStore(str(tmp_path), "session1")
        store1.save_capture("https://a.com/1.mp4", b"\x00" * 100, "video/mp4", {})
        store1.save_capture("https://a.com/2.mp4", b"\x01" * 200, "video/mp4", {})

        sessions = CaptureStore.list_sessions(str(tmp_path))
        assert len(sessions) == 1
        assert sessions[0]["session_id"] == "session1"
        assert sessions[0]["count"] == 2
        assert sessions[0]["total_size"] == 300

    def test_list_sessions_empty(self, tmp_path: Path) -> None:
        sessions = CaptureStore.list_sessions(str(tmp_path))
        assert sessions == []

    def test_list_sessions_nonexistent(self) -> None:
        sessions = CaptureStore.list_sessions("/nonexistent/path")
        assert sessions == []
