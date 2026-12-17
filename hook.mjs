import { handle, matchesProbe, meta } from "./permissions.mjs";
import { permit, endSetup } from "./project.mjs";
// Runs only in the disposable Claude Cloud checkout. Use Python for HTTPS to
// honor the hosted environment's proxy and certificate configuration.
import { createHmac } from "node:crypto";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { seal, open, pause, random } from "./relay.mjs";
if (process.env.CLAUDE_CODE_REMOTE !== "true") process.exit();
const c = JSON.parse(readFileSync(new URL("connection.json", import.meta.url)));
const d = JSON.parse(readFileSync(0, "utf8"));
if (d.agent_id) process.exit();
function request(body) {
  const r = spawnSync(
    "python3",
    [
      "-c",
      `
import sys,json,urllib.request
class Direct(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a):return None
c,body=json.load(sys.stdin)
req=urllib.request.Request(c['url']+'/v1',json.dumps(body).encode(),{'X-Room':c['room'],'X-Proof':c['proof'],'Content-Type':'application/json','User-Agent':'CloudThreadHook/1'})
with urllib.request.build_opener(Direct()).open(req,timeout=5) as r:print(r.read().decode())
`,
    ],
    {
      input: JSON.stringify([
        { url: c.url, room: c.room, proof: c.proof },
        body,
      ]),
      encoding: "utf8",
      timeout: 6500,
      maxBuffer: 3000000,
    },
  );
  if (r.status !== 0) throw Error("Relay unreachable");
  return JSON.parse(r.stdout);
}
async function emit(event, count = 1) {
  const body = seal(c, event);
  for (let i = 0; i < count; i++) {
    try {
      if (request(body).ok) return true;
    } catch {}
    if (i + 1 < count) await pause(500);
  }
  return false;
}
const kind = d.hook_event_name;
// Only MCP tools have matching outcome messages. Do not transmit raw
// provider identifiers, tool inputs or results to render the ACP timeline.
const call =
  d.tool_name?.startsWith("mcp__") && typeof d.tool_use_id === "string" && d.tool_use_id
    ? createHmac("sha256", c.key).update(d.tool_use_id).digest("hex")
    : undefined;
const short = (t) =>
  String(t || "").length > 55000
    ? String(t).slice(0, 55000) + "\n[truncated]"
    : String(t || "");
if (kind === "UserPromptSubmit")
  await emit(
    { type: "start", remote: process.env.CLAUDE_CODE_REMOTE_SESSION_ID },
    2,
  );
if (kind === "MessageDisplay" && d.delta)
  await emit({ type: "text", text: short(d.delta), final: d.final });
if (kind === "Stop" && c.fixture) {
  try {
    const { capture } = await import("./fixture-capture.mjs");
    await emit({type:"fixture-diffs",diffs:capture()},2);
  } catch {}
}
if (kind === "Stop") {
  const event = { type: "stop", text: short(d.last_assistant_message) };
  if (c.workspace) {
    const result = spawnSync("python3", ["cloud_project.py", "capture"], {
      cwd: new URL(".", import.meta.url), encoding: "utf8", timeout: 20000,
    });
    if (result.status === 0) {
      try { event.changes = JSON.parse(result.stdout); } catch {}
    }
  }
  await emit(event, 4);
}
if (kind === "StopFailure") await emit({ type: "failure" }, 3);
if (c.project && ["Stop", "StopFailure"].includes(kind)) endSetup();
if (
  matchesProbe(c, d) &&
  [
    "PreToolUse",
    "PermissionRequest",
    "PostToolUse",
    "PostToolUseFailure",
  ].includes(kind)
)
  await emit(meta(c, d));
if (kind === "PermissionRequest") {
  if (d._meta?.["anthropic/requiresUserInteraction"] === true) {
    // Only Claude can collect this confirmation. Leave the native prompt open.
    await emit({ type: "attention" });
  } else if (permit(c, d)) {
    await emit({
      type: "setup",
      action: d.tool_name.split("__").at(-1),
      repo: d.tool_input.owner + "/" + d.tool_input.repo,
    });
    console.log(
      JSON.stringify({
        hookSpecificOutput: {
          hookEventName: kind,
          decision: { behavior: "allow" },
        },
      }),
    );
  } else {
    let result;
    try {
      result = await handle(c, d, emit, request);
    } catch {}
    if (result) {
      console.log(JSON.stringify(result));
      await emit({
        type: "hook-receipt",
        decision: result.hookSpecificOutput.decision.behavior,
        echo: !!result.hookSpecificOutput.decision.updatedInput,
      });
    } else await emit({ type: "attention" });
  }
}
if (
  ["PostToolUse", "PostToolUseFailure"].includes(kind) &&
  d.tool_name?.startsWith("mcp__")
) {
  await emit({
    type: "tool-outcome",
    call,
    success: kind === "PostToolUse",
    approval: /requires approval/i.test(String(d.error)),
  });
}
if (kind === "PreToolUse") {
  const qs = d.tool_input?.questions;
  if (d.tool_name !== "AskUserQuestion")
    await emit({ type: "tool", name: d.tool_name, call });
  else if (
    qs?.length === 1 &&
    !qs[0].multiSelect &&
    qs[0].options?.length >= 2
  ) {
    const q = qs[0],
      labels = q.options.map((x) => x.label),
      token = random();
    if (
      !(await emit({ type: "question", token, question: q.question, labels }))
    )
      process.exit();
    const until = Date.now() + 100000;
    let after = 0,
      answered = false;
    while (Date.now() < until) {
      let rows;
      try {
        rows = request({ op: "read", after });
      } catch {
        break;
      }
      for (const row of rows) {
        after = row.seq;
        const a = open(c, row);
        if (
          a.type === "answer" &&
          a.token === token &&
          labels.includes(a.choice)
        ) {
          console.log(
            JSON.stringify({
              hookSpecificOutput: {
                hookEventName: "PreToolUse",
                permissionDecision: "allow",
                updatedInput: {
                  ...d.tool_input,
                  answers: { [q.question]: a.choice },
                },
              },
            }),
          );
          answered = true;
          break;
        }
      }
      if (answered) break;
      if (rows.length < 4) await pause(2000);
    }
    if (!answered) await emit({ type: "attention" });
  } else await emit({ type: "attention" });
}
