// T3 owns the terminal. Only the configured CLI handles OAuth and credentials.
import { spawnSync } from "node:child_process";
import { homedir } from "node:os";

const commands = {
  codex: { login: ["login"], status: ["login", "status"], name: "ChatGPT" },
  claude: { login: ["auth", "login", "--claudeai"], status: ["auth", "status", "--json"], name: "Claude" },
};

export function providerAuth(provider, executable, login) {
  const command = commands[provider];
  const cwd = homedir();
  function status() {
    const result = spawnSync(executable, command.status, {
      cwd, encoding: "utf8", timeout: 8000, maxBuffer: 65536, stdio: ["ignore", "pipe", "pipe"],
    });
    if (result.error || result.signal) return "unknown";
    if (provider === "claude") {
      try {
        const data = JSON.parse(result.stdout);
        if (data.loggedIn === false) return "required";
        if (data.loggedIn === true && result.status === 0)
          return data.authMethod === "claude.ai" ? "ok" : "required";
      } catch {}
    } else {
      const text = result.stdout + "\n" + result.stderr;
      if (result.status === 0 && /logged in using ChatGPT/i.test(text)) return "ok";
      if (/not logged in|logged in using an API key/i.test(text)) return "required";
    }
    return "unknown";
  }

  if (login) {
    if (!process.stdin.isTTY || !process.stdout.isTTY) {
      console.error("Open Sign in from T3 provider settings or use the official CLI in a terminal.");
      process.exit(1);
    }
    const child = spawnSync(executable, command.login, { cwd, stdio: "inherit" });
    if (child.status !== 0 || status() !== "ok") {
      console.error("Subscription sign-in unconfirmed. Check the CLI and refresh T3.");
      process.exit(1);
    }
    process.exit(0);
  }

  let terminal = false;
  return {
    methods(params) {
      terminal = params.clientCapabilities?.auth?.terminal === true;
      return terminal ? [{
        type: "terminal", id: provider + "-login", name: command.name,
        args: ["--t3-login"],
      }] : [];
    },
    check(fail) {
      if (!terminal) return;
      const state = status();
      if (state === "required") fail("Sign in with " + command.name + " in provider settings.", -32000);
      if (state === "unknown") fail("Unable to check the CLI login. Check its version and refresh.", -32603);
    },
  };
}
