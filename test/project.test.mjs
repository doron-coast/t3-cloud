import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, copyFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { parseProject } from "../project.mjs";
test("project approval matches only exact owner, repo, access, directory and origin", async (t) => {
  const dir = mkdtempSync(join(tmpdir(), "policy-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  copyFileSync("project.mjs", dir + "/project.mjs");
  const { permit, endSetup } = await import(dir + "/project.mjs");
  const c = {
    project: parseProject("PROJECT TEST example/api demo/web"),
    until: Date.now() + 60000,
  };
  assert.throws(() => parseProject("PROJECT TEST example/api demo/API"));
  assert.throws(() => parseProject("PROJECT TEST example/.."));
  assert.equal(parseProject("hello"), null);
  const call = (op, input = {}, verify = () => true) =>
    permit(
      c,
      {
        tool_name: "mcp__claude-code-remote__" + op,
        tool_input: { owner: "example", repo: "api", ...input },
      },
      verify,
    );
  const root = { directory: "/home/user/api" };
  assert.equal(call("register_repo_root", root), false);
  for (const opts of [
    { owner: "other" },
    { access: "push" },
    { access: null },
    { extra: 1 },
    { repo: "API" },
  ])
    assert.equal(call("add_repo", opts), false);
  assert.equal(call("check_repo_access"), false);
  assert.equal(call("add_repo", { access: "read" }), true);
  assert.equal(call("add_repo"), false);
  assert.equal(
    call("register_repo_root", { directory: "/home/user/api/../web" }),
    false,
  );
  assert.equal(
    call("register_repo_root", root, () => false),
    false,
  );
  assert.equal(call("register_repo_root", root), true);
  assert.equal(call("register_repo_root", root), false);
  c.until = 1;
  assert.equal(call("add_repo", { owner: "demo", repo: "web" }), false);
  c.until = Date.now() + 60000;
  endSetup();
  assert.equal(call("add_repo", { owner: "demo", repo: "web" }), false);
});
