"""Only temporary homes and inert executable stubs. No T3 or cloud providers."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]

with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp).resolve()
    profile = home / ".t3-cloud/t3-live-default/userdata"
    profile.mkdir(parents=True)
    settings = profile / "settings.json"
    package = home / "new release"
    package.mkdir()
    for name in ("rebind.py", "claude.mjs", "bridge.mjs"):
        shutil.copyfile(root / name, package / name)
    current = home / "current"
    current.symlink_to(package)
    for exe in ("node", "codex", "claude"):
        path = home / exe
        path.write_text('#!/bin/sh\n: > "$HOME/called"\nexit 1\n')
        path.chmod(0o700)

    def run(*args, ok=True):
        proc = subprocess.run([sys.executable, str(current / "rebind.py"), *args],
                              env=dict(HOME=str(home), PATH=str(home)), cwd=home,
                              text=True, capture_output=True, timeout=10)
        assert (proc.returncode == 0) == ok, (proc.stdout, proc.stderr)
        assert "private preference" not in proc.stdout + proc.stderr
        return proc.stdout

    def config(display, args):
        return dict(driver="acpRegistry", enabled=True, displayName=display,
                    config=dict(source="local", commandPath="/old/node", commandArgs=args))

    providers = {k: dict(driver=k, enabled=False, config={}) for k in ("codex", "claudeAgent")}
    providers["codex-cloud"] = config("Codex Cloud (live)",
                                       ["/old/bridge.mjs", "--codex", "/old/codex"])
    providers["claude-cloud"] = config("Claude Cloud", ["/old/claude.mjs", "/old/claude"])
    initial = dict(providerInstances=providers, preference=["private preference"], workflowsEnabled=True)
    raw = json.dumps(initial).encode()
    run("--apply", ok=False)
    assert not settings.exists()
    for edit in (
        lambda p: p.pop("claude-cloud"),
        lambda p: p["codex"].update(enabled=True),
        lambda p: p["codex-cloud"].update(driver="other"),
        lambda p: p["codex-cloud"]["config"].update(env={}),
        lambda p: p["codex-cloud"]["config"]["commandArgs"].extend(["--env", "extra"]),
        lambda p: p["claude-cloud"]["config"].update(commandArgs=["/other/claude.mjs", "/old/claude"]),
        lambda p: p["claude-cloud"]["config"].update(commandPath="/custom/node"),
    ):
        obj = json.loads(raw)
        edit(obj["providerInstances"])
        original = json.dumps(obj).encode()
        settings.write_bytes(original)
        run("--apply", ok=False)
        assert settings.read_bytes() == original
    settings.unlink()
    target = home / "original"
    target.write_bytes(raw)
    settings.symlink_to(target)
    run("--apply", ok=False)
    assert settings.is_symlink() and target.read_bytes() == raw
    settings.unlink()
    settings.write_bytes(raw)
    moved = home / "settings directory"
    profile.rename(moved)
    profile.symlink_to(moved)
    run("--apply", ok=False)
    profile.unlink()
    moved.rename(profile)
    (package / "bridge.mjs").rename(home / "bridge.mjs")
    (package / "bridge.mjs").symlink_to(home / "bridge.mjs")
    run("--apply", ok=False)
    (package / "bridge.mjs").unlink()
    (home / "bridge.mjs").rename(package / "bridge.mjs")
    assert "Preview only" in run()
    assert settings.read_bytes() == raw and list(profile.iterdir()) == [settings]
    before = settings.stat()
    assert "Updated" in run("--apply")
    assert settings.stat().st_ino != before.st_ino
    for provider in ("codex", "claude"):
        cfg = providers[provider + "-cloud"]["config"]
        cfg["commandPath"] = str(home / "node")
        cfg["commandArgs"][0] = str(current / Path(cfg["commandArgs"][0]).name)
        cfg["commandArgs"][-1] = str(home / provider)
    assert json.loads(settings.read_bytes()) == initial
    assert "Already current" in run("--apply")
    backup, = profile.glob("settings.json.*.bak")
    assert backup.read_bytes() == raw
    assert all(path.stat().st_mode & 0o777 == 0o600 for path in (settings, backup))
    assert not (home / "called").exists()
    print("Rebind preview, atomic update, backup, stable path and refusal tests passed")
