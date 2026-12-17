"""Stock T3 workflow test with an isolated server and synthetic providers."""
import json
from pathlib import Path
import os
import subprocess
import time


def install_probe(home, env):
    # This unrestricted test message lives only in the disposable T3 profile.
    directory = home / "probe"
    directory.mkdir()
    env["T3CODE_WORKFLOWS"] = str(directory)
    (directory / "probe.mjs").write_text("""
T3.workflow("queued", {
  version: 1, resumeAfter: [], payload: Schema.Struct({threadId: Schema.String}),
}, input => Effect.gen(function* () {
  const reply = yield* T3.agent("peer", {
    thread: {threadId: input.threadId}, brief: "CHECK-7",
  });
  return {reply: reply.value};
}));
""")


def exercise(home, env, root, restart):
    cli = dict(env, T3CODE_HOME=str(home / ".t3-cloud/t3-live-default"))

    def call(*args):
        return subprocess.check_output(args, cwd=root, env=cli, text=True,
                                       timeout=20, stderr=subprocess.PIPE)

    def wf(*args):
        return json.loads(call("t3", "workflow", *args, "--json"))

    def wait(run, status, detail="review"):
        for _ in range(80):
            data = wf("show", run)
            if data["run"]["status"] == status and (status != "waiting" or data["run"]["detail"] == detail):
                return data
            assert data["run"]["status"] not in ("failed", "paused"), data["run"]["detail"]
            time.sleep(.4)
        raise AssertionError(data["run"]["status"])

    call("python3", "projects.py", "sample")
    project = str(next(home.glob(".t3-cloud/samples/*/Example")))
    call("t3", "project", "add", project)
    if env.get("T3CODE_WORKFLOWS") == str(home / "probe"):
        thread = json.loads(call("t3", "thread", "start", project, "Choose color",
                                 "--provider", "claude-cloud", "--model", "default",
                                 "--json"))["threadId"]

        def pending_count():
            data = json.loads(call("t3", "thread", "show", thread, "--json"))
            return data["thread"]["pendingRequestCount"]

        for _ in range(30):
            if pending_count() == 1:
                break
            time.sleep(.5)
        assert pending_count() == 1
        run = wf("start", "queued", "--key", "gate", "--input",
                 json.dumps(dict(threadId=thread)))["run"]["runId"]
        for _ in range(30):
            if wf("show", run)["run"]["detail"] == "agent peer":
                break
            time.sleep(.5)
        else:
            raise AssertionError("Missing peer turn")
        time.sleep(2)
        assert pending_count() == 1
        call("t3", "thread", "send", thread, "Gold", "--json")
        assert "CHECK-7 Gold" in wait(run, "completed")["run"]["result"]["reply"]
        print("Queued peer preserved the pending question and saw the user's answer")
        return

    if os.environ.get("TEST_TEAM"):
        payload = json.dumps(dict(project=project, lead="claude-cloud", workers=["codex-cloud"]))

        def launch_team(key):
            if os.environ.get("TEST_INSTALLED"):
                return json.loads(call(home/".local/bin/t3-cloud", "launch", "Example",
                                       "--key", key))["run"]["runId"]
            return wf("start", "cloud-team", "--key", key, "--input", payload)["run"]["runId"]

        def blocked(run):
            for _ in range(35):
                data = wf("show", run)
                assert not any(step["kind"] == "agent" for step in data["steps"])
                if data["run"]["status"] in ("paused", "failed"):
                    return
                time.sleep(.25)
            raise AssertionError("Missing launch guard")

        registration = next(home.glob(".t3-cloud/projects/*.json"))
        original = registration.read_text()
        if os.environ.get("TEST_INSTALLED"):
            src = Path(project).parent / "client"
            result = subprocess.check_output([home/".local/bin/t3-cloud", "new", "Guided", "--launch"],
                env=cli, cwd=root, text=True, input=f"client={src}\n\n\nresearch\ny\nyes\n", timeout=45)
            key = next(line.split()[-1] for line in result.splitlines() if "--key team-" in line)
            guided = json.loads(call(home/".local/bin/t3-cloud", "launch", "Guided", "--key", key))["run"]["runId"]
            wait(guided, "waiting", "launch")
            call("t3","workflow","signal",'{"choice":"Stop"}',"--run",guided,"--wait","launch","--id","stop")
            assert wait(guided,"completed")["run"]["result"]["members"] == []
            print("Guided onboarding reached native T3 approval. Stop launched no providers.", flush=True)
        run = launch_team("changed")
        wait(run, "waiting", "launch")
        registration.write_text(json.dumps(dict(json.loads(original), readonly=True)))
        call("t3", "workflow", "signal", '{"choice":"Start"}', "--run", run,
             "--wait", "launch", "--id", "changed")
        blocked(run)
        registration.write_text(original)
        print("Changed registration stopped before provider launch", flush=True)
        for choice in ("Stop", "Start"):
            run = launch_team(choice)
            pending = wait(run, "waiting", "launch")
            assert not any(step["kind"] == "agent" for step in pending["steps"])
            call("t3", "workflow", "signal", json.dumps(dict(choice=choice)),
                 "--run", run, "--wait", "launch", "--id", choice)
            result = wait(run, "completed")["run"]["result"]
            if choice == "Stop":
                assert result == dict(status="stopped", members=[])
                assert not list(home.glob(".t3-cloud/runs/*/state.json"))
                print("Stop launched no providers", flush=True)
        assert result["status"] == "ready" and result["delivery"] == "off"
        lead, worker = result["members"]
        assert launch_team("Start") == run
        board = next(home.glob(".t3-cloud/teams/*/lead")).parent
        assert json.loads((board / "lead").read_text()) == lead["id"]
        assert not (board / "active").exists()
        blocked(launch_team("replacement"))
        assert json.loads((board / "lead").read_text()) == lead["id"]
        print("Native roster registered, replacement blocked, delivery off", flush=True)
        with (home / "dispatch.log").open("w") as log:
            proc = subprocess.Popen(["python3", "-u", "coordinate.py", project,
                                     "--native-queue", "--limit", "2"],
                                    cwd=root, env=cli, stdout=log)
            try:
                for _ in range(120):
                    if "Ready for new assignments" in (home / "dispatch.log").read_text():
                        break
                    assert proc.poll() is None
                    time.sleep(.25)
                else:
                    raise AssertionError("Dispatcher did not attach")
                active = json.loads((board / "active").read_text())
                assert set(active["members"]) == {lead["id"], worker["id"]}
                call("t3", "thread", "send", lead["threadId"],
                     "DELEGATE-SAMPLE " + worker["id"], "--wait", "--json")
                assert proc.wait(timeout=90) == 0
                replies = json.loads(call("t3", "thread", "show", lead["threadId"], "--json"))
                assert "Coordinator received sample result" in replies["messages"][-1]["text"]
                print("Interactive team attached and returned a report", flush=True)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=8)
        return

    payload = json.dumps(dict(project=project, client="WORKSPACE-EDIT",
                              service="SECOND-CHECKPOINT", pauseBeforeReview=True))

    def launch(key):
        return wf("start", "cloud-pair", "--key", key, "--input", payload)["run"]["runId"]

    for choice in ("Review", "Stop"):
        run = launch(choice)
        pending = wait(run, "waiting")
        assert pending["run"]["detail"] == "review"
        steps = {s["name"]: s for s in pending["steps"]}
        workers = [steps[label] for label in ("Client", "Service")]
        assert max(w["startedAt"] for w in workers) < min(w["endedAt"] for w in workers)
        for w in workers:
            assert steps["Save " + w["name"]]["threadId"] == w["threadId"]
        if choice == "Review":
            restart()
            for _ in range(50):
                try:
                    if any(q["runId"] == run for q in wf("questions")):
                        break
                except subprocess.CalledProcessError:
                    pass
                time.sleep(.3)
            else:
                raise AssertionError("Missing question after restart")
            assert launch(choice) == run
        call("t3", "workflow", "signal", json.dumps(dict(choice=choice)),
             "--run", run, "--wait", "review", "--id", choice)
        done = wait(run, "completed")
        result = done["run"]["result"]
        assert len(set(result["checkpoints"])) == 2
        for w in workers:
            assert result[w["name"].lower()] == w["threadId"]
        assert all(s["attempts"] == 1 for s in done["steps"] if s["kind"] == "agent")
        reviews = [s for s in done["steps"] if s["name"] == "Combined review"]
        if choice == "Stop":
            assert not reviews and result["review"] == "skipped"
        else:
            assert len(reviews) == 1 and "Verified native review" in reviews[0]["result"]
            assert result["review"] == reviews[0]["threadId"]
        print(choice, "passed", flush=True)
