"""mitmproxy addon for video stream interception and proxy runner entry point.

Run as subprocess: python -m recorder.proxy --port PORT --capture-dir DIR --session-id ID
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from urllib.parse import urlparse

from mitmproxy import http

from recorder.output import CaptureStore

VIDEO_MIME_TYPES: set[str] = {
    "video/mp4",
    "video/webm",
    "video/x-matroska",
    "video/mpeg",
    "video/quicktime",
    "video/x-flv",
    "video/3gpp",
    "video/mp2t",
}

MANIFEST_MIME_TYPES: set[str] = {
    "application/dash+xml",
    "application/vnd.apple.mpegurl",
    "application/x-mpegurl",
}

BINARY_VIDEO_EXTENSIONS: set[str] = {
    ".mp4", ".webm", ".mkv", ".ts", ".m4s", ".m4v", ".mpd", ".m3u8",
}


class VideoInterceptAddon:
    """mitmproxy addon that captures video stream responses."""

    def __init__(self, capture_store: CaptureStore, url_filter: str | None = None) -> None:
        self._store = capture_store
        self._url_pattern = re.compile(url_filter) if url_filter else None

    def _should_capture(self, flow: http.HTTPFlow) -> bool:
        """Determine whether this flow's response contains video content."""
        if not flow.response:
            return False

        # If URL filter is set, check URL matches regex first
        url = flow.request.pretty_url
        if self._url_pattern and not self._url_pattern.search(url):
            return False

        content_type = flow.response.headers.get("content-type", "")
        base_mime = content_type.split(";")[0].strip().lower()

        # Check against known video and manifest MIME types
        if base_mime in VIDEO_MIME_TYPES or base_mime in MANIFEST_MIME_TYPES:
            return True

        # For application/octet-stream, check URL path extension
        if base_mime == "application/octet-stream":
            parsed = urlparse(url)
            suffix = PurePosixPath(parsed.path).suffix.lower()
            if suffix in BINARY_VIDEO_EXTENSIONS:
                return True

        return False

    def response(self, flow: http.HTTPFlow) -> None:
        """mitmproxy hook: called when a response is received."""
        if flow.response and flow.response.content and self._should_capture(flow):
            self._store.save_capture(
                url=flow.request.pretty_url,
                content=flow.response.content,
                mime_type=flow.response.headers.get("content-type", ""),
                response_headers=dict(flow.response.headers),
            )


def run_proxy(
    port: int,
    capture_dir: str,
    session_id: str,
    url_filter: str | None = None,
    device_serial: str | None = None,
) -> None:
    """Entry point for proxy subprocess. Blocks until shutdown."""
    import asyncio
    import signal

    from mitmproxy.options import Options
    from mitmproxy.tools.dump import DumpMaster

    async def _run() -> None:
        store = CaptureStore(capture_dir, session_id, device_serial)
        addon = VideoInterceptAddon(store, url_filter)

        opts = Options(listen_port=port)
        master = DumpMaster(opts, with_termlog=False, with_dumper=False)
        master.addons.add(addon)

        signal.signal(signal.SIGTERM, lambda s, f: master.should_exit.set())

        await master.run()

    asyncio.run(_run())


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Video capture proxy")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--capture-dir", required=True)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--url-filter", default=None)
    parser.add_argument("--device-serial", default=None)
    args = parser.parse_args()

    run_proxy(
        port=args.port,
        capture_dir=args.capture_dir,
        session_id=args.session_id,
        url_filter=args.url_filter,
        device_serial=args.device_serial,
    )
