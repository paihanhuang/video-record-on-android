"""Capture storage, file naming, metadata sidecars, and listing."""

from __future__ import annotations

import dataclasses
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse


# --- MIME to extension mapping ---

MIME_EXT_MAP: dict[str, str] = {
    "video/mp4": "mp4",
    "video/webm": "webm",
    "video/x-matroska": "mkv",
    "video/mpeg": "mpg",
    "video/quicktime": "mov",
    "video/x-flv": "flv",
    "video/3gpp": "3gp",
    "video/mp2t": "ts",
    "application/dash+xml": "mpd",
    "application/vnd.apple.mpegurl": "m3u8",
    "application/x-mpegurl": "m3u8",
}


# --- Data ---

@dataclasses.dataclass
class CaptureMetadata:
    url: str
    mime_type: str
    size: int
    timestamp: str  # ISO 8601
    filepath: str
    response_headers: dict[str, str]
    device_serial: str | None
    session_id: str


# --- Helpers ---

def _sanitize_url(url: str) -> str:
    """Extract host+path from URL and replace non-filesystem-safe chars with underscore."""
    parsed = urlparse(url)
    raw = parsed.netloc + parsed.path
    # Replace anything that isn't alphanumeric, dot, dash, or underscore
    return re.sub(r"[^a-zA-Z0-9._-]", "_", raw)


def _guess_extension(mime_type: str, url: str) -> str:
    """Determine file extension from MIME type, falling back to URL path extension."""
    # Strip parameters from MIME type (e.g., "video/mp4; codecs=avc1")
    base_mime = mime_type.split(";")[0].strip().lower() if mime_type else ""

    if base_mime in MIME_EXT_MAP:
        return MIME_EXT_MAP[base_mime]

    # Fallback: extract extension from URL path
    parsed = urlparse(url)
    path = parsed.path
    if "." in path:
        ext = path.rsplit(".", 1)[-1].lower()
        # Only use if it looks like a reasonable extension (short, alphanumeric)
        if ext and len(ext) <= 6 and ext.isalnum():
            return ext

    return "bin"


# --- CaptureStore ---

class CaptureStore:
    """Manages saving captured video data and metadata to disk."""

    def __init__(self, base_dir: str, session_id: str, device_serial: str | None = None) -> None:
        self._base = Path(base_dir)
        self._session_dir = self._base / session_id
        self._device_serial = device_serial
        self._session_id = session_id
        self._session_dir.mkdir(parents=True, exist_ok=True)

    def save_capture(
        self,
        url: str,
        content: bytes,
        mime_type: str,
        response_headers: dict[str, str],
    ) -> CaptureMetadata:
        """Save captured content to disk with a JSON metadata sidecar."""
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        ext = _guess_extension(mime_type, url)
        safe_url = _sanitize_url(url)[:80]
        filename = f"{ts}_{safe_url}.{ext}"
        filepath = self._session_dir / filename

        filepath.write_bytes(content)

        meta = CaptureMetadata(
            url=url,
            mime_type=mime_type,
            size=len(content),
            timestamp=ts,
            filepath=str(filepath.relative_to(self._base)),
            response_headers=response_headers,
            device_serial=self._device_serial,
            session_id=self._session_id,
        )

        meta_path = filepath.with_suffix(filepath.suffix + ".json")
        meta_path.write_text(json.dumps(dataclasses.asdict(meta), indent=2))

        return meta

    @staticmethod
    def list_captures(base_dir: str, session_id: str | None = None) -> list[CaptureMetadata]:
        """Read all JSON sidecar files from captures directory.

        If session_id is given, only list captures from that session.
        """
        base = Path(base_dir)
        if not base.exists():
            return []

        if session_id:
            session_dir = base / session_id
            if not session_dir.exists():
                return []
            json_files = sorted(session_dir.glob("*.json"))
        else:
            json_files = sorted(base.rglob("*.json"))

        captures: list[CaptureMetadata] = []
        for jf in json_files:
            # Skip session file
            if jf.name == ".recorder-session.json":
                continue
            try:
                data = json.loads(jf.read_text())
                captures.append(CaptureMetadata(**data))
            except (json.JSONDecodeError, TypeError, KeyError):
                continue

        return captures

    @staticmethod
    def list_sessions(base_dir: str) -> list[dict[str, str | int]]:
        """List session directories with capture counts and total size."""
        base = Path(base_dir)
        if not base.exists():
            return []

        sessions: list[dict[str, str | int]] = []
        for entry in sorted(base.iterdir()):
            if not entry.is_dir():
                continue
            # Count non-JSON, non-hidden files as captures
            capture_files = [
                f for f in entry.iterdir()
                if f.is_file() and not f.name.endswith(".json") and not f.name.startswith(".")
            ]
            total_size = sum(f.stat().st_size for f in capture_files)
            sessions.append({
                "session_id": entry.name,
                "count": len(capture_files),
                "total_size": total_size,
            })

        return sessions
