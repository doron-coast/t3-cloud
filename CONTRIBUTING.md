# Development

Use Linux or macOS with Node 24, Python 3.11 or newer, Git, Chromium and a dedicated Python environment. Install cryptography and Playwright for integration tests. Keep credentials, local configurations, user transcripts, account names and provider logs out of the source tree and issues. Use synthetic repositories. The fixture bundles have placeholder authors.

## Offline regression checks

Run from this directory with the dependencies already installed. No provider login or Cloudflare deployment is required.

```sh
set -e
npm test
for name in guard launch fixture deploy archive workspace coordination install doctor rebind update
do
  python3 "test/$name.py"
done
```

## Stock T3

Install stock T3 Code 0.1.16 on PATH. Chromium should be available as chromium. The tests use temporary profiles, real Git, a loopback relay and simulated vendor CLIs. Keep the test directory off your normal PATH. Run these individually.

```sh
python3 test/ui.py
python3 test/workspace_ui.py
TEST_RESEARCH=1 python3 test/workspace_ui.py
TEST_CODEX=1 python3 test/workspace_ui.py
TEST_WORKFLOW=1 python3 test/workspace_ui.py
TEST_INSTALLED=1 TEST_WORKFLOW=1 python3 test/workspace_ui.py
TEST_INSTALLED=1 TEST_TEAM=1 python3 test/workspace_ui.py
TEST_PENDING=1 python3 test/workspace_ui.py
TEST_QUEUE=1 TEST_PEER_CHECK=1 python3 test/dispatch.py
TEST_QUEUE=1 TEST_PARALLEL=1 TEST_REVIEW=1 python3 test/dispatch.py codex-cloud
python3 test/dispatch.py claude-cloud
TEST_PARALLEL=1 python3 test/dispatch.py codex-cloud
TEST_REVIEW=1 python3 test/dispatch.py claude-cloud
TEST_REVIEW=1 TEST_PARALLEL=1 python3 test/dispatch.py codex-cloud
```

Change the explicit file list in release.py when adding source files. Run `python3 release.py trial.zip` to build a source archive. Inspect the archive before distributing it. The packager excludes arbitrary files by default. It cannot catch secrets edited into included files.

For a live test, use the disposable sample in PROJECTS.md. Live tests consume subscription usage and Cloudflare quotas. Never run them in public CI.

## Project workflow checks

On Linux with the stock T3 and browser prerequisites, run these commands from the package root. They use temporary profiles, fake provider CLIs and a loopback relay.

```bash
TEST_CODEX=1 python3 test/workspace_ui.py
TEST_ADD=1 TEST_PARALLEL=1 TEST_REVIEW=1 python3 test/dispatch.py codex-cloud
TEST_PEER_CHECK=1 python3 test/dispatch.py
python3 test/guard.py
```

The first check requires a real table in the conversation and verifies a research handoff. The second creates a coordinator, delegates in parallel, reviews the combined files and adds another worker after restart and verifies a two-turn exchange. The third runs the standalone peer check with synthetic providers. The guard test feeds conflicting Git proposals through TEAM RECOVER and verifies that each import restores only the selected version.
