"""Loopback ACP, ephemeral repos and a local GitHub stand-in. No credentials."""

import json
import os
import re
import signal
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

signal.alarm(120)
root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    env = dict(
        HOME=tmp,
        PATH=tmp + ":" + os.environ["PATH"],
        GIT_CONFIG_NOSYSTEM="1",
        GIT_ALLOW_PROTOCOL="file",
    )

    def run(*args, cwd=root, input=None, ok=True, error=None):
        proc = subprocess.run(
            args,
            cwd=cwd,
            env=env,
            text=True,
            input=input,
            capture_output=True,
            timeout=15,
        )
        assert (proc.returncode == 0) == ok, (args, proc.stdout, proc.stderr)
        if error:
            assert error in proc.stderr, proc.stderr
        return proc.stdout.strip()

    def cli(*args, **kw):
        return run("python3", "projects.py", *args, **kw)

    def git(src, *args):
        return run("git", *args, cwd=src)

    folder = home / "group"
    options = ["init", folder, "--instructions", "rules:input", "--plan"]
    for name in ("rules", "client", "service"):
        path = home / name
        path.mkdir()
        git(path, "init", "-qb", "main")
        git(path, "config", "user.name", "Example")
        git(path, "config", "user.email", "test@example.invalid")
        (path / "input").write_text("old")
        git(path, "add", "input")
        git(path, "commit", "-qm", "history")
        (path / "input").write_text(
            "shared guidance" if name == "rules" else name + " data\n"
        )
        git(path, "commit", "-qam", "base")
        (path / "untracked").write_text("never upload")
        git(
            path,
            "remote",
            "add",
            "origin",
            "https://github.com/example/" + name + ".git",
        )
        options += ["--repo", name + "=" + str(path)]
    t3 = home / "t3"
    calls = home / "t3-calls"
    t3.write_text("""#!/bin/sh
printf '%s|%s|%s|%s|%s\\n' "$T3CODE_HOME" "$#" "$1" "$2" "$3" >> "$HOME/t3-calls"
test ! -f "$HOME/offline"
""")
    t3.chmod(0o700)
    guided = home / "guided"
    answers = f"rules={home / 'rules'}\nclient={home / 'client'}\n\nrules:input\nplan\ny\n"
    assert "Cancelled" in cli("wizard", guided, input=answers+"n\n")
    cli("check", guided, ok=False)
    assert "Registered." in cli("wizard", guided, input=answers+"y\n")
    result = cli("check", guided)
    assert "Mode plan" in result and "rules:input" in result and "Team on · Codex relay on" in result
    assert "shared guidance" not in result and "never upload" not in result
    cli("wizard", guided, input=answers+"y\n", ok=False)
    extra = home / "Extra project"
    cli("add-to-t3", extra, ok=False, error="Unregistered")
    assert "Cancelled" in cli("wizard", "--add-to-t3", extra, input=answers+"n\n")
    assert not calls.exists()
    assert "Added folder" in cli("wizard", "--add-to-t3", extra, input=answers+"y\n")
    first = f"{home.resolve()}/.t3-cloud/t3-live-default|3|project|add|{extra.resolve()}"
    assert calls.read_text().splitlines() == [first]
    retry = home / "Retry project"
    profile = home / "Another profile"
    env["T3CODE_HOME"] = str(profile)
    (home / "offline").touch()
    cli("wizard", "--add-to-t3", retry, input=answers+"y\n", ok=False,
        error="python3 projects.py add-to-t3")
    assert "Mode plan" in cli("check", retry)
    (home / "offline").unlink()
    tracked = home / "client/input"
    saved = tracked.read_bytes()
    tracked.write_text("dirty")
    cli("add-to-t3", retry, ok=False, error="Commit or stash")
    tracked.write_bytes(saved)
    assert "Added folder" in cli("add-to-t3", retry)
    again = f"{profile.resolve()}|3|project|add|{retry.resolve()}"
    assert calls.read_text().splitlines() == [first, again, again]
    del env["T3CODE_HOME"]
    print("Optional T3 add, cancellation, offline retry and profile selection passed")
    assert not (home / ".t3-cloud/runs").exists()
    print("Guided registration, cancellation and disposable local preflight passed")
    cli(*options)
    relay = subprocess.Popen(
        ["node", "test/relay.mjs", "--grant"], cwd=root, env=env, stdout=subprocess.PIPE
    )
    agent = subprocess.Popen(
        ["node", "claude.mjs", root / "test/claude"],
        cwd=root,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )

    def rpc(method, **params):
        agent.stdin.write(
            json.dumps(dict(jsonrpc="2.0", id=1, method=method, params=params)) + "\n"
        )
        agent.stdin.flush()
        log = ""
        for line in agent.stdout:
            obj = json.loads(line)
            if "id" in obj:
                assert "result" in obj, obj
                return obj["result"], log
            log += str(obj)
        raise RuntimeError(log)

    try:
        assert relay.stdout.readline()
        sid = rpc("session/new", cwd=str(folder))[0]["sessionId"]

        def prompt(text):
            return rpc(
                "session/prompt", sessionId=sid, prompt=[dict(type="text", text=text)]
            )[1]

        log = prompt("Plan changes")
        assert "projects.py approve" in log, log
        cloud = next(home.glob("session_*"))
        client = cloud / "repos/client"
        assert (
            git(client, "rev-list", "--count", "HEAD") == "1"
            and not (client / "untracked").exists()
        )
        assert tmp not in (cloud / "project.json").read_text()
        cli("approve", sid)
        log = prompt("WORKSPACE-EDIT")
        assert "projects.py review" in log and "t3-cloud worktree" in log, log
        assert not (home / "client/result").exists()
        run("python3", "cloud_project.py", "setup", cwd=cloud)
        assert (client / "result").read_text() == "service data\n"
        print(
            "ACP, plan approval, three snapshots, encrypted capture, resume passed",
            flush=True,
        )
        remotes = {}
        for name in ("client", "service"):
            store = home / ".t3-cloud/runs" / sid / (name + ".git")
            remote = remotes[name] = home / (name + ".git")
            git(home, "clone", "--bare", str(home / name), str(remote))
            git(store, "config", "url." + str(remote) + ".insteadOf",
                "https://github.com/example/" + name + ".git")
        remote = remotes["client"]
        service = remotes["service"]
        # Block every non-file transport even if a rewrite fails.
        (home / ".gitconfig").write_text(
            '[protocol]\n allow = never\n[protocol "file"]\n allow = always\n'
        )
        initial = cli("review", sid)
        assert "+service data" in initial
        (cloud / "repos/service/response").write_text("checked")
        cli("receive", sid, input=run("python3", "cloud_project.py", "capture", cwd=cloud))
        review = cli("review", sid)
        assert "+service data" in review and "+checked" in review
        assert "Review digest " in review, review
        digest = review.split()[-1]

        stat = cli("review", sid, "--stat")
        for repo, filename in (("client", "result"), ("service", "response")):
            assert re.search(rf"(?m)^{repo}\b", stat), stat
            assert re.search(rf"(?m)^\s*{filename} +\| +1 +\+$", stat), stat
        assert stat.count("1 file changed, 1 insertion(+)") == 2, stat
        for text in ("diff --git", "+service data", "+checked", "Review digest"):
            assert text not in stat, stat
        assert f"python3 projects.py review {sid}" in stat.splitlines()[-1], stat

        output = cli("materialize", sid, "--add-to-t3")
        rid = output.splitlines()[0].split()[-1]
        offline = home / ".t3-cloud/reviews" / rid
        for name, added in (("client", "result"), ("service", "response")):
            path = offline / name
            assert not git(path, "remote")
            assert git(path, "rev-list", "--count", "HEAD") == "1"
            assert git(path, "diff", "--cached", "--name-only") == added
            assert f"|project|add|{path.resolve()}" in (home / "t3-calls").read_text()
            assert not (path / ".git/objects/info/alternates").exists()
        assert not (offline / "rules").exists()
        local = ["--from-review", rid]
        changes = offline / "client/result"
        changes.write_text("resolved\n")
        cli("review", sid, *local, ok=False, error="stage all")
        git(offline / "client", "add", "result")
        resolved = cli("review", sid, *local)
        assert "+resolved" in resolved and resolved.split()[-1] != digest
        assert cli("review", sid) == review
        print("Offline staged Git review, T3 add and isolated edits passed")
        work = home / ".t3-cloud/worktrees"
        src = home / "client"
        other = home / "service"
        origin = git(other, "remote", "get-url", "origin")
        git(other, "remote", "set-url", "origin", "https://github.com/example/moved.git")
        cli("worktree", sid, ok=False, error="Origin changed")
        assert not work.exists()
        git(other, "remote", "set-url", "origin", origin)
        git(other, "switch", "-q", "--detach", "HEAD^")
        cli("worktree", sid, ok=False, error="HEAD changed")
        git(other, "switch", "-q", "main")
        assert not work.exists()
        # An unrelated edit staged after capture stays in the original index.
        (src / "personal").write_text("local only")
        git(src, "add", "personal")
        before = git(src, "write-tree")
        output = run("python3", "t3-cloud", "worktree", sid, *local)
        branch = output.splitlines()[0].split()[-1]
        linked = next(work.iterdir())
        for name, added in (("client","result"), ("service","response")):
            path = linked / name
            assert (path / ".git").is_file()
            assert git(path, "branch", "--show-current") == branch
            assert git(path, "rev-parse", "HEAD") == git(home / name, "rev-parse", "HEAD")
            assert git(path, "remote", "get-url", "origin") == git(home/name, "remote", "get-url", "origin")
            assert git(path, "diff", "--cached", "--name-only") == added
            assert f"|project|add|{path.resolve()}" in (home / "t3-calls").read_text()
        assert not (linked / "rules").exists() and not (linked / "client/personal").exists()
        assert (linked / "client/result").read_text().strip() == "resolved"
        git(linked / "client", "commit", "-qm", "local review")
        git(linked / "client", "push", str(remote), "HEAD:refs/heads/" + branch)
        assert git(remote, "show", branch + ":result") == "resolved"
        assert git(src, "write-tree") == before and git(src, "branch", "--show-current") == "main"
        assert not (src / "result").exists()
        git(src, "restore", "--staged", "personal")
        (src / "personal").unlink()
        again = cli("worktree", sid, "--offline")
        assert branch not in again and git(linked / "client", "log", "-1", "--format=%s") == "local review"
        print("Linked branches, staged edits, T3 registration and original index isolation passed")
        pub = ["publish", sid, "client", "--pr", "--title", "Synthetic", "--confirm"]
        # Restrict PATH so no installed gh can run in the missing-CLI case.
        for exe in ("git", "python3"):
            (home / exe).symlink_to(shutil.which(exe))
        env["PATH"] = tmp
        cli(*pub, digest, ok=False, error="Install GitHub CLI")
        env["PATH"] = tmp + ":" + os.environ["PATH"]
        gh = home / "gh"
        gh.write_text('#!/bin/sh\necho "$@" >> "$HOME/pr"\n[ ! -f "$HOME/fail-pr" ]\n')
        gh.chmod(0o700)
        cli(*pub, "invalid", ok=False)
        cli(*pub, initial.split()[-1], ok=False, error="Invalid digest")
        cli("publish", sid, "rules", "--title", "Skip", "--confirm", digest, ok=False)
        assert not (home / "pr").exists()
        batch = ["publish", sid, "client", "service", "--pr", "--title", "Synthetic", *local, "--confirm"]
        approved = resolved.split()[-1]
        cli(*batch, digest, ok=False, error="Invalid digest")
        original = git(service, "rev-parse", "main")
        git(service, "update-ref", "refs/heads/main", "main^")
        cli(*batch, approved, ok=False, error="Remote base differs")
        assert not git(remote, "for-each-ref", "refs/heads/t3/" + sid)
        git(service, "update-ref", "refs/heads/main", original)
        (home / "fail-pr").touch()
        cli(*batch, approved, ok=False, error="Not attempted: service")
        (home / "fail-pr").unlink()
        assert git(remote, "show", "t3/" + sid + ":result") == "resolved"
        assert git(remote, "rev-parse", "t3/" + sid + "^") == git(
            home / "client", "rev-parse", "HEAD"
        )
        assert (
            "--repo github.com/example/client --base main --head t3/" + sid
            in (home / "pr").read_text()
        )
        cli(*pub, digest, ok=False, error="Thread branch already exists")
        branch = "refs/heads/t3/" + sid
        assert not git(service, "for-each-ref", branch)
        pub[2] = "service"
        original = git(service, "rev-parse", "main")
        git(service, "update-ref", "refs/heads/main", "main^")
        cli(*pub, digest, ok=False, error="Remote base differs")
        assert not git(service, "for-each-ref", branch)
        git(service, "update-ref", "refs/heads/main", original)
        (home / "fail-pr").touch()
        cli(*pub, digest, ok=False, error="PR creation is unconfirmed")
        assert git(service, "show", branch + ":response") == "checked"
        assert git(service, "rev-parse", branch + "^") == original
        cli(*pub, digest, ok=False, error="Thread branch already exists")
        calls = (home / "pr").read_text().splitlines()
        assert len(calls) == 2 and "--repo github.com/example/service" in calls[1]
        for name, dest in remotes.items():
            assert git(dest, "rev-parse", "main") == git(home / name, "rev-parse", "HEAD")
            assert git(home / name, "status", "--porcelain") == "?? untracked"
        print("Two isolated pushes, stale digest/base, overwrite and PR failure checks passed")
        second = str(uuid.uuid4())
        cli("prepare", second, folder, "--fresh")
        cli("receive", second, input=json.dumps(dict(client="", service="", rules="")))
        cli("approve", second)
        cli("receive", second, input=run("python3", "cloud_project.py", "capture", cwd=cloud))
        for name, dest in remotes.items():
            store = home / ".t3-cloud/runs" / second / (name + ".git")
            git(store, "config", "url." + str(dest) + ".insteadOf",
                "https://github.com/example/" + name + ".git")
        token = cli("review", second).split()[-1]
        cli("publish", second, "client", "client", "--title", "Batch", "--confirm", token,
            ok=False, error="Duplicate publish destination")
        cli("publish", second, "client", "service", "--title", "Batch", "--confirm", token)
        assert git(remote, "show", "t3/" + second + ":result") == "service data"
        assert git(service, "show", "t3/" + second + ":response") == "checked"
        assert (home / "pr").read_text().splitlines() == calls
        print("Two-repository batch publish and duplicate destination refusal passed")
        (client / "input").unlink()
        (client / "binary").write_bytes(b"\0" * 100)
        for prefix in ["first", "second"]:
            long_dir = client / (prefix + "x" * 100)
            long_dir.mkdir()
            (long_dir / "example.txt").write_text("hidden body")
        (client / "display\u202ename.txt").write_text("hidden body")
        delta = run("python3", "cloud_project.py", "capture", cwd=cloud)
        cli("receive", sid, input=delta)
        review = cli("review", sid)
        cli("review", sid, *local, ok=False, error="Stale local review")
        assert "deleted file" in review and "GIT binary patch" in review
        stats = cli("review", sid, "--stat")
        assert "input" in stats and "binary" in stats
        for prefix in ["first", "second"]:
            assert prefix + "x" * 100 + "/example.txt" in stats
        for hidden in ["\u202e", "GIT binary patch", "hidden body", "Review digest", "diff --git"]:
            assert hidden not in stats, hidden
        assert cli("review", sid) == review
        print("Stat summary, binary, deletion, long paths and escaped names passed")
        (client / ".env").write_text("fake")
        run("python3", "cloud_project.py", "capture", cwd=cloud, ok=False)
        (client / ".env").unlink()
        (client / "link").symlink_to("result")
        cli(
            "receive",
            sid,
            input=run("python3", "cloud_project.py", "capture", cwd=cloud),
        )
        cli("review", sid, ok=False)
        cli("review", sid, "--stat", ok=False)
        cli("materialize", sid, ok=False)
        print("Binary, deletion, secret filename and symlink checks passed")
        cli("prepare", sid, folder, "--bound")
        cli("review", sid, ok=False)
        cli("review", sid, "--stat", ok=False)
        cli("receive", sid, input="{}", ok=False)
        sid = str(uuid.uuid4())
        cli("prepare", sid, folder, "--fresh", "--research")
        cli(
            "receive",
            sid,
            input=json.dumps(dict(client="bad", service="", rules="")),
            ok=False,
        )
        cli("approve", sid, ok=False)
        cli("review", sid, ok=False)
        cli("review", sid, "--stat", ok=False)
        print("Stale review, incomplete capture and research restrictions passed")
    finally:
        for child in [agent, relay]:
            child.terminate()
            child.wait(timeout=5)
