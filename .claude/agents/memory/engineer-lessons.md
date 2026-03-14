# Engineer Lessons

<!-- Append entries after each pipeline run. Format:
## [Date] — [Task Summary]
- **Action:** What was implemented
- **Outcome:** What happened
- **Lesson:** What to remember next time
-->

## 2026-03-13 — M1 Foundation: CLI skeleton + ADB device detection
- **Action:** Created device.py (ADB detection, parsing, exceptions), expanded cli.py (5 subcommands), wrote 31 tests (test_device.py + test_cli.py), cleaned up old dirs
- **Outcome:** All 31 tests pass. One fix needed: `_get_device_props` initially caught only `AdbError` but should catch `Exception` broadly since it must never crash `list_devices`
- **Lesson:** When a function is designed to be resilient (return defaults on failure), use broad `except Exception` not a specific exception class — the caller may fail in unexpected ways (e.g., connection errors, parse errors)

## 2026-03-13 — M2+M3+M4 Combined: Proxy engine, device config, QA integration
- **Action:** Created proxy.py (VideoInterceptAddon + subprocess entry point), output.py (CaptureStore + file naming + metadata sidecars), capture.py (session lifecycle with subprocess.Popen), extended device.py (proxy/cert/reverse management), rewired cli.py with all 5 commands fully implemented. Created test_proxy.py, test_output.py, test_capture.py, extended test_device.py and test_cli.py. 105 tests total.
- **Outcome:** All 105 tests pass on first run. Clean implementation matching approved design exactly.
- **Lesson:** Using SimpleNamespace as mock HTTPFlow objects works well for testing mitmproxy addons without importing mitmproxy test fixtures. Also, separating the proxy subprocess entry point (`if __name__ == "__main__"`) from the addon class makes the addon independently testable with mock flow objects. Post-implementation fixes needed: (1) subprocess.Popen needs `start_new_session=True` + `stdout/stderr=DEVNULL` for daemon processes that outlive the CLI, (2) mitmproxy 12.x DumpMaster.run() is async — must wrap in `asyncio.run()`, (3) cert generation via `CertStore.from_store()` API instead of shelling out to mitmdump.
