# video-record-on-android

CLI tool for intercepting and extracting raw video streams from apps running on attached Android tablets. Built for QA validation workflows.

## How It Works

1. Starts an HTTPS-capable MITM proxy on the Linux host
2. Configures the Android device to route traffic through the proxy (via ADB)
3. Monitors traffic for video content (by MIME type, URL pattern, or file extension)
4. Saves intercepted video streams to local files — byte-identical to the original

```
┌──────────────┐     request      ┌──────────────┐     request      ┌─────────────┐
│  Android App │ ───────────────> │  Linux Proxy  │ ───────────────> │  Video CDN  │
│  (tablet)    │ <─────────────── │  (mitmproxy)  │ <─────────────── │  (origin)   │
└──────────────┘     response     └──────┬───────┘     response     └─────────────┘
                                         │
                                         │ save raw stream
                                         ▼
                                  ┌──────────────┐
                                  │  Local Files  │
                                  │  (captures/)  │
                                  └──────────────┘
```

## Prerequisites

- Linux host (tested on Ubuntu 24.04+)
- Python 3.12+
- [uv](https://docs.astral.sh/uv/) package manager
- Android device connected via USB with ADB debugging enabled

### System Dependencies

```bash
sudo apt install android-tools-adb
# Optional: for post-capture video inspection
sudo apt install ffmpeg
```

## Installation

```bash
git clone <repo-url>
cd video-record-on-android
uv sync
```

## Device Setup

One-time setup per Android device:

```bash
# List connected devices
uv run recorder devices

# Install proxy CA certificate and configure proxy
uv run recorder setup --device <DEVICE_ID>
```

## Usage

```bash
# Start capturing — intercepts video streams from the device
uv run recorder start [--device <ID>] [--filter "*.mp4"]

# Stop capturing
uv run recorder stop

# List captured recordings
uv run recorder list
```

## Limitations

- **HTTPS + cert pinning:** Apps with certificate pinning will reject the proxy CA. Disable pinning in QA/debug builds, or use Frida (requires root).
- **DRM content:** DRM-encrypted streams cannot be decrypted by the proxy.
- **Local playback:** Videos played from local device storage don't traverse the network — only network-delivered streams are captured.
- **Android CA trust:** User-installed CAs are not trusted by default on Android 7+. The `setup` command handles installation, but some apps may still reject them depending on their `networkSecurityConfig`.

## Development

```bash
uv sync --dev
uv run pytest tests/ -v
```
