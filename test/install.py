"""Exercise a source install and a simulated update entirely in a disposable HOME."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

source = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="cloud install ") as directory:
    home = Path(directory)
    cmd = home / ".local/bin/t3-cloud"
    env = dict(HOME=directory, PATH=str(cmd.parent) + ":" + os.environ["PATH"],
               T3_EXISTING_ONLY="1", T3CODE_NO_BROWSER="1")

    def run(*args, ok=True, text=""):
        result = subprocess.run(args, cwd=home, env=env, text=True, input=text,
                                capture_output=True, timeout=30)
        assert (result.returncode == 0) == ok, (args, result.stdout, result.stderr)
        return result.stdout + result.stderr

    archive = home / "release.zip"
    run(sys.executable, source / "release.py", archive)
    with zipfile.ZipFile(archive) as z:
        z.extractall(home / "Downloads")
    app = home / "Downloads/t3-cloud"
    (app / "private.txt").write_text("excluded")
    installer = app / "install.py"
    cmd.parent.mkdir(parents=True)
    cmd.write_text("existing")
    assert "will not be replaced" in run(sys.executable, installer, ok=False)
    assert cmd.read_text() == "existing"
    cmd.unlink()
    run(sys.executable, installer)
    current = home / ".local/share/t3-cloud/current"
    first = current.resolve()
    assert not (current / "private.txt").exists()
    assert "doctor" in run("t3-cloud", "--help")
    assert not (home / ".t3-cloud").exists()
    assert "No previous" in run(cmd, "rollback", ok=False)
    for name in ("codex", "claude", "t3"):
        stub = cmd.parent / name
        stub.write_text('#!/bin/sh\ncase "$1" in\nexec) echo "--cloud --json";;\nworkflow) echo "$7";;\nproject) echo "$3" >> "$HOME/added";;\n*) exit 2;;\nesac\n')
        stub.chmod(0o700)
    run(cmd, "doctor")
    assert not (home / ".t3-cloud").exists()
    assert "No relay" in run(cmd, "start", ok=False)
    assert "No relay" in run(sys.executable, installer, "--start", ok=False)
    assert "No deployment" in run(cmd, "relay", "check", ok=False)
    assert not (home / ".t3-cloud/relay.json").exists()
    assert "Configure the relay" in run(cmd, "desktop", "install", ok=False)
    relay = home / ".t3-cloud/relay.json"
    relay.parent.mkdir(exist_ok=True)
    relay.write_text("{}")
    settings = home / ".t3/userdata/settings.json"
    settings.parent.mkdir(parents=True)
    existing = {"providerInstances": {"local": {"enabled": True}}, "workflowsEnabled": False}
    settings.write_text(json.dumps(existing))
    runtime = settings.parent / "server-runtime.json"
    runtime.touch()
    assert "Quit T3" in run(cmd, "desktop", "install", ok=False)
    runtime.unlink()
    for _ in range(2):
        run(cmd, "desktop", "install")
        config = json.loads(settings.read_text())
        assert set(config["providerInstances"]) == {"local", "claude-cloud", "codex-cloud"}
        assert config["workflowsEnabled"]
    assert len(list((home / ".t3").glob("settings-before-cloud-*"))) == 1
    workflow = home / ".t3/workflows/cloud-routing.mjs"
    original = workflow.read_text()
    workflow.write_text("custom")
    assert "Review changed" in run(cmd, "desktop", "remove", ok=False)
    workflow.write_text(original)
    config["theme"] = "dark"
    settings.write_text(json.dumps(config))
    run(cmd, "desktop", "remove")
    assert json.loads(settings.read_text()) == dict(existing, theme="dark")
    assert not workflow.exists()
    settings.write_text(json.dumps(config))
    assert "conflict" in run(cmd, "desktop", "install", ok=False)
    relay.unlink()
    repo = home / "input repo"
    run("git", "init", "-q", "-b", "main", repo)
    (repo / "notes").write_text("Hello")
    run("git", "-C", repo, "add", "notes")
    run("git", "-C", repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-qm", "first")
    answers = f"rules={repo}\n\nrules:notes\nresearch\nn\nyes\n"
    run(cmd, "new", "Example", "--offline", text=answers)
    assert not (home / "added").exists()
    assert "research" in run(cmd, "check", "Example")
    assert json.loads(run(cmd,"launch","Example","--key","example-1")) == {
        "project":str(home/"T3/Example"),"lead":"claude-cloud","workers":["codex-cloud"]}
    for action in ("approve","review","publish","update","materialize","worktree"):
        assert "usage:" in run(cmd,action,"--help")
    run(cmd, "add", "Example")
    assert (home / "added").read_text().strip() == str(home / "T3/Example")
    assert "mixed team" in run(cmd, "new", "Mixed", "--launch", text=answers, ok=False)
    mixed = answers.replace("research\nn\nyes", "research\ny\nyes")
    cancel = run(cmd, "new", "Mixed", "--launch", text=mixed.replace("yes", "no"))
    assert "Cancelled" in cancel and "Choose Start" not in cancel
    connected = run(cmd, "new", "Mixed", "--launch", text=mixed)
    assert "Choose Start" in connected and "--key team-" in connected
    assert json.loads(connected.splitlines()[-1])["project"] == str(home/"T3/Mixed")
    run(cmd, "new", str(home / "other/Example"), text=answers)
    assert "ambiguous" in run(cmd, "check", "Example", ok=False)
    assert "research" in run(cmd, "check", home / "other/Example")
    previous_list = run(cmd, "list")
    (app / "README.md").write_text("second")
    run(sys.executable, installer)
    assert current.resolve() != first
    assert (current / "README.md").read_text() == "second"
    run(sys.executable, installer)
    shutil.rmtree(home / "Downloads")
    assert run(cmd, "list") == previous_list
    run(cmd, "rollback")
    assert current.resolve() == first and run(cmd, "list") == previous_list
    print("Clean install, name resolution, offline registration, update and rollback passed")

    assert json.loads(run(cmd,"launch","Mixed")) == json.loads(connected.splitlines()[-1])
    assert "--recover" in run(cmd, "team", "--help")
