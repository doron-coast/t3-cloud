import { roomProof } from "./room-proof.mjs";
import { importArgs } from "./team.mjs";
import { createHash } from "node:crypto";
import { readFileSync, existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { execFile } from "node:child_process";
import { random, seal, open, post } from "./relay.mjs";

const root = join(homedir(), ".t3-cloud");
const script = fileURLToPath(new URL("./projects.py", import.meta.url));
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
const json = (path) => JSON.parse(readFileSync(path, "utf8"));
function manager(args, input = "") {
  return new Promise((resolve, reject) => {
    const child = execFile(
      "python3",
      [script, ...args],
      { cwd: homedir(), timeout: 90000 },
      (err, out) => (err ? reject(err) : resolve(out.trim())),
    );
    child.stdin.on("error", () => {});
    child.stdin.end(input);
  });
}
function archive(id) {
  const dir = join(root, "runs", id);
  const meta = json(join(dir, "project.json"));
  const files = {};
  for (const file of [...Object.keys(meta.repos).map((n) => n + ".bundle")])
    files[file] = readFileSync(join(dir, file), "base64");
  return Buffer.from(JSON.stringify(files));
}

export async function prepare(id, state, text, job, fail, wake) {
  const imports = importArgs(text, state.thread, fail);
  const reg = join(root, "projects", hash(state.cwd) + ".json");
  if (!state.workspace && !existsSync(reg)) {
    if (imports.length) fail("Import needs a registered project.");
    return;
  }
  if (!state.workspace && state.thread)
    fail("Start a fresh thread in this registered project.");
  if (!existsSync(reg) || json(reg).codex !== true)
    fail(
      "Codex snapshot uploads are disabled. Register this folder with --codex-relay to opt in.",
    );
  const cfg = json(join(root, "relay.json"));
  if (
    !cfg.ready ||
    !/^https:\/\/[a-z0-9.-]+$|^http:\/\/127\.0\.0\.1:\d+$/.test(cfg.url)
  )
    fail("Check the project relay configuration.");
  if (state.workspace && state.relay !== cfg.url)
    fail("Relay changed. Start a new thread.");
  const args = [
    "prepare",
    id,
    state.cwd,
    state.thread ? "--bound" : "--fresh",
    ...imports,
    ...(wake ? ["--delivery", wake.key] : []),
  ];
  if (/(?:^|<user_request>|\n)\s*RESEARCH(?:\s|$)/.test(text))
    args.push("--research");
  const setup = JSON.parse(
    await manager(args).catch((err) => {
      if (imports.length)
        fail(
          /^(Conflicting edits in |Checkpoint changed|Unknown checkpoint)/.test(
            err.stderr,
          )
            ? err.stderr.trim().slice(0, 250)
            : "Import failed. Check team and original HEADs.",
        );
      throw err;
    }),
  );
  if (!setup.prefix) fail("Missing project state.");
  const room = random(),
    key = random() + random();
  const proof = roomProof(cfg, room);
  const c = { url: cfg.url, room, proof, key };
  let count = 0,
    digest = "",
    after = 0;
  if (!state.thread) {
    const bytes = archive(id);
    digest = hash(bytes);
    for (let i = 0; i < bytes.length; i += 290000) {
      if (job.cancelled) throw Error("Stopped");
      const event = seal(c, {
        part: count++,
        data: bytes.subarray(i, i + 290000).toString("base64"),
      });
      if (!(await post(c, event)).ok) throw Error("Upload failed");
    }
    // Preserve the last server sequence so reading the reply skips the archive.
    for (let i = 0; i < count;) {
      const rows = await post(c, { op: "read", after });
      if (!rows.length) throw Error("Missing upload");
      i += rows.length;
      after = rows.at(-1).seq;
    }
  }
  state.workspace = true;
  state.relay = cfg.url;
  const token = JSON.stringify([cfg.url, room, proof, key, count, digest]);
  const dir = "t3-" + id;
  const helper = readFileSync(
    new URL("./codex_transfer.py", import.meta.url),
    "utf8",
  );
  const projectHelper = readFileSync(
    new URL("./cloud_project.py", import.meta.url),
    "utf8",
  );
  const manifest = count
    ? JSON.stringify(json(join(root, "runs", id, "project.json")))
    : "";
  const init = count
    ? "mkdir -m 700 " +
      dir +
      " && cd " +
      dir +
      " || exit 1\ncat > project.json <<'T3_MANIFEST'\n" +
      manifest +
      "\nT3_MANIFEST\ncat > cloud_project.py <<'T3_PROJECT'\n" +
      projectHelper +
      "\nT3_PROJECT\ncat > transfer.py <<'T3_PY'\n" +
      helper +
      "\nT3_PY\n"
    : "cd " + dir + " || exit 1\n";
  const command = (action) =>
    "python3 transfer.py " + action + " <<'T3_ROOM'\n" + token + "\nT3_ROOM";
  const instruction = [
    "This project uses a private relay to transfer encrypted Git snapshots and return the resulting diff. Only Git bundles matching the inline project manifest are accepted from the encrypted archive. The two helper scripts are shown here on the first turn. Review them before use. Do not execute code from the repositories during setup.",
    count
      ? "Step 1. Run the entire setup block below from the initial cloud workspace. It creates the project directory and helpers. transfer.py begin restores the checkouts and creates repos/ready. Check the marker only AFTER begin succeeds, inside the new directory."
      : "Step 1. From the initial cloud workspace, enter the existing project directory and run transfer.py begin as shown below. Do not recreate the checkouts.",
    "Keep the temporary room details private. Stop on setup error and report which step failed without credentials.",
    "```bash",
    init + command("begin"),
    "```",
    "Step 2. After begin succeeds, perform the requested work inside " +
      dir +
      " relative to the initial directory. Step 3. Before the final reply run this block from the initial directory, even for a read-only task. Report any error without quoting credentials.",
    "```bash",
    "cd " + dir + " || exit 1",
    command("finish"),
    "```",
    setup.prefix,
  ].join("\n");
  return {
    setup,
    instruction,
    redact: (msg) =>
      [proof, key, room].reduce((s, v) => s.replaceAll(v, "[redacted]"), msg),
    async finish(cancelled = () => false) {
      // Retry reads only. Never reapply a patch or replay a prompt.
      let rows;
      for (const delay of [0, 400, 1200]) {
        if (delay) await new Promise(resolve => setTimeout(resolve, delay));
        if (cancelled()) throw Error("Cancelled");
        try {
          rows = await post(c, { op: "read", after });
        } catch (err) {
          if (delay === 1200) throw err;
          continue;
        }
        if (rows.length >= 2) break;
      }
      if (cancelled()) throw Error("Cancelled");
      const events = rows.map((row) => open(c, row));
      if (
        events.length !== 2 ||
        events[0].type !== "ready" ||
        events[1].type !== "changes"
      )
        throw Error("Missing confirmation");
      const result = await manager(
        ["receive", id],
        JSON.stringify(events[1].changes),
      );
      const action = setup.plan
        ? "approve"
        : result === "Checkouts clean"
          ? null
          : "review";
      return (
        result +
        (action ? (action === "approve" ? " · `t3-cloud approve " : " · `python3 projects.py review ") + id + "`" +
          (action === "review" ? " · Open linked branches in T3 with `t3-cloud worktree " + id + "`" : "") : "")
      );
    },
  };
}
