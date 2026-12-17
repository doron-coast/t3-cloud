"""Offline doctor checks. Fake all executables and isolate the profile."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="private-marker-") as tmp:
    home = Path(tmp)
    current = home / "current"
    current.symlink_to(root, target_is_directory=True)
    directory = home / ".t3-cloud"
    settings = directory / "t3-live-default/userdata/settings.json"

    def tool(name, script):
        cmd = home / name
        cmd.write_text("#!/bin/sh\n" + script + "\n")
        cmd.chmod(0o700)

    def node(version):
        tool("node", "echo '" + json.dumps([version, str(home / "node")]) + "'")

    def run(code):
        before = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
        res = subprocess.run([sys.executable, current / "doctor.py"], cwd=home,
                             env={"HOME": tmp, "PATH": tmp}, capture_output=True, text=True)
        assert res.returncode == code and not res.stderr, res.stdout
        assert "private-marker" not in res.stdout and str(root) not in res.stdout
        assert before == {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
        return res.stdout

    assert "FAIL" in run(1)
    for cli in ("git", "npx", "claude", "codex"):
        tool(cli, 'touch_marker="$HOME/called"; echo invoked > "$touch_marker"')
    node("22.12.0")
    assert "FAIL  Node" in run(1)
    node("22.13.0")
    assert "npx fallback" in run(0)
    assert not directory.exists()
    tool("t3", 'echo invoked > "$HOME/called"')
    settings.parent.mkdir(parents=True)
    settings.write_text("private-marker")
    assert "invalid settings" in run(1)
    providers = {"codex": {"enabled": False}, "claudeAgent": {"enabled": False}}
    for cli, args in (("claude", [str(current / "claude.mjs")]),
                      ("codex", [str(current / "bridge.mjs"), "--codex"])):
        providers[cli + "-cloud"] = dict(enabled=True, driver="acpRegistry",
            config=dict(source="local", commandPath=str(home / "node"),
                        commandArgs=[*args, str(home / cli)]))
    profile = dict(providerInstances=providers)
    settings.write_text(json.dumps(profile))
    assert "Enable Workflows" in run(0)
    (directory / "relay.json").write_text("private-marker")
    profile["workflowsEnabled"] = True
    settings.write_text(json.dumps(profile))
    assert "Relay record present" in run(0)
    for cli, key in (("claude", "commandArgs"), ("codex", "commandPath")):
        cfg = providers[cli + "-cloud"]["config"]
        original = cfg[key]
        cfg[key] = "private-marker"
        settings.write_text(json.dumps(profile))
        assert "t3-cloud rebind" in run(1)
        cfg[key] = original
print("Offline diagnostics, profile mismatches, redaction and read-only checks passed")
