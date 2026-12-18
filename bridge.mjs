#!/usr/bin/env node
// ACP v1 over stdio. Only the official CLI knows how to authenticate.
import { providerAuth } from "./provider-auth.mjs";
import { fileURLToPath } from "node:url";
import { spawn, spawnSync } from "node:child_process";
import { prepare } from "./codex-project.mjs";
import { desktopCommand, context, command, deliver, takeWake, wakeLabel } from "./team.mjs";
import { createHash, randomUUID } from "node:crypto";
import { createInterface } from "node:readline";
import { homedir } from "node:os";
import { join, isAbsolute } from "node:path";
import {
  mkdirSync,
  readFileSync,
  writeFileSync,
  renameSync,
  realpathSync,
} from "node:fs";
import { parseArgs } from "node:util";

const { values: opts } = parseArgs({
  options: {
    codex: { type: "string", default: "codex" },
    env: { type: "string" },
    "t3-login": { type: "boolean" },
    check: { type: "boolean" },
    version: { type: "boolean" },
  },
});
if (opts.version) {
  console.log("0.1.0");
  process.exit(0);
}
if (opts.codex !== "codex" && !isAbsolute(opts.codex))
  throw Error("Use an absolute path for --codex");
if (opts.env !== undefined && !/^[a-zA-Z0-9_.][a-zA-Z0-9_.:-]*$/.test(opts.env))
  throw Error("Invalid environment ID");
const auth = providerAuth("codex", opts.codex, opts["t3-login"]);
const home = homedir();
const store = join(home, ".codex-cloud-acp");
const uuid = /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i;
const sessions = new Map();
const jobs = new Map();
function check() {
  const result = spawnSync(opts.codex, ["exec", "--help"], {
    encoding: "utf8",
    timeout: 10000,
    cwd: home,
  });
  if (
    result.status !== 0 ||
    !["--cloud", "--json", ...(opts.env ? ["--env"] : [])].every((flag) =>
      result.stdout.includes(flag),
    )
  )
    throw Error(
      "Codex Cloud flags unavailable. Check your executable path and update Codex. No fallback.",
    );
}
if (opts.check) {
  check();
  console.log(
    "Codex CLI supports required flags. No sign-in or cloud call tested.",
  );
  process.exit(0);
}
function save(id, state) {
  mkdirSync(store, { recursive: true, mode: 0o700 });
  const tmp = join(store, randomUUID() + ".tmp");
  writeFileSync(tmp, JSON.stringify(state), { flag: "wx", mode: 0o600 });
  renameSync(tmp, join(store, id + ".json"));
}
function send(value) {
  process.stdout.write(JSON.stringify({ jsonrpc: "2.0", ...value }) + "\n");
}
function say(sessionId, text) {
  send({
    method: "session/update",
    params: {
      sessionId,
      update: {
        sessionUpdate: "agent_message_chunk",
        content: { type: "text", text: text + "\n\n" },
      },
    },
  });
}
// ACP renders the activity in the tool timeline. CLI commands, file paths,
// arguments and tool output may contain credentials and stay out of the UI.
const toolKinds = new Map([
  ["command_execution", ["Run cloud command", "execute"]],
  ["file_change", ["Edit cloud files", "edit"]],
  ["mcp_tool_call", ["Call cloud connector", "other"]],
  ["web_search", ["Search the web", "search"]],
]);
function reportTool(sessionId, tools, item, finished) {
  const label = toolKinds.get(item?.type);
  if (!label || typeof item.id !== "string" || !item.id) return;
  const previous = tools.get(item.id);
  if (previous?.finished || (previous && !finished)) return;
  const toolCallId = previous?.toolCallId ?? randomUUID();
  tools.set(item.id, { toolCallId, finished });
  const failed =
    ["failed", "declined", "cancelled"].includes(item.status) ||
    (typeof item.exit_code === "number" && item.exit_code !== 0) ||
    !!item.error || item.result?.isError === true;
  send({
    method: "session/update",
    params: {
      sessionId,
      update: {
        sessionUpdate: previous ? "tool_call_update" : "tool_call",
        toolCallId,
        title: label[0],
        kind: label[1],
        status: !finished ? "in_progress" : failed ? "failed" : "completed",
      },
    },
  });
}
function fail(message, code = -32000) {
  throw Object.assign(new Error(message), { rpcCode: code });
}
const models = {
  currentModelId: "default",
  availableModels: [{ modelId: "default", name: "Codex Cloud · default" }],
};
async function prompt(id, state, parts) {
  if (jobs.has(id)) fail("Turn already active.");
  if (!Array.isArray(parts) || parts.some((p) => p.type !== "text"))
    fail("Only text prompts are supported.", -32602);
  const message = parts.map((p) => p.text).join("\n");
  if (!message.trim()) fail("Empty prompt.", -32602);
  if (message.trim() === "/cloud-id") {
    say(id, state.thread || "No remote ID yet.");
    return { stopReason: "end_turn" };
  }
  if (state.pending)
    fail(
      "Previous launch has no confirmed ID. Check Codex before starting another thread.",
    );
  const local = desktopCommand(state.cwd, message) || command(state.team, id, message);
  if (local) {
    say(id, local);
    return { stopReason: "end_turn" };
  }
  const digest = createHash("sha256").update(message).digest("hex");
  if (state.unconfirmed === digest)
    fail("This prompt previously lost confirmation. Check Codex Cloud before sending a new instruction. Nothing resent.");
  const wake = takeWake(state.team, id, message, fail);
  check();
  const job = { child: null, cancelled: false };
  jobs.set(id, job);
  try {
    let project,
      outbound = message,
      final = "";
    try {
      project = await prepare(id, state, message, job, fail, wake);
      if (project) {
        state.team = project.setup.team;
        outbound =
          project.instruction +
          "\n" +
          context(state.team, id, "Codex", wake) +
          "\n" +
          message +
          "\n\nProject transfer reminder: Even for a reply-only follow-up, run this turn's begin before work and finish before replying. If setup fails, stop and report the error without credentials.";
        say(id, "Project " + id + " · " + project.setup.mode);
        if (wake) say(id, wakeLabel(wake));
      }
    } catch (err) {
      if (job.cancelled) return { stopReason: "cancelled" };
      if (err.rpcCode) throw err;
      fail(
        "Project preparation failed. Check the project, relay, snapshot size and research mode. Nothing dispatched to Codex.",
      );
    }
    if (job.cancelled) return { stopReason: "cancelled" };
    // Stock T3 project folders can be empty. Use a private, empty Git
    // checkout for the CLI's working directory, never the user's source.
    let cwd = state.cwd;
    const env = { ...process.env };
    if (project) {
      cwd = join(home, ".t3-cloud", "runs", id, "codex-launch");
      for (const key of Object.keys(env))
        if (key.startsWith("GIT_")) delete env[key];
      const init = spawnSync("git", ["init", "--template=", "-q", cwd], {
        env,
        cwd: home,
        timeout: 10000,
      });
      if (init.status !== 0)
        fail("Cannot initialize the private Codex launch directory.");
    }
    const original = state.thread;
    const args = [
      "exec",
      "--cloud",
      "--json",
      ...(original
        ? ["resume", original]
        : opts.env
          ? ["--env", opts.env]
          : []),
      "-",
    ];
    if (!original) state.pending = true;
    state.unconfirmed = digest;
    save(id, state);
    const child = spawn(opts.codex, args, {
      cwd,
      env,
      stdio: ["pipe", "pipe", "pipe"],
    });
    job.child = child;
    let done = false,
      started = false,
      error = "",
      stderr = "",
      timer;
    const hint = () =>
      state.thread
        ? "Run `codex resume --cloud " +
          state.thread +
          "` in a terminal to check or answer."
        : "Check Codex Cloud before retrying.";
    const closed = new Promise((resolve) => {
      child.once("error", () => {
        error = "Cannot start Codex CLI.";
      });
      child.once("close", resolve);
    });
    child.stderr.setEncoding("utf8");
    child.stderr.on("data", (s) => {
      stderr = (stderr + s).slice(-4096);
    });
    child.stdin.on("error", () => {});
    child.stdin.end(outbound + "\n");
    const tools = new Map();
    const lines = createInterface({ input: child.stdout, crlfDelay: Infinity });
    try {
      for await (const line of lines) {
        if (job.cancelled || !line.trim()) continue;
        const ev = JSON.parse(line);
        const item = ev.item;
        if (ev.type === "thread.started") {
          if (
            !uuid.test(ev.thread_id) ||
            (state.thread && state.thread !== ev.thread_id)
          )
            throw Error("ID mismatch");
          started = true;
          if (!state.thread) {
            state.thread = ev.thread_id;
            state.pending = false;
            save(id, state);
          }
        } else if (
          ev.type === "item.completed" &&
          item?.type === "agent_message"
        ) {
          clearTimeout(timer);
          const output = project ? project.redact(item.text) : item.text;
          say(id, output);
          if (item.phase === "final_answer") final = output;
          if (item.phase === "final_answer")
            timer = setTimeout(
              () =>
                say(id, "**Turn still open.** Input may be needed. " + hint()),
              6000,
            );
        } else if (ev.type === "item.started" || ev.type === "item.completed") {
          // A subsequent tool call means the earlier text was not terminal.
          if (ev.type === "item.started") final = "";
          reportTool(id, tools, item, ev.type === "item.completed");
        } else if (ev.type === "turn.completed") {
          done = true;
          clearTimeout(timer);
        } else if (
          ev.type === "turn.failed" ||
          (ev.type === "error" && !ev.will_retry)
        ) {
          // Match known diagnostics, but never echo raw errors containing
          // prompts or project configuration.
          const reason = ev.message ?? ev.error?.message;
          if (typeof reason === "string") stderr = (stderr + "\n" + reason).slice(-4096);
          error = "Codex reported a failure.";
        }
      }
    } catch {
      error =
        "Invalid Cloud stream, unexpected thread ID or state write failure.";
      child.kill();
    } finally {
      clearTimeout(timer);
    }
    const code = await closed;

    if (job.cancelled) return { stopReason: "cancelled" };
    // Recover only a lost terminal event. Never retry a provider invocation.
    const interrupted = code !== 0 || !done;
    const recover = interrupted && project && started && final.trim() && !error &&
      !/waiting for approval or user input|active turn|RpcStatus.*code:\s*16\b/i.test(stderr);
    if (!recover && (error || interrupted || !started)) {
      if (/sign in|login required|not logged in|RpcStatus\s*\{\s*code:\s*16\b/i.test(stderr))
        error = "Sign in with ChatGPT using codex login.";
      else if (/waiting for approval or user input/i.test(stderr))
        error = "Codex needs input or approval in an interactive client.";
      else if (/not inside a trusted directory/i.test(stderr))
        error = "Codex requires a Git working directory.";
      else if (/missing ChatGPT account ID/i.test(stderr))
        error =
          "Codex is missing a ChatGPT account ID. Check the selected login profile.";
      else if (/active turn/i.test(stderr))
        error = "Remote turn already active.";
      fail(
        (error || "Cloud stream ended without confirmed completion.") +
          " " +
          hint(),
      );
    }
    if (project) {
      let status;
      try {
        status = await project.finish(() => job.cancelled);
      } catch {
        if (job.cancelled) return { stopReason: "cancelled" };
        if (recover) fail("Stream lost and project return unconfirmed. Nothing resent. " + hint());
        fail(
          "Codex finished without a verified project return. Check setup, relay access and capture in Codex. No review available.",
        );
      }
      if (job.cancelled) return { stopReason: "cancelled" };
      if (recover) say(id, "Stream interrupted. Recovered the final response and verified project return without resending.");
      say(id, status);
      const sent = deliver(state.team, id, final, wake);
      if (sent) say(id, sent);
    }
    delete state.unconfirmed;
    save(id, state);
    return { stopReason: "end_turn" };
  } finally {
    jobs.delete(id);
  }
}
async function dispatch(method, p) {
  const id = p.sessionId;
  switch (method) {
    case "initialize":
      return {
        protocolVersion: 1,
        agentInfo: { name: "codex-cloud-acp", version: "0.1.0" },
        agentCapabilities: { sessionCapabilities: { resume: {} } },
        authMethods: opts.codex === fileURLToPath(new URL("./simulator.mjs", import.meta.url)) ? [] : auth.methods(p),
      };
    case "session/new": {
      auth.check(fail);
      const sessionId = randomUUID();
      sessions.set(sessionId, {
        cwd: realpathSync(p.cwd),
        env: opts.env ?? null,
        thread: null,
      });
      return { sessionId, models };
    }
    case "session/resume": {
      if (!uuid.test(id)) fail("Invalid session ID.", -32602);
      let state = sessions.get(id);
      if (!state) {
        try {
          state = JSON.parse(readFileSync(join(store, id + ".json"), "utf8"));
        } catch {
          fail("Missing cloud mapping. Refusing to start another session.");
        }
      }
      if (
        state.cwd !== realpathSync(p.cwd) ||
        state.env !== (opts.env ?? null) ||
        !uuid.test(state.thread)
      )
        fail(
          "Cannot safely resume this session in this project or environment.",
        );
      sessions.set(id, state);
      return { models };
    }
    case "session/set_model":
      if (p.modelId !== "default")
        fail("Only the cloud default model is available.");
      return {};
    case "session/prompt":
      if (!sessions.has(id)) fail("Unknown session.");
      return prompt(id, sessions.get(id), p.prompt);
    case "session/cancel": {
      const job = jobs.get(id);
      if (job) {
        job.cancelled = true;
        job.child?.kill();
        say(
          id,
          "Stopped the local connection. Remote cancellation is unconfirmed.",
        );
      }
      return {};
    }
    default:
      fail("Unsupported method.", -32601);
  }
}
const input = createInterface({ input: process.stdin, crlfDelay: Infinity });
input.on("line", async (line) => {
  let req;
  try {
    req = JSON.parse(line);
  } catch {
    send({ id: null, error: { code: -32700, message: "Invalid JSON" } });
    return;
  }
  if (!req?.method) return;
  try {
    const result = await dispatch(req.method, req.params || {});
    if (req.id !== undefined) send({ id: req.id, result });
  } catch (e) {
    if (req.id !== undefined)
      send({
        id: req.id,
        error: {
          code: e.rpcCode ?? -32000,
          message:
            e.rpcCode || e.message.startsWith("Codex Cloud flags")
              ? e.message
              : "Unable to access provider or session state.",
        },
      });
  }
});
function stop() {
  for (const job of jobs.values()) job.child?.kill();
  process.exit(0);
}
input.on("close", stop);
process.on("SIGTERM", stop);
process.on("SIGINT", stop);
