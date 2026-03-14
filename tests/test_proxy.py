"""Tests for recorder.proxy module."""

from __future__ import annotations

import hashlib
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from recorder.output import CaptureStore
from recorder.proxy import (
    BINARY_VIDEO_EXTENSIONS,
    MANIFEST_MIME_TYPES,
    VIDEO_MIME_TYPES,
    VideoInterceptAddon,
)


def _make_flow(
    url: str = "https://example.com/video.mp4",
    content_type: str = "video/mp4",
    content: bytes = b"\x00\x01\x02",
) -> SimpleNamespace:
    """Create a mock HTTPFlow-like object for testing."""
    flow = SimpleNamespace()
    flow.request = SimpleNamespace()
    flow.request.pretty_url = url
    flow.response = SimpleNamespace()
    flow.response.headers = {"content-type": content_type}
    flow.response.content = content
    return flow


# --- _should_capture ---

class TestShouldCapture:
    def _make_addon(self, url_filter: str | None = None) -> VideoInterceptAddon:
        store = MagicMock(spec=CaptureStore)
        return VideoInterceptAddon(store, url_filter)

    def test_accepts_video_mp4(self) -> None:
        addon = self._make_addon()
        flow = _make_flow(content_type="video/mp4")
        assert addon._should_capture(flow) is True

    def test_accepts_video_webm(self) -> None:
        addon = self._make_addon()
        flow = _make_flow(content_type="video/webm")
        assert addon._should_capture(flow) is True

    def test_accepts_video_quicktime(self) -> None:
        addon = self._make_addon()
        flow = _make_flow(content_type="video/quicktime")
        assert addon._should_capture(flow) is True

    def test_accepts_dash_manifest(self) -> None:
        addon = self._make_addon()
        flow = _make_flow(content_type="application/dash+xml")
        assert addon._should_capture(flow) is True

    def test_accepts_hls_manifest(self) -> None:
        addon = self._make_addon()
        flow = _make_flow(content_type="application/vnd.apple.mpegurl")
        assert addon._should_capture(flow) is True

    def test_accepts_x_mpegurl(self) -> None:
        addon = self._make_addon()
        flow = _make_flow(content_type="application/x-mpegurl")
        assert addon._should_capture(flow) is True

    def test_rejects_text_html(self) -> None:
        addon = self._make_addon()
        flow = _make_flow(content_type="text/html")
        assert addon._should_capture(flow) is False

    def test_rejects_image_png(self) -> None:
        addon = self._make_addon()
        flow = _make_flow(content_type="image/png")
        assert addon._should_capture(flow) is False

    def test_rejects_application_json(self) -> None:
        addon = self._make_addon()
        flow = _make_flow(content_type="application/json")
        assert addon._should_capture(flow) is False

    def test_mime_with_params(self) -> None:
        addon = self._make_addon()
        flow = _make_flow(content_type="video/mp4; codecs=avc1.640028")
        assert addon._should_capture(flow) is True

    def test_octet_stream_with_video_extension(self) -> None:
        addon = self._make_addon()
        flow = _make_flow(
            url="https://cdn.example.com/segment.m4s",
            content_type="application/octet-stream",
        )
        assert addon._should_capture(flow) is True

    def test_octet_stream_with_non_video_extension(self) -> None:
        addon = self._make_addon()
        flow = _make_flow(
            url="https://cdn.example.com/data.zip",
            content_type="application/octet-stream",
        )
        assert addon._should_capture(flow) is False

    def test_no_response(self) -> None:
        addon = self._make_addon()
        flow = SimpleNamespace()
        flow.request = SimpleNamespace()
        flow.request.pretty_url = "https://example.com/video.mp4"
        flow.response = None
        assert addon._should_capture(flow) is False

    def test_url_filter_matches(self) -> None:
        addon = self._make_addon(url_filter=r"cdn\.example\.com")
        flow = _make_flow(url="https://cdn.example.com/video.mp4")
        assert addon._should_capture(flow) is True

    def test_url_filter_no_match(self) -> None:
        addon = self._make_addon(url_filter=r"cdn\.example\.com")
        flow = _make_flow(url="https://other.com/video.mp4")
        assert addon._should_capture(flow) is False

    def test_url_filter_regex_pattern(self) -> None:
        addon = self._make_addon(url_filter=r"/api/v\d+/stream")
        flow = _make_flow(url="https://example.com/api/v2/stream/segment.mp4")
        assert addon._should_capture(flow) is True


# --- response hook ---

class TestResponseHook:
    def test_calls_save_capture(self) -> None:
        store = MagicMock(spec=CaptureStore)
        addon = VideoInterceptAddon(store)
        content = b"\x00\x01\x02\x03"
        flow = _make_flow(
            url="https://cdn.example.com/video.mp4",
            content_type="video/mp4",
            content=content,
        )

        addon.response(flow)

        store.save_capture.assert_called_once_with(
            url="https://cdn.example.com/video.mp4",
            content=content,
            mime_type="video/mp4",
            response_headers={"content-type": "video/mp4"},
        )

    def test_skips_non_video(self) -> None:
        store = MagicMock(spec=CaptureStore)
        addon = VideoInterceptAddon(store)
        flow = _make_flow(content_type="text/html")

        addon.response(flow)

        store.save_capture.assert_not_called()

    def test_byte_identical_capture(self, tmp_path: object) -> None:
        """Verify the addon passes content through without modification."""
        store = MagicMock(spec=CaptureStore)
        addon = VideoInterceptAddon(store)
        original = b"\xff\xfe\xfd\xfc" * 1000
        original_hash = hashlib.sha256(original).hexdigest()
        flow = _make_flow(content=original)

        addon.response(flow)

        call_args = store.save_capture.call_args
        passed_content = call_args.kwargs["content"]
        assert hashlib.sha256(passed_content).hexdigest() == original_hash

    def test_skips_empty_content(self) -> None:
        store = MagicMock(spec=CaptureStore)
        addon = VideoInterceptAddon(store)
        flow = _make_flow(content_type="video/mp4")
        flow.response.content = None

        addon.response(flow)

        store.save_capture.assert_not_called()
