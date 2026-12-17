import { test } from "node:test";
import assert from "node:assert/strict";
import {
  promptFor,
  keys,
  signed,
  valid,
  repeatable,
  handle,
} from "../permissions.mjs";
import { seal, random } from "../relay.mjs";
test("unsafe displays and specialized forms stay in Claude", () => {
  for (const input of [
    { password: "fake" },
    { s: "x".repeat(1300) },
    { a: "\u202e" },
    { command: "curl -H 'Authorization: xxx'" },
    { x: "https://user@example.invalid" },
  ])
    assert.equal(promptFor("Bash", input), null);
  for (const name of ["ExitPlanMode", "AskUserQuestion", "bad\nname"])
    assert.equal(promptFor(name, {}), null);
  assert.match(promptFor("mcp__future__get", { item: 3 }), /item/);
});
test("only exact read and repository checks can be remembered", () => {
  const name = "mcp__claude-code-remote__add_repo";
  const input = { owner: "sample", repo: "alpha" };
  assert.ok(repeatable(name, input));
  assert.ok(!repeatable(name, { ...input, access: "push" }));
  assert.ok(!repeatable(name, { ...input, x: "unknown" }));
  assert.ok(!repeatable("Bash", input));
});
test("decisions bind tool, input, nonce, deadline, key and answer", () => {
  const pair = keys();
  const e = {
    token: random(),
    expires: Date.now() + 8000,
    name: "Bash",
    input: { command: "echo hello" },
  };
  const a = signed(e, "allow", pair.privateKey);
  assert.ok(valid(e, a, pair.publicKey));
  for (const change of [
    { token: random() },
    { name: "Edit" },
    { expires: Date.now() + 10000 },
    { input: { command: "other" } },
  ])
    assert.ok(!valid({ ...e, ...change }, a, pair.publicKey));
  assert.ok(!valid(e, { ...a, decision: "deny" }, pair.publicKey));
  assert.ok(!valid(e, a, keys().publicKey));
  e.expires = Date.now() - 1;
  assert.ok(!valid(e, signed(e, "allow", pair.privateKey), pair.publicKey));
});
test("expired request never accepts a delayed answer, disconnected relay grants nothing", async () => {
  const pair = keys(),
    c = { key: random() + random(), room: random(), verifyKey: pair.publicKey },
    d = { tool_name: "Bash", tool_input: { command: "echo hi" } };
  assert.equal(
    await handle(
      c,
      d,
      async () => false,
      () => assert.fail(),
    ),
    undefined,
  );
  const original = Date.now;
  try {
    let event;
    const now = Date.now();
    assert.equal(
      await handle(
        c,
        d,
        async (e) => {
          event = e;
          return true;
        },
        () => {
          Date.now = () => now + 110000;
          return [seal(c, signed(event, "allow", pair.privateKey))];
        },
      ),
      undefined,
    );
  } finally {
    Date.now = original;
  }
});
import {
  diagnostic,
  meta,
  describeTrace,
  checkName,
  matchesProbe,
} from "../permissions.mjs";
test("probe only echoes the exact selected check and prints comparison labels", () => {
  const c = { probe: diagnostic("TRACE CHECK sample/demo"), key: random() };
  const d = {
    tool_name: checkName,
    tool_input: c.probe,
    permission_mode: "example-mode",
    hook_event_name: "PermissionRequest",
    mcp_server: { name: "internal" },
    permission_suggestions: [{ value: "confidential" }],
  };
  assert.ok(matchesProbe(c, d));
  assert.ok(
    !matchesProbe(c, { ...d, tool_input: { ...c.probe, extra: true } }),
  );
  assert.ok(!matchesProbe(c, { ...d, tool_name: "Bash" }));
  assert.throws(() => diagnostic("TRACE CHECK a/b && echo hi"));
  const e = meta(c, d),
    state = {};
  assert.doesNotMatch(
    JSON.stringify(e),
    /internal|confidential|sample|example-mode|demo/,
  );
  assert.match(describeTrace(state, e), /flag unexposed/);
  assert.match(
    describeTrace(state, meta(c, { ...d, mcp_server: { name: "other" } })),
    /changed server/,
  );
});
