"""Synthetic test of normal T3 startup and managed routing."""
import json
import subprocess
import time


def exercise(home, env, root, server):
    def call(*args):
        return subprocess.check_output(args, cwd=root, env=env, text=True, timeout=45)

    def wf(*args):
        return json.loads(call("t3", "workflow", *args, "--json"))["run"]

    def wait(run, status):
        for _ in range(45):
            data = wf("show", run)
            if data["status"] == status:
                return data
            assert data["status"] not in ("failed", "paused"), data
            time.sleep(.4)
        raise AssertionError(data)

    def approve(run, detail, choice):
        assert wait(run, "waiting")["detail"] == detail
        call("t3", "workflow", "signal", json.dumps(dict(choice=choice)),
             "--run", run, "--wait", detail, "--id", run + choice)

    call("python3", "projects.py", "sample")
    project = str(next(home.glob(".t3-cloud/samples/*/Example")))
    call("t3", "project", "add", project)
    reply = call("t3", "thread", "start", project, "TEAM START",
                 "--provider", "claude-cloud", "--model", "default", "--wait", "--json")
    assert "Check cloud-team" in reply
    run = reply.split("Run ")[1].split(". ")[0]
    approve(run, "launch", "Start")
    lead, worker = wait(run,"completed")["result"]["members"]
    board = next(home.glob(".t3-cloud/teams/*/lead")).parent
    print("Team ready",flush=True)
    def send(text):
        return call("t3", "thread", "send", lead["threadId"], text, "--wait", "--json")

    def route():
        reply = send("TEAM ROUTE")
        run = reply.split("Run ")[1].split(". ")[0]
        approve(run, "routing", "Enable")
        for _ in range(200):
            if (board/"active").exists():
                return run
            time.sleep(.25)
        raise AssertionError(wf("show",run))

    run = route()
    print("Routing ready",flush=True)
    send("DELEGATE-SAMPLE " + worker["id"])
    for _ in range(45):
        if "Coordinator received sample result" in call("t3","thread","show",lead["threadId"],"--json"):
            break
        time.sleep(1)
    else:
        raise AssertionError("Missing worker result")
    send("TEAM STOP")
    wait(run,"completed")
    assert not (board/"active").exists()
    print("Delivery and stop passed",flush=True)
    run = route()
    call("t3","workflow","cancel",run)
    time.sleep(12)
    assert not (board/"active").exists()
    print("Cancellation passed",flush=True)
    route()
    server.terminate()
    server.wait(timeout=30)
    for _ in range(80):
        if not (board/"active").exists():
            break
        time.sleep(.25)
    assert not (board/"active").exists()
    print("Server shutdown passed",flush=True)
    call("python3","t3-cloud","desktop","remove")
    print("Stock profile removal passed",flush=True)
