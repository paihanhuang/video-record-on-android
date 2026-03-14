# End-to-End Test Report

**Date:** 2026-03-13
**Device:** Lenovo TB321FU (HA2C7G2F), Android 16, SDK 36
**Host:** Linux 6.17.0-1012-oem, Python 3.12.3

## Test Results

### Unit Tests
- **105/105 tests pass** (0.26s)
- test_capture.py: 10 tests (session lifecycle)
- test_cli.py: 16 tests (all CLI commands)
- test_device.py: 34 tests (ADB detection, proxy config, cert management)
- test_output.py: 21 tests (file naming, metadata, listing)
- test_proxy.py: 20 tests (MIME filtering, URL filter, byte-identical capture)

### CLI Commands Verified
```
$ uv run recorder devices
SERIAL    MODEL    ANDROID  SDK
HA2C7G2F  TB321FU  16       36

$ uv run recorder setup
Device HA2C7G2F (TB321FU): proxy configured on port 8080.

$ uv run recorder start
Recording started: 20260314T000218Z_HA2C7G2F
  Device: HA2C7G2F (TB321FU)
  Port: 8080

$ uv run recorder list
TIMESTAMP         SIZE   MIME       URL
20260314T000311Z  2.4MB  video/mp4  http://commondatastorage.googleapis.com/...ForBiggerBlazes.mp4
20260314T000326Z  2.2MB  video/mp4  http://commondatastorage.googleapis.com/...ForBiggerEscapes.mp4

2 capture(s), 4.6MB total

$ uv run recorder stop
Recording stopped: 20260314T000218Z_HA2C7G2F
  Captures: 2
  Total size: 4.6MB
```

### Capture Verification
- **File 1:** ForBiggerBlazes.mp4 (2,498,125 bytes)
  - MIME: video/mp4
  - SHA-256: `57985f49ebfe4e44292117b325f6504bf089c1cdcde8653548736b11b2a27f3a`
  - Format: ISO Media, MP4 v2 [ISO 14496-14]
  - Metadata sidecar: Full response headers, URL, timestamp, device serial

- **File 2:** ForBiggerEscapes.mp4 (2,299,653 bytes)
  - MIME: video/mp4
  - Format: ISO Media, MP4 v2

### Device Configuration Verified
- ADB reverse port forwarding: `adb reverse tcp:8080 tcp:8080` (working)
- Global HTTP proxy: `settings put global http_proxy 127.0.0.1:8080` (working)
- CA cert pushed to `/sdcard/Download/mitmproxy-ca-cert.cer`
- Proxy connectivity from device: HTTP 200 via `curl -x 127.0.0.1:8080`

### Cleanup Verified
- `recorder stop` terminates proxy process (port freed)
- Device proxy cleared (`settings get global http_proxy` returns `null`)
- Session file removed

### Prime Video Test
- App launched: `com.amazon.avod.thirdpartyclient`
- Result: No video streams captured (expected)
- Reason: Amazon Prime Video uses HTTPS with certificate pinning and DRM (Widevine)
- HTTP-served test videos captured successfully, proving the proxy pipeline works end-to-end

### Known Limitations
- HTTPS apps with cert pinning: require disabling pinning in QA/debug builds
- DRM-encrypted streams: cannot be captured by network proxy
- User-installed CA certs not trusted by default on Android 7+ for app traffic
