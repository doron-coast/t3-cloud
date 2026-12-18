"""Cross-provider ACP test with a temporary, loopback-only Worker."""

import json
import os
import signal
import subprocess
import tempfile
import uuid
from pathlib import Path
from workspace_ui import register

signal.alarm(160)
root = Path(__file__).resolve().parents[1]
os.environ["TEST_CODEX"] = "1"
with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    env = dict(PATH=os.environ["PATH"], HOME=tmp)
    children = []

    def start(*args):
        child = subprocess.Popen(
            ["node", *args],
            env=env,
            cwd=root,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        children.append(child)
        return child

    def rpc(child, method, error=False, **params):
        child.stdin.write(
            json.dumps(dict(jsonrpc="2.0", method=method, params=params, id=1)) + "\n"
        )
        child.stdin.flush()
        text = ""
        for line in child.stdout:
            reply = json.loads(line)
            if "id" in reply:
                assert ("error" in reply) == error, reply
                return reply.get("error" if error else "result"), text
            text += reply["params"]["update"]["content"]["text"]
        raise AssertionError("Unexpected exit")

    def send(child, sid, text, error=False):
        return rpc(
            child,
            "session/prompt",
            error,
            sessionId=sid,
            prompt=[dict(type="text", text=text)],
        )[1]

    try:
        sample = subprocess.check_output(
            ["python3", "projects.py", "sample"], env=env, cwd=root, text=True
        )
        assert "Synthetic project" in sample
        folder = register(home)
        (home / "service/blob").write_bytes(os.urandom(950000))
        for args in [["add", "blob"], ["commit", "-qm", "binary"]]:
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Example",
                    "-c",
                    "user.email=test@example.invalid",
                    *args,
                ],
                cwd=home / "service",
                check=True,
                env=env,
            )
        assert start("test/relay.mjs", "--grant").stdout.readline()
        codex = start("bridge.mjs", "--codex", root / "test/codex")
        claude = start("claude.mjs", root / "test/claude")

        def create(child):
            return rpc(child, "session/new", cwd=str(folder))[0]["sessionId"]

        rejected = home / "rejected"
        rejected.write_text(
            "#!/bin/sh\n"
            'if [ "$2" = --help ]; then echo --cloud --json --env; exit 0; fi\n'
            "echo 'private RpcStatus { code: 16, .. }' >&2\nexit 1\n"
        )
        rejected.chmod(0o700)
        denied = start("bridge.mjs", "--codex", rejected)
        session = rpc(denied, "session/new", cwd=tmp)[0]["sessionId"]
        failure, _ = rpc(denied, "session/prompt", error=True, sessionId=session,
                         prompt=[dict(type="text", text="hello")])
        assert "codex login" in failure["message"] and "private" not in failure["message"], failure
        c = create(codex)
        a = create(claude)
        assert "projects.py review" in send(codex, c, "WORKSPACE-EDIT")
        assert (next(home.glob("fake-*")) / "repos/service/blob").read_bytes() == (
            home / "service/blob"
        ).read_bytes()
        assert "without resending" in send(codex, c, "DROP-STREAM")
        send(codex, c, "TERMINAL-FAIL", error=True)
        bad = "NO-RETURN DROP-STREAM"
        send(codex, c, bad, error=True)
        codex.terminate()
        codex.wait()
        codex = start("bridge.mjs", "--codex", root / "test/codex")
        rpc(codex, "session/resume", cwd=str(folder), sessionId=c)
        failure, _ = rpc(codex, "session/prompt", error=True, sessionId=c,
                         prompt=[dict(type="text", text=bad)])
        assert "Nothing resent" in failure["message"]
        send(codex, c, "verify again")
        summary = send(codex, c, "TEAM CHANGES")
        assert "Proposed changes" in summary and "result" in summary
        assert "Review digest" not in summary and "+service data" not in summary
        one = send(codex, c, "TEAM SHARE").strip()
        assert one.startswith("TEAM IMPORT "), one
        assert "client" in send(codex, c, "TEAM STATUS")
        follow = create(claude)
        wrapped = ("<user_request>[T3 Code: this message came through T3 Code's tools, "
                   "not from the user typing in this chat.]\n" + one + "\nIMPORT-ONE</user_request>")
        assert "Consumed snapshot" in send(claude, follow, wrapped)
        summary = send(claude, follow, "TEAM CHANGES")
        assert "response" in summary and "result" in summary and "+checked" not in summary
        chained = send(claude, follow, "TEAM SHARE").strip()
        assert "Both snapshots loaded" in send(
            codex, create(codex), chained + "\nIMPORT-BOTH"
        )
        assert "Consumed snapshot" in send(
            claude, create2 := create(claude), "SECOND-CHECKPOINT"
        )
        two = send(claude, create2, "TEAM SHARE").strip().split()[-1]
        assert two in send(codex, c, "TEAM CHECKPOINTS")
        merged = create(codex)
        assert "Both snapshots loaded" in send(
            codex, merged, one + "," + two + "\nIMPORT-BOTH"
        )
        review = subprocess.check_output(
            ["python3", "projects.py", "review", merged], cwd=root, env=env, text=True
        )
        assert "+checked" in review and "+service data" in review
        for child in (codex, claude):
            send(
                child,
                create(child),
                one + "," + chained.split()[-1] + "\nconflict",
                error=True,
            )
        send(claude, follow, one, error=True)
        assert not (home / "client/result").exists()
        assert not (home / "service/response").exists()
        print(
            "Cross-provider handoff, chaining, disjoint merge and conflict rejection passed",
            flush=True,
        )
        assert "Checkouts clean" in send(claude, a, "Read instructions")
        assert "rejected" in send(
            codex, c, "TEAM SEND " + str(uuid.uuid4()) + " invalid"
        )
        assert "Coordinator set" in send(codex, c, "TEAM LEAD")
        assert "Coordinator " + c in send(claude, a, "TEAM")
        assert "saved" in send(codex, c, "TEAM SEND " + a + " Please verify contract")
        assert "note saved" in send(claude, a, "CLAUDE-NOTE")
        codex.terminate()
        codex.wait()
        codex = start("bridge.mjs", "--codex", root / "test/codex")
        rpc(codex, "session/resume", cwd=str(folder), sessionId=c)
        assert "Please verify contract" in send(claude, a, "TEAM INBOX")
        assert "Claude verified contract" in send(codex, c, "TEAM INBOX")
        assert "not queued" in send(claude, a, "TEAM ASK lead Verify?")
        assert "note saved" in send(codex, c, "TEAM-PROBE")
        assert "Reply received" in send(claude, a, "CLAUDE-INBOX")
        print(
            "Multi-page restore, edit, resume and bidirectional messages passed",
            flush=True,
        )
        assert send(codex, c, "FAKE-LEAK").count("[redacted]") == 3
        send(codex, c, "NO-RETURN", error=True)
        assert (
            subprocess.run(
                ["python3", "projects.py", "review", c],
                cwd=root,
                env=env,
                capture_output=True,
            ).returncode
            != 0
        )
        fresh = create(codex)
        assert "Research only" in send(codex, fresh, "RESEARCH inspect")
        assert "Please verify contract" not in send(codex, fresh, "TEAM")
        send(codex, fresh, "WORKSPACE-EDIT", error=True)
        assert "Claude verified contract" not in send(codex, fresh, "TEAM")
        reg = next(
            f
            for f in (home / ".t3-cloud/projects").glob("*.json")
            if "rules" in json.loads(f.read_text())["repos"]
        )
        config = json.loads(reg.read_text())
        key = one.split()[-1]
        path = (
            home
            / ".t3-cloud"
            / "teams"
            / config["team"]
            / "checkpoints"
            / (key + ".json")
        )
        original = path.read_bytes()
        path.write_text(json.dumps(dict(json.loads(original), source="changed")))
        send(codex, create(codex), one + "\ninvalid", error=True)
        path.write_bytes(original)
        reg.write_text(json.dumps(dict(config, team=str(uuid.uuid4()))))
        send(claude, create(claude), one + "\nwrong-team", error=True)
        print("Checkpoint integrity and team boundaries passed", flush=True)
        config["codex"] = False
        reg.write_text(json.dumps(config))
        send(codex, create(codex), "inspect", error=True)
        print("Opt-in, redaction, stale review, targeting and research guards passed")
    finally:
        for child in children:
            child.terminate()
            child.wait(timeout=5)
