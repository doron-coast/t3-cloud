"""Offline dispatch guard tests."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from coordinate import Router, eligible, save

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    ready = dict(
        status="completed",
        pendingRequestCount=0,
        threadId="worker",
        projectId="sample",
        providerInstanceId="claude-cloud",
    )
    assert eligible(ready)
    assert not eligible({})
    r = Router.__new__(Router)
    r.members = {
        "worker": ("worker", "sample", "claude-cloud"),
        "lead": ("lead", "sample", "codex-cloud"),
    }
    r.lead = "lead"
    r.board = root
    r.reg = root / "registry"
    r.team = "team"
    r.outstanding = set()
    save(r.reg, {"team": "team"})
    save(root / "lead", "lead")
    def forbidden(*args):
        raise AssertionError("Unexpected worker launch")

    r.initialize = forbidden
    for lead_id, provider in [("lead", "codex-cloud"), ("missing", "claude-cloud")]:
        save(root / "lead", lead_id)
        try:
            r.add_workers([provider])
        except ValueError:
            pass
        else:
            raise AssertionError("Unbound lead or missing relay was accepted")
    save(root / "lead", "lead")
    del r.initialize
    print("Worker creation blocked for missing lead and disabled Codex relay")
    note = root / "test.note"
    save(
        note,
        {
            "kind": "assignment",
            "from": "lead",
            "to": "worker",
            "body": "do not execute",
        },
    )

    def fake(action, thread, *args):
        assert action == "show", "Unexpected delivery"
        if thread == "lead":
            return dict(
                thread=dict(ready, threadId="lead", providerInstanceId="codex-cloud")
            )
        return dict(thread=target)

    r.call = fake
    for field, value in [
        ("pendingRequestCount", 1),
        ("waitingForInput", True),
        ("status", "running"),
        ("status", "failed"),
        ("snoozed", True),
        ("settled", True),
        ("activeRunId", "r"),
        ("archived", True),
        ("worktreePath", "somewhere"),
    ]:
        target = {**ready, field: value}
        assert not r.dispatch(note), field
    target = dict(ready, projectId="different")
    try:
        r.dispatch(note)
    except RuntimeError:
        pass
    else:
        raise AssertionError("Project mismatch was accepted")
    target = ready
    for msg in [
        {"kind": "assignment", "from": "worker", "to": "lead"},
        {"kind": "assignment", "from": "lead", "to": "all"},
        {"kind": "assignment", "from": "lead", "to": "lead"},
        {"kind": "report", "from": "worker", "to": "lead", "parent": "unknown"},
        {"kind": None, "from": "lead", "to": "worker"},
    ]:
        save(note, msg)
        assert not r.dispatch(note)
    question = dict(kind="question", **{"from": "worker", "to": "lead"})
    save(note, question)
    assert not r.dispatch(note)
    r.peers = True
    r.questions = {("original", "lead", "worker")}
    for sender, recipient, parent in [
        ("lead", "worker", "other"), ("worker", "lead", "original")
    ]:
        save(note, dict(kind="answer", parent=parent, **{"from": sender, "to": recipient}))
        assert not r.dispatch(note)
    save(note, question)
    target = dict(ready, pendingRequestCount=1)
    assert not r.dispatch(note)
    r.peers = False
    assert not list(root.glob("*.ticket"))
    print("Waiting, busy, stale, mismatched and loop guards passed")

    import time

    assignment = {"kind": "assignment", "from": "lead", "to": "worker"}
    save(note, assignment)
    reply = root / "reply.note"
    report = {"kind": "report", "from": "worker", "to": "lead", "parent": "ticket"}
    save(reply, report)
    for status, old in [
        ("held", False),
        ("unconfirmed", False),
        ("completed", True),
        ("completed", False),
    ]:
        r.outstanding.clear()
        r.journal(note, assignment, status, "ticket")
        if old:
            import json

            entry = note.with_suffix(".delivery")
            save(
                entry, dict(json.loads(entry.read_text()), time=int(time.time()) - 3700)
            )
        seen = {note, reply}
        r.restore(seen)
        assert note in seen
        assert (reply not in seen) == (status == "completed" and not old)
    duplicate = root / "duplicate.note"
    save(duplicate, report)
    for status in ("completed", "unconfirmed", "held"):
        r.journal(reply, report, status)
        seen = {note, reply, duplicate}
        r.restore(seen)
        assert len(seen) == 3 and not r.outstanding
    print("Expired, interrupted and duplicate report guards passed")

# Use real Git snapshots for the dispatcher preflight. A rejected proposal
# must never invoke the provider CLI, even if the same worker later edits it.
import os
import subprocess
import re
import coordinate
import projects
import uuid

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / '.t3-cloud'
    projects.ROOT = coordinate.ROOT = root
    projects.RUNS = coordinate.RUNS = root / "runs"
    projects.REGISTRY = root / "projects"
    folder = projects.sample()
    router = Router(folder, root)
    router.lead = str(uuid.uuid4())
    save(router.board / "lead", router.lead)
    router.deadline = time.monotonic() + 60
    router.review_with = "claude-cloud"
    router.check = lambda _: True

    def unexpected(*args, **kwargs):
        raise AssertionError("Review sent despite failed preflight")

    router.call = unexpected
    notes = []
    for i in range(2):
        run = projects.RUNS / str(uuid.uuid4())
        run.mkdir(parents=True)
        projects.snapshot(run, coordinate.read(router.reg), False, [])
        state = coordinate.read(run / "state.json")
        state["turn"] = str(uuid.uuid4())
        state["delivery"] = str(uuid.uuid4())
        state["changes"] = dict.fromkeys(state["repos"], "")
        state["changes"]["client"] = (
            "diff --git a/result b/result\nnew file mode 100644\n"
            f"--- /dev/null\n+++ b/result\n@@ -0,0 +1 @@\n+value{i}\n"
        )
        save(run / "state.json", state)
        note = router.board / f"{i}.note"
        notes.append(note)
        router.journal(note, {"kind":"assignment","from":router.lead,"to":run.name},
                       "completed", state["delivery"], state["turn"])
    def status():
        key = coordinate.read(notes[0].with_suffix(".delivery"))["key"]
        return coordinate.read(router.board / (key + ".review"))["status"]

    assert router.review_batch(notes, 3) == 0 and status() == "conflict"
    # Replay each option from the actual local ACP response against fresh clones.
    output = subprocess.check_output(
        ["node", "--input-type=module", "-e",
         "import {command} from './team.mjs'; console.log(command(process.argv[1], process.argv[2], 'TEAM RECOVER'));",
         router.team, run.name],
        cwd=Path(__file__).resolve().parents[1],
        env=dict(os.environ, HOME=tmp), text=True,
    )
    keys = re.findall(r"(?m)^    TEAM IMPORT ([a-f0-9]{64})$", output)
    assert len(keys) == len(set(keys)) == 2 and "Conflicting edits" in output
    results = set()
    for key in keys:
        with tempfile.TemporaryDirectory(dir=root) as scratch:
            restored = Path(scratch)
            projects.snapshot(restored, coordinate.read(router.reg), False, [key])
            results.add(projects.git(restored / "client.git", "show", "refs/heads/snapshot:result"))
    assert results == {b"value0\n", b"value1\n"}
    print("Both TEAM RECOVER options restored independently from a real Git conflict")
    assert router.review_batch(notes[:1], 1) == 0 and status() == "held"
    state["turn"] = str(uuid.uuid4())
    save(run / "state.json", state)
    assert router.review_batch(notes, 3) == 0 and status() == "held"
    print("Conflict, budget and stale snapshot blocked before provider launch")

    # The review prompt includes only trusted range metadata, never old source.
    store = run / "client.git"
    base = state["repos"]["client"]["base"]
    def git(*args, data=None):
        import subprocess
        return subprocess.run(["git", *args],cwd=store,input=data,check=True,stdout=subprocess.PIPE).stdout.decode().strip()
    git("read-tree", base)
    for filename in ["input", "extra file"]:
        blob = git("hash-object", "-w", "--stdin", data=b"private text\nsecond line\n")
        git("update-index", "--add", "--cacheinfo", "100644", blob, filename)
    git("update-ref", "refs/heads/snapshot",
        git("-c","user.name=Test","-c","user.email=test@example.invalid",
            "commit-tree",git("write-tree"),"-m","test"))
    rows = coordinate.change_map(run)
    assert [row["status"] for row in rows] == ["A", "M"]
    assert rows[0]["ranges"] == ["-0,0 +1,2"] and rows[1]["ranges"] == ["-1 +1,2"]
    assert "private text" not in str(rows) and rows[0]["path"] == "extra file"
    assert coordinate.change_map(run, 5) == [{"moreFiles":True}]
    excerpt = coordinate.review_excerpt("critical" + "x"*4000 + "last")
    assert len(excerpt) <= 2000 and excerpt.startswith("critical") and excerpt.endswith("last")
    print("Review metadata, truncation and finding priority passed")
