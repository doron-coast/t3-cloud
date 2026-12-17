"""Real T3 launcher and CLI with disposable checkouts and simulated providers."""

import json
import os
import signal
from pathlib import Path
import subprocess
import sys


def exercise(home, env, root):
    env = dict(env, T3CODE_HOME=str(home / ".t3-cloud/t3-live-default"))

    def call(*args):
        return subprocess.check_output(args, cwd=root, env=env, text=True, timeout=65)

    def thread(*args):
        return json.loads(call("t3", "thread", *args, "--json"))

    flags = ["--native-queue"] if os.environ.get("TEST_QUEUE") else []
    if os.environ.get("TEST_PEER_CHECK") == "1":
        subprocess.run(["python3", "-u", "coordinate.py", *flags, "--check-peer"],
                       env=env, cwd=root, timeout=210, check=True)
        teams = home / ".t3-cloud/teams"
        assert not list(teams.glob("*/active"))
        if flags:
            import time
            import uuid

            # A keyed replay preserves completion after ticket consumption.
            # A new run presenting the spent ticket cannot start an agent.
            receipt = json.loads(next(teams.glob("*/*.delivery")).read_text())
            board = next(teams.glob("*/*.delivery")).parent
            def workflow(*args):
                return json.loads(call("t3", "workflow", *args, "--json"))

            runs = workflow("list")
            for run in runs:
                if (run.get("result") or {}).get("ticket") == receipt["key"]:
                    break
            else:
                raise AssertionError("No completed delivery workflow")
            payload = json.dumps(dict(ticket=receipt["key"], team=board.name,
                                      threadId=run["result"]["threadId"], kind=receipt["kind"]))
            def launch(key):
                return workflow("start", "cloud-delivery", "--key", key, "--input", payload)["run"]

            assert launch(receipt["key"])["runId"] == run["runId"]
            rejected = launch(str(uuid.uuid4()))
            for _ in range(15):
                detail = workflow("show", rejected["runId"])
                assert not any(s["kind"] == "agent" for s in detail["steps"])
                if detail["run"]["status"] in ("paused", "failed"):
                    break
                time.sleep(.4)
            else:
                raise AssertionError("Spent ticket failed to stop the workflow")
            print("Completed run reused and spent delivery rejected before agent step")
        assert any(json.loads(path.read_text())["body"] == "Ready for work"
                   and not path.with_suffix(".delivery").exists()
                   for path in teams.glob("*/*.note"))
        return
    review = os.environ.get("TEST_REVIEW") == "1"
    parallel = os.environ.get("TEST_PARALLEL") == "1"
    with (home / "router.log").open("w") as log:
        proc = subprocess.Popen(
            [
                "python3",
                "-u",
                "coordinate.py",
                *flags,
                "--sample",
                "--start",
                os.environ["TEST_AUTO"],
                *(
                    ["--worker", "claude-cloud", "--worker", "codex-cloud"]
                    if parallel
                    else []
                ),
                "--limit",
                *(["5" if parallel else "3", "--review-with", "claude-cloud"] if review else ["2"]),
            ],
            env=env,
            cwd=root,
            stdout=log,
        )
        try:
            import time

            for _ in range(600):
                status = (home / "router.log").read_text()
                if "Ready for new assignments" in status:
                    break
                if proc.poll() is not None:
                    raise RuntimeError(status)
                time.sleep(0.2)
            else:
                raise TimeoutError("Router did not start")
            print(status, flush=True)
            targets = [
                row.split()[-1]
                for row in status.splitlines()
                if row.startswith("Worker ")
            ]
            assert len(targets) == (2 if parallel else 1)
            folder = next(home.glob(".t3-cloud/samples/*/Example"))
            assert str(folder) in call("python3", "projects.py", "list")
            rows = thread("list", "--project", folder)
            lead = next(
                x["threadId"] for x in rows if x["title"].startswith("Coordinator")
            )
            worker = next(
                x["threadId"] for x in rows if x["title"].startswith("Worker")
            )
            assert (
                "T3_SEND"
                in thread(
                    "send",
                    lead,
                    ("EDIT-REVIEW " if review else "") + " ".join("DELEGATE-SAMPLE " + target for target in targets),
                    "--wait",
                )["reply"]
            )
            assert proc.wait(timeout=150) == 0
            if review:
                receipts = list((home/".t3-cloud/teams").glob("*/*.review"))
                assert len(receipts) == len(targets)
                receipt = receipts[0]
                saved = json.loads(receipt.read_text())
                assert saved["status"] == "completed", saved
                assert len(saved["checkpoints"]) == len(targets)
                assert "Verified combined proposal" in saved["summary"]
                assert "Review delivered" in thread("show", lead, "--messages", "2")["messages"][-1]["text"]
                print("Automatic checkpoint import, clean review and report passed")
            if parallel and not review:
                lines = (home / "router.log").read_text().splitlines()
                assert (
                    len(
                        [
                            x
                            for x in lines[: lines.index("Completed assignment")]
                            if x.startswith("Sending assignment")
                        ]
                    )
                    == 2
                ), lines
                print(
                    "Two concurrent assignments confirmed. Recovering queued reports.",
                    flush=True,
                )
                subprocess.run(
                    [
                        "python3",
                        "coordinate.py",
                        folder,
                        "--recover",
                        "--limit",
                        "2",
                        "--minutes",
                        "2",
                    ],
                    env=env,
                    cwd=root,
                    check=True,
                    timeout=160,
                )
                history = thread("show", lead, "--messages", "10")["messages"]
                assert (
                    sum(
                        "Coordinator received sample result" in m["text"]
                        for m in history
                    )
                    == 2
                )
            last = lambda tid: thread("show", tid, "--messages", "2")["messages"][-1][
                "text"
            ]
            assert "Lead assignment" in last(
                worker
            ) and "Worker checked sample" in last(worker)
            assert "Worker report" in last(
                lead
            ) and "Coordinator received sample result" in last(lead)
            for target in (lead, worker):
                board = thread("send", target, "TEAM BOARD", "--wait")["reply"]
                assert "Project board" in board and all("@" + t[:8] in board for t in targets), board
                if review:
                    assert "Latest review" in board and "completed" in board, board
            print("Stock T3 rendered the project board for both threads")
            if os.environ.get("TEST_ADD") == "1":
                leadfile = next((home/".t3-cloud/teams").glob("*/lead"))
                before = leadfile.read_bytes()
                initial = {row["threadId"] for row in thread("list", "--project", folder)}
                with (home / "extend.log").open("w") as extra:
                    more = subprocess.Popen(
                        ["python3", "-u", "coordinate.py", folder, "--add-worker", "codex-cloud", "--minutes", "2", "--peer-messages", "--limit", "2"],
                        stdout=extra, cwd=root, env=env)
                    try:
                        for _ in range(500):
                            if "Ready for new assignments" in (home / "extend.log").read_text():
                                break
                            assert more.poll() is None
                            time.sleep(0.2)
                        else:
                            raise TimeoutError("Worker did not join")
                        assert leadfile.read_bytes() == before
                        after = {row["threadId"] for row in thread("list", "--project", folder)}
                        assert initial < after and len(after - initial) == 1
                        joined = thread("send", lead, "TEAM BOARD", "--wait")["reply"]
                        assert joined.count("| On |") == len(targets) + 2, joined
                        if review:
                            assert saved["reviewer"] not in (home / "extend.log").read_text()
                        recipient = next(line.split()[-1] for line in status.splitlines()
                                         if line.startswith("Worker claude-cloud "))
                        sender = next(iter(after - initial))
                        assert "T3_ASK" in thread("send", sender, "ASK-SAMPLE " + recipient, "--wait")["reply"]
                        assert more.wait(timeout=100) == 0
                        assert "Peer reply received" in last(sender)
                        inbox = thread("send", sender, "TEAM INBOX", "--wait")["reply"]
                        assert "SAMPLE-QUESTION" in inbox and "SAMPLE-RESPONSE" in inbox
                        assert inbox.count("completed") >= 2, inbox
                        log_text = (home / "extend.log").read_text()
                        assert log_text.count("Completed question") == log_text.count("Completed answer") == 1
                        print("Two-turn worker question and answer passed")
                        print("Added one worker and preserved coordinator and earlier threads")
                    finally:
                        if more.poll() is None:
                            more.send_signal(signal.SIGINT)
                        more.wait(timeout=15)
            print("Real T3 assignment and automatic return passed", flush=True)
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)


if __name__ == "__main__":

    signal.alarm(490)
    os.environ["TEST_CODEX"] = "1"
    os.environ["TEST_AUTO"] = sys.argv[1] if len(sys.argv) > 1 else "claude-cloud"
    from workspace_ui import main

    main()
