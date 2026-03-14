# Architect Lessons

<!-- Append entries after each pipeline run. Format:
## [Date] — [Task Summary]
- **Action:** What was designed
- **Outcome:** What happened
- **Lesson:** What to remember next time
-->

## 2026-03-13 — M1 Foundation Design
- **Action:** Designed CLI skeleton (5 subcommands), ADB device module (list/get/require_single_device), exception hierarchy, cleanup of old artifacts
- **Outcome:** Design approved after cross-critique. Engineer/QA caught: need explicit `require_single_device` logic spec, CLI tests with CliRunner, subprocess timeout, parser anchor on header line, graceful getprop failure handling
- **Lesson:** Always spell out selection/resolution logic explicitly (e.g., "if serial provided -> X, if none + 1 device -> Y"). Inferable-from-tests is not sufficient — the design is the source of truth, not the test names. Also specify subprocess timeouts in the design when calling external tools.

## 2026-03-13 — M2+M3+M4 Combined Design (Proxy + Device Config + QA)
- **Action:** Designed mitmproxy-based video stream interception, ADB device proxy configuration (reverse forwarding), session lifecycle management, and capture output organization
- **Outcome:** Design approved after critique. Key corrections from critique: use subprocess.Popen instead of multiprocessing.Process for detached daemon, drop streaming complexity (DASH/HLS segments are small), add CLI tests with CliRunner, specify ADB reverse over IP detection
- **Lesson:** For daemon processes, use subprocess.Popen with start_new_session=True — multiprocessing.Process is wrong for detached processes. ADB reverse forwarding is far simpler than IP detection for USB-connected devices. mitmproxy 12.x requires asyncio.run() wrapper — DumpMaster.run() is async and constructor needs a running event loop.
