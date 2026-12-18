import { providerAuth } from "./provider-auth.mjs";
import { roomProof } from "./room-proof.mjs";
import {
  desktopCommand,
  importArgs,
  context,
  command,
  deliver,
  takeWake,
  stripToolPrefix,
  wakeLabel,
} from "./team.mjs";
import {
  keys,
  diagnostic,
  describeTrace,
  checkName,
  promptFor,
  repeatable,
  fingerprint,
  signed,
} from "./permissions.mjs";
import { parseProject, setupPrompt } from "./project.mjs";
import { spawn } from "node:child_process";
import { readFileSync, realpathSync } from "node:fs";
import { join, isAbsolute } from "node:path";
import { fileURLToPath } from "node:url";
import { homedir } from "node:os";
import { createHmac, randomUUID } from "node:crypto";
import { createInterface } from "node:readline";
import { random, post, pause, seal, open } from "./relay.mjs";
import { existsSync, mkdirSync, writeFileSync, renameSync } from "node:fs";
const cli = process.argv[2];
const auth = providerAuth("claude", cli, process.argv[3] === "--t3-login");
const root = join(homedir(), ".t3-cloud");
const store = join(root, "sessions");
const uuid = /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i;
const cloud = /^(?:session_|cse_)[a-zA-Z0-9_-]{12,}$/;
// The CLI and the authenticated cloud hook may label the same ID differently.
function sameSession(a, b) {
  return [a, b].every(v => typeof v === "string" && cloud.test(v)) &&
    a.slice(a.indexOf("_") + 1) === b.slice(b.indexOf("_") + 1);
}
const sessions = new Map(),
  jobs = new Map(),
  forms = new Map();
const opts = { env: null };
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
function fail(message, code = -32000) {
  throw Object.assign(new Error(message), { rpcCode: code });
}
const models = {
  currentModelId: "default",
  availableModels: [{ modelId: "default", name: "Claude Cloud · default" }],
};
function run(job, bin, args, input, timeout) {
  return new Promise((resolve, reject) => {
    const p = (job.child = spawn(bin, args, {
      stdio: ["pipe", "pipe", "pipe"],
      cwd: homedir(),
      timeout,
    }));
    let stdout = "";
    p.stdout.setEncoding("utf8");
    p.stdout.on("data", (s) => {
      stdout = (stdout + s).slice(-128000);
    });
    let diagnostic = "";
    p.stderr.setEncoding("utf8");
    p.stderr.on("data", (chunk) => {
      diagnostic = (diagnostic + chunk).slice(-4096);
    });
    p.stdin.on("error", () => {});
    p.once("error", () => reject(Error("executable")));
    p.on("close", (code) =>
      code === 0
        ? resolve(stdout.trim())
        : reject(
            Error(
              args[1] === "prepare" &&
                /^(Conflicting edits in |Checkpoint changed|Unknown checkpoint)/.test(
                  diagnostic,
                )
                ? diagnostic.trim().slice(0, 250)
                : /not logged in|authenticate|sign in/i.test(diagnostic)
                  ? "auth"
                  : /PermissionError/.test(diagnostic)
                    ? "permission"
                    : /FileNotFoundError/.test(diagnostic)
                      ? "missing"
                      : /Traceback/.test(diagnostic)
                        ? "python"
                        : code === null
                          ? "timeout"
                          : "exit-" + code,
            ),
          ),
    );
    p.stdin.end(input);
  });
}
function ask(id, e, job) {
  return new Promise((resolve) => {
    const rid = randomUUID();
    const finish = (value) => {
      clearTimeout(timer);
      forms.delete(rid);
      job.dismiss = null;
      resolve(value);
    };
    const timer = setTimeout(() => finish(null), e.timeout ?? 82000);
    job.dismiss = () => finish(null);
    forms.set(rid, finish);
    send({
      id: rid,
      method: "elicitation/create",
      params: {
        mode: "form",
        sessionId: id,
        message: e.question,
        requestedSchema: {
          type: "object",
          properties: {
            choice: { type: "string", title: e.question, enum: e.labels },
          },
          required: ["choice"],
        },
      },
    });
  });
}
async function prompt(id, s, parts) {
  const prior = jobs.get(id);
  if (prior?.cancelled) await prior.done;
  if (jobs.has(id)) fail("A Claude turn is already active.");
  if (!Array.isArray(parts) || parts.some((p) => p.type !== "text"))
    fail("Only text prompts are supported.");
  const text = parts
    .map((p) => p.text)
    .join("\n")
    .trim();
  if (
    !text ||
    text.startsWith("-") ||
    cloud.test(text) ||
    text.startsWith("https://claude.ai/code/")
  )
    fail("Use a text instruction, not a flag or session reference.");
  const imports = importArgs(text, s.thread || s.pending, fail);
  const wake = takeWake(s.team, id, text, fail);
  if (wake && s.pending)
    fail("Claude turn still pending. Check the team board.");
  const local = !s.pending && (desktopCommand(s.cwd, text) || command(s.team, id, text));
  if (local) {
    say(id, local);
    return { stopReason: "end_turn" };
  }
  const cfg = JSON.parse(readFileSync(join(root, "relay.json")));
  if (!cfg.ready || !isAbsolute(cli))
    fail("Run python3 setup.py and check Claude login.");
  if (s.url && s.url !== cfg.url) fail("Relay changed. Start a new thread.");
  if (!s.room)
    Object.assign(s, {
      room: random(),
      key: random() + random(),
      url: cfg.url,
      after: 0,
    });
  const c = {
    url: s.url,
    room: s.room,
    key: s.key,
    proof: roomProof(cfg, s.room),
  };
  const job = { cancelled: false };
  const request = (
    text.match(/<user_request>([\s\S]*?)<\/user_request>\s*$/)?.[1] ?? text
  ).trim();
  const reconnect = /^reconnect$/i.test(stripToolPrefix(request));
  if (reconnect && !s.pending) {
    say(id, "No pending Claude turn. Nothing sent.");
    return { stopReason: "end_turn" };
  }
  const digest = createHmac("sha256", s.key).update(request).digest("hex");
  job.done = new Promise((resolve) => {
    job.finish = resolve;
  });
  jobs.set(id, job);
  const link = () =>
    s.thread ? "https://claude.ai/code/" + s.thread : "https://claude.ai/code";
  const read = () => post(c, { op: "read", after: s.after });
  async function recover(ms) {
    const end = Date.now() + ms;
    do {
      if (job.cancelled) return false;
      const rows = await read();
      for (const row of rows) {
        const event = open(c, row);
        if (event.type === "start" && cloud.test(event.remote)) {
          s.thread = event.remote;
          save(id, s);
          return true;
        }
      }
      if (Date.now() >= end) return false;
      await pause(1600);
    } while (true);
  }
  try {
    let probe;
    try {
      probe = diagnostic(request);
    } catch {
      fail("Use TRACE CHECK owner/repo.");
    }
    if (probe) {
      if (s.thread || s.pending)
        fail("Use a new Claude Cloud thread for this check.");
      c.probe = probe;
      s.probe = true;
    }
    let project;
    try {
      project = parseProject(request);
    } catch {
      fail(
        "Use PROJECT TEST owner/repo owner/other with distinct repo names (1–8).",
      );
    }
    if (project && probe) fail("Use only TRACE CHECK owner/repo.");
    if (project) {
      if (s.thread || s.pending)
        fail("Start a fresh Claude Cloud thread for this test.");
      const answer = await ask(
        id,
        {
          question:
            "Allow one read attachment and registration per trusted repo for up to 10 minutes? Repo instructions and plugins may load. This does not enforce read-only access. " +
            project.join(", "),
          labels: ["Cancel", "Allow setup"],
        },
        job,
      );
      if (
        job.cancelled ||
        answer?.action !== "accept" ||
        answer.content?.choice !== "Allow setup"
      ) {
        say(id, "Setup cancelled. No Claude task launched.");
        return { stopReason: job.cancelled ? "cancelled" : "end_turn" };
      }
      Object.assign(c, { project, until: Date.now() + 600000 });
    }
    if (s.pending) {
      if (!s.thread && !(await recover(3500)))
        fail(
          "Previous session ID unavailable. Follow-up not sent. Check claude.ai/code.",
        );
      const only = reconnect || digest === s.promptDigest;
      if (only) {
        say(id, "Reconnecting to the previous Claude turn. No duplicate sent.");
        return await watch(false);
      }
      say(id, "Follow-up queued until the previous Claude turn finishes.");
      try {
        await watch(true);
      } catch (err) {
        fail(
          "Queued follow-up not sent. " +
            (err.rpcCode ? err.message : "Check Claude before retrying."),
        );
      }
      if (job.cancelled) return { stopReason: "cancelled" };
    }
    if (!s.pending) {
      let rows;
      try {
        rows = await read();
      } catch {
        fail("Relay check failed. Run python3 setup.py. No prompt sent.");
      }
      // Account for messages sent directly in Claude between T3 turns.
      while (rows.length) {
        s.after = rows.at(-1).seq;
        rows = await read();
      }
      if (job.cancelled) return { stopReason: "cancelled" };
      if (!s.thread) {
        const pair = keys();
        c.verifyKey = pair.publicKey;
        s.signKey = pair.privateKey;
        s.repoSet = project?.slice().sort() ?? [];
      }
      const manager = fileURLToPath(new URL("./projects.py", import.meta.url));
      let message = text;
      if (!probe && !project && (!s.thread || s.workspace)) {
        const args = [manager, "prepare", id, s.cwd, ...imports];
        if (wake) args.push("--delivery", wake.key);
        if (!s.thread) args.push("--fresh");
        if (s.workspace) args.push("--bound");
        if (/(?:^|<user_request>|\n)\s*RESEARCH(?:\s|$)/.test(text))
          args.push("--research");
        let setup;
        try {
          setup = JSON.parse(await run(job, "python3", args, "", 90000));
        } catch (err) {
          if (imports.length)
            fail(
              /^(Conflicting edits in |Checkpoint changed|Unknown checkpoint)/.test(
                err.message,
              )
                ? err.message
                : "Import failed. Check team, paths and original HEADs. No cloud task started.",
            );
          fail(
            "Project preparation failed. Check tracked edits, bundle size, and project configuration. Use a new thread for research.",
          );
        }
        if (job.cancelled) return { stopReason: "cancelled" };
        if (setup.prefix) {
          s.workspace = c.workspace = true;
          s.plan = setup.plan;
          s.team = setup.team;
          s.wake = wake;
          message = setup.prefix + context(s.team, id, "Claude", wake) + text;
          say(id, "Project " + id + " · " + setup.mode);
          if (wake) say(id, wakeLabel(wake));
        }
      }
      s.promptDigest = digest;
      s.pending = true;
      s.began = false;
      save(id, s);
      try {
        if (!s.thread) {
          const launcher = fileURLToPath(
            new URL("./launch.py", import.meta.url),
          );
          const remote = await run(
            job,
            "python3",
            [launcher, cli],
            JSON.stringify({
              connection: c,
              run: s.workspace ? id : undefined,
              prompt: probe
                ? `Call ${checkName} exactly once with owner "${probe.owner}" and repo "${probe.repo}". Use no other tools. Do not attach, clone or modify anything. Do not retry. Report only the result or error category without identifiers.`
                : project
                  ? setupPrompt(project)
                  : message,
            }),
            120000,
          );
          if (cloud.test(remote)) s.thread = remote;
          else if (remote === "await-hook") {
            const slowStart = setTimeout(() => {
              if (!job.cancelled) say(id, "Waiting for Claude Cloud to connect…");
            }, 8000);
            try {
              if (!(await recover(90000)))
                fail(
                  "CLI succeeded but the session ID did not arrive. Check the Claude Cloud session and the relay hostname allowlist. Send reconnect here to recheck without submitting another task.",
                );
            } finally {
              clearTimeout(slowStart);
            }
          } else
            throw Error(
              remote.startsWith("error:") ? remote.slice(6) : "unknown",
            );
        } else {
          const result = JSON.parse(
            await run(
              job,
              cli,
              ["-p", message, "--cloud", s.thread, "--output-format", "json"],
              "",
              60000,
            ),
          );
          if (!result.ok || !sameSession(result.session_id, s.thread)) throw Error();
        }
        save(id, s);
      } catch (err) {
        if (["private-dir", "occupied"].includes(err.message)) {
          s.pending = false;
          save(id, s);
          fail(
            err.message === "occupied"
              ? "Launcher folder is in use. Wait for the current launch to finish. If it persists, inspect ~/.t3-cloud/claude-launch-v1. Nothing was sent."
              : "Expected a private ~/.t3-cloud directory owned by you. Nothing was sent.",
          );
        }
        if (err.message === "flags") {
          s.pending = false;
          save(id, s);
          fail(
            "Claude repository upload disabled by inherited privacy or feature-flag settings. No session launched. Check DO_NOT_TRACK, DISABLE_TELEMETRY, CLAUDE_CODE_DISABLE_FEATURE_FLAGS, DISABLE_GROWTHBOOK and CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC.",
          );
        }
        if (err.rpcCode) throw err;
        if (s.thread)
          fail(
            "Follow-up was not confirmed. Check the session before sending more. " +
              link(),
          );
        const code =
          /^(?:auth|trust|git|access|network|flag|busy|pty|tty|timeout|permission|missing|executable|python|exit--?[0-9]+)$/.test(
            err.message,
          )
            ? err.message
            : "unknown";
        const tip =
          {
            auth: "Check claude auth status.",
            git: "Check Git setup and repository upload.",
            trust: "Check Terminal for a trust prompt.",
            tty: "Reopen the launcher in Terminal.",
            permission: "Check Terminal file permissions.",
            executable: "Check command -v claude and python3.",
            busy: "Another Claude launch is using Terminal.",
          }[code] || "Check the CLI message in Terminal.";
        if (!(await recover(3000)))
          fail(
            "Claude launch unconfirmed (" +
              code +
              "). " +
              tip +
              " Check claude.ai/code before retrying.",
          );
      }
      say(id, "[Open Claude Cloud](" + link() + ")");
    }
    return await watch(false);
    async function watch(draining) {
      const calls = new Map();
      function reportConnector(e, title) {
        if (draining || typeof e.call !== "string" || !/^[0-9a-f]{64}$/.test(e.call))
          return false;
        const starting = e.type === "tool";
        if (starting) calls.set(e.call, randomUUID());
        const toolCallId = calls.get(e.call);
        if (!toolCallId) return false;
        send({
          method: "session/update",
          params: {
            sessionId: id,
            update: {
              sessionUpdate: starting ? "tool_call" : "tool_call_update",
              toolCallId,
              ...(starting ? { title, kind: "other" } : {}),
              status: starting ? "in_progress" : e.success ? "completed" : "failed",
            },
          },
        });
        if (!starting) calls.delete(e.call);
        return true;
      }
      let last = "",
        partial = "",
        errors = 0,
        lastTool = null,
        linked = false;
      const end = Date.now() + 3600000;
      while (!job.cancelled && Date.now() < end) {
        let rows;
        try {
          rows = await read();
          errors = 0;
        } catch {
          if (++errors > 6) fail("Relay disconnected. Check " + link());
          await pause(3000);
          continue;
        }
        for (const row of rows) {
          const e = open(c, row);
          if (job.cancelled) break;
          // Native permission handoffs also generate an attention event.
          // Only coalesce adjacent notices, never the permission request.
          const alreadyLinked = linked;
          if (e.type !== "permission-result") linked = false;
          if (e.type !== "tool") lastTool = null;
          if (e.type === "start") {
            if (!sameSession(e.remote, s.thread))
              fail("Unexpected Claude session. Check " + link());
            s.began = true;
            s.trace = null;
          }
          if (e.type === "start" || e.type === "tool") s.lastPermission = null;
          if (e.type === "setup")
            s.lastPermission = {
              name: "mcp__claude-code-remote__" + e.action,
              decision: "allow",
            };
          if (!draining && e.type === "tool") {
            const name = String(e.name).replace(/[^a-zA-Z0-9_-]/g, "").slice(0, 70);
            const title = name.replace(/^mcp__/, "").replaceAll("__", " · ");
            if (name && !reportConnector(e, title) && name !== lastTool)
              say(id, "Using " + name);
            lastTool = name;
          }
          if (
            process.env.T3_SYNTHETIC_PROJECT === "1" &&
            e.type === "fixture-diffs"
          ) {
            const names = ["instructions", "client", "service"];
            if (
              !names.every(
                (n) =>
                  typeof e.diffs?.[n] === "string" && e.diffs[n].length <= 4096,
              )
            ) {
              say(id, "Sample diff unavailable. No files applied.");
            } else {
              const file = "sample-" + randomUUID() + ".json";
              writeFileSync(
                join(store, file),
                JSON.stringify(
                  Object.fromEntries(names.map((n) => [n, e.diffs[n]])),
                ),
                { mode: 0o600, flag: "wx" },
              );
              const changed = names.filter((n) => e.diffs[n]);
              if (changed.length)
                say(
                  id,
                  "Sample input diffs received for " +
                    changed.join(", ") +
                    ". Saved for review in ~/.t3-cloud/sessions/" +
                    file,
                );
            }
          }
          if (!draining && e.type === "text") {
            partial += e.text;
            send({
              method: "session/update",
              params: {
                sessionId: id,
                update: {
                  sessionUpdate: "agent_message_chunk",
                  content: {
                    type: "text",
                    text: e.text + (e.final ? "\n\n" : ""),
                  },
                },
              },
            });
            if (e.final) {
              last = partial.trim();
              partial = "";
            }
          }
          if (e.type === "check-trace" && s.probe) say(id, describeTrace(s, e));
          if (e.type === "permission" && s.signKey) {
            const remaining = e.expires - Date.now() - 6000;
            const question = promptFor(e.name, e.input);
            if (
              question &&
              Number.isSafeInteger(remaining) &&
              remaining > 0 &&
              remaining <= 95000 &&
              /^[a-f0-9]{32}$/.test(e.token)
            ) {
              const remember =
                !(s.probe && e.name === checkName) &&
                repeatable(e.name, e.input);
              const inProject =
                remember &&
                s.repoSet?.includes(e.input.owner + "/" + e.input.repo);
              const hash = fingerprint(e.name, e.input);
              const rule = join(
                root,
                "permissions",
                fingerprint(s.cwd, s.repoSet, hash) + ".allow",
              );
              const labels = ["Deny", "Allow once", "Review in Claude"];
              if (remember) labels.push("Allow identical request this session");
              if (inProject) labels.push("Always allow for this repo set");
              let choice;
              const previous = s.lastPermission;
              // PermissionRequest has no tool_use_id. Never grant twice from a guess.
              const repeated =
                previous?.name === e.name &&
                e.name.startsWith("mcp__") &&
                (!previous.hash || previous.hash === hash);
              if (repeated) {
                choice = previous.decision === "deny" ? labels[0] : labels[2];
                say(
                  id,
                  choice === labels[0]
                    ? "Repeated request remains denied."
                    : "Claude requested approval again. [Review in Claude](" +
                        link() +
                        ")",
                );
              }
              if (!choice && remember && s.grants?.includes(hash))
                choice = labels[3];
              if (!choice && inProject && existsSync(rule)) choice = labels[4];
              if (choice && !repeated)
                say(
                  id,
                  "Matched saved approval for " +
                    e.name +
                    " " +
                    e.input.owner +
                    "/" +
                    e.input.repo,
                );
              else if (!choice) {
                const r = await ask(
                  id,
                  { question, labels, timeout: Math.min(remaining, 82000) },
                  job,
                );
                if (job.cancelled) break;
                choice =
                  r?.action === "accept" && labels.includes(r.content?.choice)
                    ? r.content.choice
                    : labels[2];
              }
              if (Date.now() < e.expires - 3000) {
                const decision =
                  choice === labels[0]
                    ? "deny"
                    : choice === labels[2]
                      ? "native"
                      : "allow";
                await post(c, seal(c, signed(e, decision, s.signKey)));
                s.lastPermission = { hash, name: e.name, decision };
                if (
                  choice === labels[3] &&
                  remember &&
                  !s.grants?.includes(hash)
                )
                  (s.grants ??= []).push(hash);
                if (inProject && choice === labels[4] && !existsSync(rule)) {
                  mkdirSync(join(root, "permissions"), {
                    recursive: true,
                    mode: 0o700,
                  });
                  writeFileSync(rule, "allow", { flag: "wx", mode: 0o600 });
                }
                if (decision === "native") {
                  if (!repeated) say(id, "[Review in Claude](" + link() + ")");
                  linked = true;
                }
              } else say(id, "Approval window expired. Check " + link());
            } else
              say(
                id,
                "Skipped expired or invalid permission request. Check " +
                  link(),
              );
          }
          if (e.type === "hook-receipt" && e.echo)
            say(
              id,
              "Trace · cloud hook verified Allow once and returned identical updatedInput.",
            );
          else if (e.type === "hook-receipt")
            say(id, "Cloud hook verified the " + e.decision + " decision.");
          if (e.type === "tool-outcome" && (!reportConnector(e) || e.approval))
            say(
              id,
              e.success
                ? "Claude reported tool completion."
                : e.approval
                  ? "Claude reported that approval is still required."
                  : "Claude reported tool failure.",
            );
          if (e.type === "question") {
            const answer = await ask(id, e, job),
              choice = answer?.content?.choice;
            if (job.cancelled && !answer) break;
            if (answer?.action === "accept" && e.labels.includes(choice)) {
              await post(
                c,
                seal(c, { type: "answer", token: e.token, choice }),
              );
            } else {
              say(id, "[Answer in Claude](" + link() + ")");
              linked = true;
            }
          }
          if (e.type === "setup")
            say(id, "Hook returned allow for " + e.action + " " + e.repo);
          if (e.type === "attention" && !alreadyLinked)
            say(id, "[Claude needs your attention](" + link() + ")");
          s.after = row.seq;
          if (["stop", "failure"].includes(e.type)) {
            s.pending = false;
            save(id, s);
            if (e.type === "failure")
              fail("Claude reported a failure. Check " + link());
            if (s.workspace) {
              const manager = fileURLToPath(
                new URL("./projects.py", import.meta.url),
              );
              try {
                const result = await run(
                  job,
                  "python3",
                  [manager, "receive", id],
                  JSON.stringify(e.changes ?? null),
                  15000,
                );
                const sent = deliver(s.team, id, e.text, s.wake);
                if (sent) say(id, sent);
                const command = s.plan
                  ? "approve"
                  : result === "Checkouts clean"
                    ? null
                    : "review";
                say(
                  id,
                  result +
                    (command
                      ? (command === "approve" ? " · `t3-cloud approve " : " · `python3 projects.py review ") + id + "`" +
                        (command === "review" ? " · Open linked branches in T3 with `t3-cloud worktree " + id + "`" : "")
                      : ""),
                );
              } catch {
                say(
                  id,
                  "No review available. Project capture missing, too large or restricted. Check the cloud checkout before continuing.",
                );
              }
            }
            if (draining) return { stopReason: "end_turn" };
            if (e.text && ![last, partial.trim()].includes(e.text.trim()))
              say(id, e.text);
            if (!e.text && !last && !partial)
              say(
                id,
                "Turn ended without a text reply. [Check Claude](" +
                  link() +
                  ")",
              );
            return { stopReason: "end_turn" };
          }
          save(id, s);
        }
        if (!s.began && Date.now() > end - 3480000)
          fail(
            "No start hook in two minutes. Check HTTPS allowlist and " + link(),
          );
        if (rows.length < 4) await pause(1800);
      }
      if (!job.cancelled)
        fail("Stopped watching after one hour. Check " + link());
      return { stopReason: "cancelled" };
    }
  } catch (e) {
    if (job.cancelled) return { stopReason: "cancelled" };
    if (e.rpcCode) throw e;
    fail("Cloud relay or state error. Check " + link());
  } finally {
    jobs.delete(id);
    job.finish();
  }
}
async function dispatch(method, p) {
  const id = p.sessionId;
  switch (method) {
    case "initialize":
      return {
        protocolVersion: 1,
        agentInfo: { name: "claude-cloud-acp", version: "0.1.0" },
        agentCapabilities: { sessionCapabilities: { resume: {} } },
        authMethods: auth.methods(p),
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
        !(
          cloud.test(state.thread) ||
          (state.pending && state.room && state.key && !state.thread)
        )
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
        job.dismiss?.();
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
  if (!req?.method && forms.has(req?.id)) forms.get(req.id)(req.result);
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
