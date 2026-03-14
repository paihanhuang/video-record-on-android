# CLAUDE.md - Project Operating Contract

## Project

**video-record-on-android** — CLI tool that intercepts and extracts raw video streams from apps running on attached Android tablets, for QA validation.

Goals:
1. Capture raw video streams from Android apps without re-encoding or quality loss
2. Automate device proxy setup and certificate management via ADB
3. Simple CLI interface for QA recording workflows
4. Preserve original stream format, codec, and resolution (byte-identical captures)

## Tech Stack

- **Language:** Python 3.12+
- **Package management:** uv
- **CLI Framework:** click
- **Proxy/Interception:** mitmproxy (programmatic API)
- **Android interface:** adb (Android Debug Bridge)
- **Video analysis:** ffmpeg (optional, for post-capture inspection)

## Project Structure

```
video-record-on-android/
├── CLAUDE.md                    # Project context
├── README.md                    # Setup & usage guide
├── pyproject.toml               # Python project config (uv)
├── src/
│   └── recorder/
│       ├── __init__.py
│       ├── cli.py               # Click CLI entry point
│       ├── device.py            # ADB device detection, proxy config, cert install
│       ├── proxy.py             # mitmproxy addon for video stream filtering/saving
│       ├── capture.py           # Recording session lifecycle management
│       └── output.py            # File naming, metadata, organization
└── tests/
    ├── test_device.py
    ├── test_proxy.py
    └── test_capture.py
```

## Milestones

- **M1:** Foundation — project structure, CLI skeleton, ADB device detection/selection **[DONE]**
- **M2:** Proxy engine — mitmproxy video stream interception, MIME filtering, raw stream saving **[DONE]**
- **M3:** Device configuration — automated proxy setup, CA cert install on device via ADB **[DONE]**
- **M4:** QA integration — output management, metadata tagging, session history, error handling **[DONE]**

## Domain Constraints

- Must work without rooting the Android device
- HTTPS interception requires user CA cert install; apps with cert pinning need pinning disabled in QA builds
- Captured video must be byte-identical to the original stream — no transcoding
- Must handle device connect/disconnect gracefully
- CLI must support both interactive and scriptable usage (exit codes, machine-readable output)
- Target device: Lenovo TB321FU, Android 16 (SDK 36), 1600x2560
