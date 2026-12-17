"""Run with python3 test/ui.py from the trial root. Requires Linux, T3 0.1.16
on PATH, Chromium, Python Playwright and the normal trial prerequisites.
Uses only fake provider commands, temporary storage and loopback. No cloud keys.
"""
import os, re, shutil, signal, socket, subprocess, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]

def run(browser, url):
    p = browser.new_page(viewport={"width":1280,"height":850})
    p.set_default_timeout(25000)
    p.goto(url)
    def click(text):
        p.get_by_text(text, exact=True).last.click()
    def wait(text):
        p.get_by_text(text, exact=True).last.wait_for()
    def send(text):
        p.locator('[contenteditable=true]').last.click()
        p.keyboard.insert_text(text)
        p.keyboard.press('Enter')
    def choose(text):
        wait("Choose an option above")
        click(text)
        p.get_by_text("Choose an option above", exact=True).wait_for(state="hidden")
    click("Start")
    wait("Codex Cloud · default")
    send("smoke")
    p.get_by_text(re.compile("SIMULATED start .* smoke")).last.wait_for()
    wait("Done")
    assert "SENSITIVE_TEST" not in p.locator("body").inner_text()
    print("Codex response passed",flush=True)
    p.get_by_role("button",name="New thread",exact=True).click()
    click("Codex Cloud · default")
    p.get_by_role("button",name="Claude Cloud",exact=True).click()
    p.get_by_role("option",name=re.compile("Claude Cloud")).first.click()
    p.keyboard.press("Escape")
    send("Choose a color")
    choose("Gold")
    wait("Done")
    send("CHECK-7")
    wait("CHECK-7 Gold")
    wait("Done")
    print("Claude single-click choice and follow-up passed",flush=True)
    send("BUNDLE-SMOKE")
    wait("BUNDLE a0eef095c4d7")
    wait("Done")
    print("Three bundle checkouts and isolated writes passed",flush=True)
    send("PERMISSION-PROBE")
    choose("Deny")
    wait("Cloud hook verified the deny decision.")
    choose("Allow once")
    wait("Claude reported that approval is still required.")
    choose("Review in Claude")
    choose("Allow identical request this session")
    wait("PROBE deny allow native allow allow")
    print("Deny, allow, native handoff and exact repeat passed",flush=True)

def main():
    t3 = shutil.which("t3")
    assert t3 and shutil.which("chromium")
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port = sock.getsockname()[1]
        (home/"claude").symlink_to(root/"test/claude")
        # Use real ACP tool lifecycle events with a fake command. No command
        # output, raw command or opaque IDs should reach the conversation.
        simulator = (root/"simulator.mjs").read_text()
        simulated = """
const command = { type: "command_execution", id: "SENSITIVE_TEST", command: "SENSITIVE_TEST" };
emit({ type: "item.started", item: command });
emit({ type: "item.completed", item: { ...command, exit_code: 0 } });
"""
        assert "function reply(" in simulator
        fixture = home / "simulator.mjs"
        fixture.write_text(simulator.replace("function reply(", simulated + "function reply("))
        fixture.chmod(0o700)
        (home/"codex").symlink_to(fixture)
        (home/"t3").symlink_to(t3)
        env = dict(T3_SYNTHETIC_PROJECT="1",PATH=tmp+":"+os.environ["PATH"], HOME=tmp,
                   T3_EXISTING_ONLY="1",T3CODE_NO_BROWSER="1",NO_COLOR="1")
        processes = []
        def start(args):
            child=subprocess.Popen(args,env=env,cwd=root,stdin=subprocess.DEVNULL,
                stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            processes.append(child)
        try:
            with (home/"log").open("w") as log:
                start(["node","test/relay.mjs"])
                def until(pattern):
                    for _ in range(300):
                        match=re.search(pattern,(home/"log").read_text(errors="replace"))
                        if match: return match[0]
                        if any(c.poll() is not None for c in processes): break
                        time.sleep(.1)
                    raise RuntimeError("Local test startup failed")
                until("ready")
                script=(root/"start.sh").read_text().replace("--port 49838",f"--port {port}")
                start(["bash","-c",script,str(root/"start.sh"),"live"])
                url=until(r'(?<=pairingUrl: )http://127\.0\.0\.1:'+str(port)+r'/\S+')
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(executable_path=shutil.which("chromium"))
                    run(browser,url)
                    browser.close()
        finally:
            for child in reversed(processes):
                if child.poll() is None:
                    os.killpg(child.pid,signal.SIGTERM)
                    child.wait(timeout=8)

if __name__=="__main__":
    main()
