"""Run with python3 test/workspace_ui.py from the trial root. Requires Linux, T3 0.1.16
on PATH, Chromium, Python Playwright and the normal trial prerequisites.
Uses only fake provider commands, temporary storage and loopback. No cloud keys.
"""

import os
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]


def register(home):
    folder = home / "DemoGroup"
    args = ["python3", "projects.py", "init", folder, "--instructions", "rules:input"]
    if os.environ.get("TEST_CODEX"):
        args.extend(["--codex-relay", "--team"])
    for name in ("rules", "client", "service"):
        path = home / name
        path.mkdir()

        def git(*cmd):
            subprocess.run(
                [
                    "git",
                    "-c",
                    "core.hooksPath=/dev/null",
                    "-c",
                    "user.name=Example",
                    "-c",
                    "user.email=test@example.invalid",
                    *cmd,
                ],
                cwd=path,
                check=True,
                env=dict(HOME=str(home), PATH=os.environ["PATH"]),
            )

        git("init", "-qb", "main")
        (path / "input").write_text(
            "shared guidance" if name == "rules" else name + " data"
        )
        git("add", "input")
        git("commit", "-qm", "base")
        args += ["--repo", name + "=" + str(path)]
    subprocess.run(
        args, cwd=root, env=dict(HOME=str(home), PATH=os.environ["PATH"]), check=True
    )
    return folder


def run(browser, url, home):
    p = browser.new_page(viewport={"width": 1280, "height": 850})
    p.set_default_timeout(25000)
    p.goto(url)

    def click(text):
        p.get_by_text(text, exact=True).last.click()

    def wait(text):
        p.get_by_text(text, exact=True).last.wait_for()

    def send(text):
        p.locator("[contenteditable=true]").last.click()
        p.keyboard.insert_text(text)
        p.keyboard.press("Enter")

    def choose(text):
        wait("Choose an option above")
        click(text)
        p.get_by_text("Choose an option above", exact=True).wait_for(state="hidden")

    click("Start")
    wait("Codex Cloud · default")

    if os.environ.get("TEST_CODEX"):
        subprocess.run(
            ["python3", "projects.py", "sample"],
            cwd=root,
            env=dict(HOME=str(home), PATH=os.environ["PATH"]),
            check=True,
        )
        folder = next(home.glob(".t3-cloud/samples/*/Example"))
    else:
        folder = register(home)
    p.get_by_role("button", name="New thread", exact=True).click()
    p.get_by_role("combobox", name="No project").click()
    click("Add project")
    p.get_by_role("option", name=re.compile("Local folder")).click()
    p.get_by_role("combobox", name=re.compile("Enter path")).fill(str(folder))
    p.keyboard.press("Enter")
    p.get_by_role("dialog", name="Command palette").wait_for(state="hidden")

    def select_claude():
        if p.get_by_role("button", name="Codex Cloud · default").is_visible():
            click("Codex Cloud · default")
            p.get_by_role("button", name="Claude Cloud", exact=True).click()
            p.get_by_role("option", name=re.compile("Claude Cloud")).first.click()
            p.keyboard.press("Escape")

    if os.environ.get("TEST_CODEX"):
        send("WORKSPACE-EDIT")
        p.get_by_text(re.compile("Cross-repo result ready")).last.wait_for()
        p.get_by_text(re.compile("python3 projects.py review")).last.wait_for()
        wait("Done")
        send("TEAM")
        p.get_by_text(re.compile("This thread")).last.wait_for()
        for cmd, pattern in [
            ("TEAM HELP", "Project commands"),
            ("TEAM STATUS", "Imported checkpoints"),
            ("TEAM CHANGES", "Proposed changes · last capture"),
            ("TEAM BOARD", "Project board"),
            ("TEAM SEND all Sample board update", "Project note saved for all"),
            ("TEAM INBOX", "Recent team messages"),
            ("TEAM RECOVER", "No recorded conflicts"),
            ("TEAM SHARE", "TEAM IMPORT [a-f0-9]{64}"),
            ("TEAM CHECKPOINTS", "TEAM IMPORT [a-f0-9]{64}"),
            ("TEAM HISTORY", "No recent deliveries"),
        ]:
            wait("Done")
            send(cmd)
            p.get_by_text(re.compile(pattern)).last.wait_for()
            if cmd == "TEAM BOARD":
                table = p.locator("table").filter(has_text="Last delivery").last
                table.wait_for()
                assert "Editable" in table.inner_text() and "Codex" in table.inner_text()
        assert p.get_by_text(re.compile("TEAM IMPORT [a-f0-9]{64}")).count() >= 2
        print(
            "Codex project picker, encrypted transfer, review and team board passed",
            flush=True,
        )
        wait("Done")
        key = next(home.glob(".t3-cloud/teams/*/checkpoints/*.json")).stem
        p.get_by_role("button", name="New thread", exact=True).click()
        palette = p.get_by_role("dialog", name="Command palette")
        p.wait_for_timeout(550)
        if palette.is_visible():
            palette.get_by_text("Example", exact=True).first.click()
            palette.wait_for(state="hidden")
        if p.get_by_role("combobox", name="No project").is_visible():
            p.get_by_role("combobox", name="No project").click()
            p.get_by_role("option", name=re.compile("Example")).first.click()
        select_claude()
        send("RESEARCH TEAM IMPORT " + key + "\nUI-HANDOFF")
        p.get_by_text(re.compile("Verified unpublished changes")).last.wait_for()
        p.get_by_text(re.compile("Checkouts clean")).last.wait_for()
        wait("Done")
        send("TEAM CHANGES")
        p.get_by_text(re.compile("No proposed changes in the last capture")).last.wait_for()
        print("Stock T3 Codex to Claude research handoff passed", flush=True)
        import json
        state = next(s for s in home.glob(".t3-cloud/runs/*/state.json")
                     if any(json.loads(s.read_text()).get("changes", {}).values()))
        local = dict(HOME=str(home), PATH=str(home)+":"+os.environ["PATH"])
        subprocess.run(["python3", "t3-cloud", "worktree", state.parent.name],
                       cwd=root, env=local, check=True)
        checkout = next(home.glob(".t3-cloud/worktrees/*/client"))
        assert subprocess.check_output(["git","diff","--cached","--name-only"],
                                       cwd=checkout, env=local).strip() == b"result"
        p.get_by_role("button", name="New thread", exact=True).click()
        p.wait_for_timeout(700)
        if not palette.is_visible():
            p.get_by_role("combobox", name=re.compile("^(No project|Example)$")).first.click()
        p.get_by_role("option", name=re.compile("^client ")).first.click()
        branch = subprocess.check_output(["git", "branch", "--show-current"],
                                         cwd=checkout, env=local, text=True).strip()
        p.get_by_role("combobox", name="Branch: " + branch, exact=True).first.wait_for()
        p.get_by_role("button", name="Git action options", exact=True).wait_for()
        p.get_by_role("button", name=re.compile("^Changes (?:Uncommitted|vs .+) [1-9]")).click()
        p.get_by_text("result",exact=True).last.wait_for()
        print("Stock T3 lists the linked worktree with its staged result", flush=True)
        return
    select_claude()
    if os.environ.get("TEST_RESEARCH"):
        send("RESEARCH inspect only")
        p.get_by_text(re.compile("Research only")).last.wait_for()
        p.get_by_text(re.compile("Checkouts clean")).last.wait_for()
        print("Research thread passed", flush=True)
    else:
        send("WORKSPACE-EDIT")
        wait("Workspace updated")
        p.get_by_text(re.compile("python3 projects.py review")).last.wait_for()
        wait("Done")
        print("Project picker and review passed", flush=True)


def auth_probe(browser, url, home):
    page = browser.new_page()
    page.set_default_timeout(18000)
    page.goto(url)
    page.get_by_text("Start", exact=True).last.click()
    page.wait_for_url(re.compile(r"^(?!.*?/pair).*"))
    page.goto(url.split("/pair")[0] + "/settings/providers")
    for name, label in [("codex", "Codex Cloud (live)"), ("claude", "Claude Cloud")]:
        marker = home / ("." + name + "-signed")
        page.get_by_role("button", name="Select " + label, exact=True).click()
        login = page.get_by_role("button", name="Sign in", exact=True)
        login.wait_for()
        assert not marker.exists()
        login.click()
        page.get_by_text("Signed in.", exact=True).first.wait_for()
        assert marker.exists()
        print(name, "signed in via stock T3 terminal", flush=True)


def main():
    workflow = os.environ.get("TEST_WORKFLOW") == "1" or bool(os.environ.get("TEST_PENDING") or os.environ.get("TEST_TEAM"))
    t3 = shutil.which("t3")
    assert t3 and shutil.which("chromium")
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        if os.environ.get("TEST_AUTH"):
            (home / ".auth-test").touch()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        for name, src in [
            ("claude", "test/claude"),
            (
                "codex",
                "test/codex" if workflow or os.environ.get("TEST_AUTH") or os.environ.get("TEST_CODEX") else "simulator.mjs",
            ),
        ]:
            (home / name).symlink_to(root / src)
            assert os.access(home / name, os.X_OK)
        (home / "t3").symlink_to(t3)
        env = dict(
            TEST_READY_NOTE=os.environ.get("TEST_PEER_CHECK", "0"),
            T3_SYNTHETIC_PROJECT="1",
            PATH=tmp + ":" + os.environ["PATH"],
            HOME=tmp,
            T3_EXISTING_ONLY="1",
            T3CODE_NO_BROWSER="1",
            NO_COLOR="1",
        )
        processes = []

        def start(args):
            child = subprocess.Popen(
                args,
                env=env,
                cwd=root,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            processes.append(child)
            return child

        try:
            with (home / "log").open("w") as log:
                start(["node", "test/relay.mjs"])

                def until(pattern):
                    for _ in range(300):
                        match = re.search(
                            pattern, (home / "log").read_text(errors="replace")
                        )
                        if match:
                            return match[0]
                        if any(c.poll() is not None for c in processes):
                            break
                        time.sleep(0.1)
                    raise RuntimeError("Local test startup failed")

                until("ready")
                script = (
                    (root / "start.sh")
                    .read_text()
                    .replace("--port 49838", f"--port {port}")
                )
                if os.environ.get("TEST_PENDING"):
                    from workflow import install_probe

                    install_probe(home, env)
                    script = script.replace("const settings={", "const settings={workflowsEnabled:true,")
                elif workflow or os.environ.get("TEST_QUEUE"):
                    env["T3_CLOUD_WORKFLOWS"] = "1"
                args = ["bash", "-c", script, str(root / "start.sh"), "live"]
                installed = os.environ.get("TEST_INSTALLED") == "1"
                if installed:
                    import zipfile

                    archive = home / "app.zip"
                    subprocess.run(["python3", "release.py", archive], env=env, cwd=root, check=True)
                    with zipfile.ZipFile(archive) as bundle:
                        bundle.extractall(home / "Downloads")
                    app = home / "Downloads/t3-cloud"
                    (app / "start.sh").write_text(script)
                    install = ["python3", app / "install.py"]
                    subprocess.run(install, env=env, cwd=home, check=True)
                    args = [home / ".local/bin/t3-cloud", "start"]
                if os.environ.get("TEST_DESKTOP"):
                    subprocess.run(["python3","t3-cloud","desktop","install"],env=env,cwd=root,check=True)
                    args = ["t3","--host","127.0.0.1","--port",str(port)]
                server = start([*install, "--start"] if installed and os.environ.get("TEST_TEAM") else args)
                url = until(
                    r"(?<=pairingUrl: )http://127\.0\.0\.1:" + str(port) + r"/\S+"
                )
                if installed:
                    subprocess.run([args[0], "doctor"], env=env, cwd=home, check=True)
                if os.environ.get("TEST_DESKTOP"):
                    from desktop_test import exercise
                    return exercise(home, env, root, server)
                if workflow:
                    from workflow import exercise

                    def restart():
                        os.killpg(server.pid, signal.SIGTERM)
                        server.wait(timeout=10)
                        processes.remove(server)
                        if installed:
                            (app / "README.md").write_text("Upgrade test")
                            subprocess.run(install, env=env, cwd=home, check=True)
                            subprocess.run([args[0], "doctor"], env=env, cwd=home, check=True)
                        start(args)

                    return exercise(home, env, root, restart)
                if os.environ.get("TEST_AUTO"):
                    from dispatch import exercise

                    return exercise(home, env, root)
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(
                        executable_path=shutil.which("chromium")
                    )
                    (auth_probe if os.environ.get("TEST_AUTH") else run)(browser, url, home)
                    browser.close()
        finally:
            for child in reversed(processes):
                if child.poll() is None:
                    os.killpg(child.pid, signal.SIGTERM)
                    child.wait(timeout=30)


if __name__ == "__main__":
    main()
