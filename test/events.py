from pathlib import Path
import subprocess, sys, json, os, re


def emit(event, **kw):
    return subprocess.check_output(
        ["node", "hook.mjs"],
        input=json.dumps(dict(hook_event_name=event, **kw)).encode(),
        env=dict(os.environ, CLAUDE_CODE_REMOTE="true"),
    )


emit("UserPromptSubmit")
emit("PreToolUse", tool_name="Bash")
text = "Scratch reply"
from pathlib import Path
if "Review the combined snapshot for compatibility" in sys.argv[1]:
    assert "Research only" in sys.argv[1] and "Includes 2 imported" in sys.argv[1]
    assert Path("repos/client/result").read_bytes() == Path("repos/service/input").read_bytes()
    assert Path("repos/service/response").read_text() == "checked"
    text = "Verified native review"
elif "Review the combined proposal" in sys.argv[1]:
    assert '"path": "result", "status": "A", "ranges": ["-0,0 +1' in sys.argv[1]
    assert "Research only" in sys.argv[1]
    assert Path("repos/client/result").read_bytes() == Path("repos/service/input").read_bytes()
    if "Includes 2 imported" in sys.argv[1]:
        assert Path("repos/service/response").read_text() == "review me"
    text = "Verified combined proposal"
elif "Team question for information only" in sys.argv[1]:
    sender = re.search(r"End with T3_SEND ([a-f0-9-]{36})", sys.argv[1])[1]
    assert "SAMPLE-QUESTION" in sys.argv[1]
    text = "T3_SEND " + sender + " SAMPLE-RESPONSE"
elif target := re.search(r"DELEGATE-SAMPLE ([0-9a-f-]{36})", sys.argv[1]):
    text = "T3_SEND " + target[1] + " VERIFY-SAMPLE" + (" EDIT-REVIEW" if "EDIT-REVIEW" in sys.argv[1] else "")
elif (
    "Automatic coordinator update" in sys.argv[1]
    and "Worker checked sample" in sys.argv[1]
):
    text = "Coordinator received sample result" + (" Review delivered" if "Verified combined proposal" in sys.argv[1] else "")
elif (
    "Automatic assignment from the project lead" in sys.argv[1]
    and "VERIFY-SAMPLE" in sys.argv[1]
):
    if "EDIT-REVIEW" in sys.argv[1]:
        Path("repos/service/response").write_text("review me")
    text = "T3_SEND lead Worker checked sample"
elif "CLAUDE-NOTE" in sys.argv[1]:
    assert "Please verify contract" in sys.argv[1]
    text = "T3_SEND lead Claude verified contract"
elif "CLAUDE-INBOX" in sys.argv[1]:
    assert "Codex verified reply" in sys.argv[1]
    text = "Reply received"
elif "UI-HANDOFF" in sys.argv[1]:
    assert (
        Path("repos/client/result").read_bytes()
        == Path("repos/service/input").read_bytes()
    )
    assert "Research only" in sys.argv[1]
    text = "Verified unpublished changes"
elif "IMPORT-ONE" in sys.argv[1] or "SECOND-CHECKPOINT" in sys.argv[1]:
    from pathlib import Path

    if "IMPORT-ONE" in sys.argv[1]:
        assert Path("repos/client/result").read_text() == "service data"
    Path("repos/service/response").write_text("checked")
    text = "Consumed snapshot"
elif "WORKSPACE-EDIT" in sys.argv[1]:
    from pathlib import Path

    assert Path("repos/ready").exists() and "shared guidance" in sys.argv[1]
    Path("repos/client/result").write_text(Path("repos/service/input").read_text())
    text = "Workspace updated"
elif "Call mcp__claude-code-remote__check_repo_access exactly once" in sys.argv[1]:
    args = dict(
        tool_name="mcp__claude-code-remote__check_repo_access",
        tool_input=dict(owner="example", repo="demo"),
    )
    emit("PreToolUse", tool_use_id="example-use", **args)
    data = emit(
        "PermissionRequest", permission_suggestions=[dict(type="addRules")], **args
    )
    dec = json.loads(data)["hookSpecificOutput"]["decision"]
    assert dec == dict(behavior="allow", updatedInput=args["tool_input"])
    assert not emit("PermissionRequest", permission_suggestions=[], **args)
    emit("PostToolUse", tool_use_id="example-use", **args)
    text = "Simulated native result"
elif "PERMISSION-PROBE" in sys.argv[1]:
    results = []
    assert not emit("PermissionRequest", tool_name="mcp__sample__protected",
                    tool_input={"item": 1}, _meta={"anthropic/requiresUserInteraction": True})
    for tool, args in [
        ("Bash", {"command": "echo hello"}),
        ("mcp__sample__future", {"item": 1}),
        ("Edit", {"file_path": "sample", "old_string": "x", "new_string": "y"}),
    ] + [
        (
            "mcp__claude-code-remote__check_repo_access",
            {"owner": "example", "repo": "api"},
        )
    ] * 2:
        emit("PreToolUse", tool_name=tool, tool_input=args)
        data = emit("PermissionRequest", tool_name=tool, tool_input=args)
        if tool == "mcp__sample__future":
            assert not emit("PermissionRequest", tool_name=tool, tool_input=args)
            emit(
                "PostToolUseFailure",
                tool_name=tool,
                error="MCP tool call requires approval",
            )
        results.append(
            json.loads(data)["hookSpecificOutput"]["decision"]["behavior"]
            if data
            else "native"
        )
    text = "PROBE " + " ".join(results)
elif "Only perform this project setup test" in sys.argv[1]:
    for owner, repo in [("example", "api"), ("demo", "web")]:
        decision = emit(
            "PermissionRequest",
            tool_name="mcp__claude-code-remote__add_repo",
            tool_input=dict(owner=owner, repo=repo, access="read"),
        )
        assert json.loads(decision)["hookSpecificOutput"]["decision"] == {
            "behavior": "allow"
        }
    text = "Simulated approval complete"
elif "BUNDLE-SMOKE" in sys.argv[1]:
    from pathlib import Path
    from hashlib import sha256

    repos = [Path("repos") / r for r in ("instructions", "client", "service")]
    assert Path("repos/ready").is_file()
    prefix = sha256(b"".join((r / "input").read_bytes() for r in repos)).hexdigest()[
        :12
    ]
    for r in repos[1:]:
        (r / "result.txt").write_text(prefix)
    statuses = [
        subprocess.check_output(["git", "status", "--porcelain"], cwd=r).strip()
        for r in repos
    ]
    assert statuses == [b"", b"?? result.txt", b"?? result.txt"]
    text = "BUNDLE " + prefix
elif "CHECK-7" in sys.argv[1]:
    text = "CHECK-7 " + open("test-choice").read()
elif "color" in sys.argv[1]:
    q = {"question": "Choose color", "options": [{"label": "Blue"}, {"label": "Gold"}]}
    data = emit(
        "PreToolUse", tool_name="AskUserQuestion", tool_input=dict(questions=[q])
    )
    text = (
        json.loads(data)["hookSpecificOutput"]["updatedInput"]["answers"][
            "Choose color"
        ]
        if data
        else "no input"
    )
    with open("test-choice", "w") as f:
        f.write(text)
emit("MessageDisplay", delta=text, final=True)
emit("Stop", last_assistant_message=text)
