# QA Lessons

<!-- Append entries after each pipeline run. Format:
## [Date] — [Task Summary]
- **Action:** What was verified
- **Outcome:** What was found
- **Lesson:** What to check next time
-->

## 2026-03-13 — M1 Foundation verification
- **Action:** Verified all 11 acceptance criteria for CLI skeleton, ADB device detection, cleanup
- **Outcome:** All 31 tests pass, all CLI commands work as specified, old dirs deleted, no new deps
- **Lesson:** Click's CliRunner captures stderr in `result.output` by default (mix_stderr=True), so AC3 stderr check passes in tests but should verify with `mix_stderr=False` if stderr isolation matters in future

## 2026-03-13 — M2+M3+M4 E2E verification
- **Action:** Verified proxy startup/shutdown, device proxy config via ADB, video capture with public test videos, list/stop commands, cleanup
- **Outcome:** All 105 tests pass. E2E test captured 2 MP4 files (4.6MB total) from Google test videos via device proxy. Prime Video launched but no captures (expected: cert pinning + DRM). Device cleanup verified (proxy cleared, port freed, session file removed).
- **Lesson:** Three runtime issues found post-implementation that tests didn't catch: (1) subprocess.Popen without start_new_session causes daemon to die with parent, (2) mitmproxy 12.x DumpMaster needs asyncio.run() wrapper, (3) mitmdump --version doesn't generate certs. Always do a real E2E test with the actual device — unit tests with mocks can't catch API version incompatibilities.
