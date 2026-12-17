import { random, open, pause } from "./relay.mjs";
import {
  createHmac,
  generateKeyPairSync,
  sign,
  verify,
  createHash,
} from "node:crypto";
export function keys() {
  const { privateKey, publicKey } = generateKeyPairSync("ed25519");
  return {
    privateKey: privateKey.export({ type: "pkcs8", format: "pem" }),
    publicKey: publicKey.export({ type: "spki", format: "pem" }),
  };
}
// Never show a shortened or redacted request with an Allow button.
export function promptFor(name, input) {
  if (
    typeof name !== "string" ||
    !/^[a-zA-Z0-9_.:-]{1,140}$/.test(name) ||
    ["AskUserQuestion", "ExitPlanMode"].includes(name) ||
    !input ||
    typeof input !== "object" ||
    Array.isArray(input)
  )
    return null;
  const json = JSON.stringify(input);
  if (
    json.length > 1200 ||
    /[\p{Cf}\u2028\u2029]|password|passwd|secret|token|credential|authorization|bearer |private[ _-]?key|api[ _-]?key|cookie|gh[pousr]_|github_pat_|sk-[a-z\d_-]{10}|:\/\/[^/\s"]+@|-----BEGIN|\\u00[01]/iu.test(
      json,
    )
  )
    return null;
  return "Claude permission · " + name + "\n" + json;
}
export function repeatable(name, input) {
  if (!promptFor(name, input)) return false;
  const check = name === "mcp__claude-code-remote__check_repo_access";
  const read =
    name === "mcp__claude-code-remote__add_repo" &&
    (input.access === undefined || input.access === "read");
  return (
    (check || read) &&
    Object.keys(input).every(
      (k) => k === "owner" || k === "repo" || (read && k === "access"),
    ) &&
    [input.owner, input.repo].every(
      (x) =>
        typeof x === "string" && /^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,99}$/.test(x),
    )
  );
}
export const fingerprint = (...fields) =>
  createHash("sha256").update(JSON.stringify(fields)).digest("hex");
function bytes(e, decision) {
  return Buffer.from(
    JSON.stringify([e.token, e.expires, e.name, e.input, decision]),
  );
}
export function signed(e, decision, key) {
  return {
    type: "permission-result",
    token: e.token,
    decision,
    signature: sign(null, bytes(e, decision), key).toString("base64"),
  };
}
export function valid(e, a, key) {
  try {
    return (
      Date.now() < e.expires &&
      a.type === "permission-result" &&
      a.token === e.token &&
      ["allow", "deny", "native"].includes(a.decision) &&
      verify(
        null,
        bytes(e, a.decision),
        key,
        Buffer.from(a.signature, "base64"),
      )
    );
  } catch {
    return false;
  }
}
export async function handle(c, d, emit, request) {
  const name = d.tool_name,
    input = d.tool_input;
  if (!c.verifyKey || !promptFor(name, input)) return;
  const e = {
    type: "permission",
    token: random(),
    name,
    input,
    expires: Date.now() + 95000,
  };
  if (!(await emit(e))) return;
  let after = 0;
  while (Date.now() < e.expires) {
    const rows = request({ op: "read", after });
    for (const row of rows) {
      after = row.seq;
      const a = open(c, row);
      if (!valid(e, a, c.verifyKey)) continue;
      if (a.decision === "native") return;
      return {
        hookSpecificOutput: {
          hookEventName: "PermissionRequest",
          decision:
            a.decision === "allow"
              ? matchesProbe(c, d)
                ? { behavior: "allow", updatedInput: input }
                : { behavior: "allow" }
              : {
                  behavior: "deny",
                  message: "User denied this request in T3. Do not retry.",
                },
        },
      };
    }
    if (rows.length < 4) await pause(1500);
  }
}

export const checkName = "mcp__claude-code-remote__check_repo_access";
export function diagnostic(request) {
  const line = request
    .split(/\r?\n/)
    .map((x) => x.trim())
    .find((x) => /^TRACE CHECK\b/.test(x));
  if (!line) return null;
  const match =
    /^TRACE CHECK ([a-zA-Z0-9][a-zA-Z0-9-]{0,38})\/([a-zA-Z0-9_][a-zA-Z0-9_.-]{0,99})$/.exec(
      line,
    );
  if (!match) throw Error("invalid");
  return { owner: match[1], repo: match[2] };
}
export function matchesProbe(c, d) {
  const input = d.tool_input;
  return (
    !!c.probe &&
    d.tool_name === checkName &&
    input?.owner === c.probe.owner &&
    input?.repo === c.probe.repo &&
    Object.keys(input).length === 2
  );
}
// Compare keyed tags within the same session. Never transmit metadata values.
export function meta(c, d) {
  const tag = (x) =>
    x === undefined
      ? null
      : createHmac("sha256", c.key).update(JSON.stringify(x)).digest("hex");
  const flag = d._meta?.["anthropic/requiresUserInteraction"];
  return {
    type: "check-trace",
    phase: d.hook_event_name,
    call: tag(d.tool_use_id),
    input: tag([d.tool_input.owner, d.tool_input.repo]),
    mode: tag(d.permission_mode),
    server: tag(d.mcp_server),
    suggestions: tag(d.permission_suggestions),
    count: Array.isArray(d.permission_suggestions)
      ? d.permission_suggestions.length
      : null,
    shape: tag(Object.keys(d).sort()),
    flag: typeof flag === "boolean" ? flag : null,
  };
}
export function describeTrace(state, e) {
  const phases = [
    "PreToolUse",
    "PermissionRequest",
    "PostToolUse",
    "PostToolUseFailure",
  ];
  if (!phases.includes(e.phase)) return "Trace · unknown phase";
  const t = (state.trace ??= { pre: 0, requests: 0 });
  if (e.phase === "PreToolUse") {
    t.pre++;
    t.call = e.call;
  }
  const call =
    !e.call || !t.call
      ? "ID unavailable"
      : e.call === t.call
        ? "same ID"
        : "different ID";
  if (e.phase !== "PermissionRequest")
    return "Trace · " + e.phase + " · pre count " + t.pre + " · " + call;
  t.requests++;
  const diff = t.first
    ? ["input", "mode", "server", "suggestions", "shape", "flag"].filter(
        (k) => t.first[k] !== e[k],
      )
    : [];
  t.first ??= e;
  return (
    "Trace · request " +
    t.requests +
    " · pre count " +
    t.pre +
    " · " +
    call +
    " · suggestions " +
    (Number.isSafeInteger(e.count) ? e.count : "absent") +
    " · interaction flag " +
    (typeof e.flag === "boolean" ? String(e.flag) : "unexposed") +
    (t.requests > 1 ? " · changed " + (diff.join(", ") || "none measured") : "")
  );
}
