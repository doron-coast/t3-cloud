// Interactive teams use T3 threads. Only explicit foreground attachment enables routing.
import { createHash, randomUUID } from "node:crypto";
import { existsSync, linkSync, readFileSync, realpathSync, unlinkSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const root = join(homedir(), ".t3-cloud");
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const hash = text => createHash("sha256").update(text).digest("hex");
const read = file => JSON.parse(readFileSync(file, "utf8"));
const label = p => p === "claude-cloud" ? "Claude" : "Codex";

function inspect(folder, providers) {
  if (realpathSync(folder) !== folder)
    throw Error("Use the canonical absolute path of a registered project.");
  const raw = readFileSync(join(root, "projects", hash(folder) + ".json"), "utf8");
  const config = JSON.parse(raw);
  if (config.folder !== folder || !uuid.test(config.team) ||
      (providers.includes("codex-cloud") && !config.codex))
    throw Error("Check team registration and the Codex relay setting.");
  const dir = join(root, "teams", config.team);
  if (existsSync(join(dir, "lead")) || existsSync(join(dir, "active")))
    throw Error("This project already has a lead or active dispatcher. Use the existing team.");
  return { config, dir, digest: hash(raw) };
}

// Install a complete file without replacing any concurrent choice of coordinator.
function create(file, value) {
  const temp = file + "." + randomUUID();
  writeFileSync(temp, JSON.stringify(value), {flag: "wx", mode: 0o600});
  try {
    linkSync(temp, file);
  } finally {
    unlinkSync(temp);
  }
}

T3.workflow("cloud-team", {
  version: 1, resumeAfter: [],
  payload: Schema.Struct({
    project: Schema.String, lead: Schema.String, workers: Schema.Array(Schema.String),
  }),
}, input => Effect.gen(function* () {
  const providers = [input.lead, ...input.workers];
  if (providers.length < 2 || providers.length > 5 ||
      providers.some(p => !["claude-cloud", "codex-cloud"].includes(p)))
    throw Error("Choose Claude Cloud or Codex Cloud for the lead and one to four workers.");

  const current = () => inspect(input.project, providers);
  const digest = yield* T3.step("Check registration", {returns: Schema.String},
    Effect.sync(() => current().digest));
  function checked() {
    const project = current();
    if (project.digest !== digest) throw Error("Registration changed. Start a new run.");
    return project;
  }
  const {config, dir} = checked();
  const mode = config.readonly ? "research" : config.plan ? "plan approval" : "editable";
  const answer = yield* T3.ask("launch", {
    title: "Send all " + Object.keys(config.repos).length + " repositories in " + input.project +
      " to " + providers.length + " cloud sessions (" + mode + ")? Lead " + label(input.lead) +
      ". Workers " + input.workers.map(label).join(", ") +
      ". Uses subscription quota. Automatic delivery stays off.",
    choices: ["Stop", "Start"],
  });
  if (!Option.isSome(answer) || answer.value.choice !== "Start")
    return {status: "stopped", members: []};
  checked();
  const turns = yield* Effect.all(providers.map((instanceId, i) => {
    const title = (i ? "Worker " + i : "Coordinator") + " · " + label(instanceId);
    return T3.agent(title, {
      project: input.project, title, model: {instanceId, model: "default"},
      brief: "Initialize this project. Verify all checkouts are present and list their names. Do not run repository code, edit, publish, delegate or send team messages.",
    });
  }), {concurrency: 2});
  const members = turns.map((turn, i) => {
    const id = /^Project ([0-9a-f-]{36}) · /.exec(turn.value)?.[1];
    if (!uuid.test(id) || !turn.thread.threadId.startsWith("workflow:"))
      throw Error("Missing project initialization receipt. Check the threads.");
    const state = read(join(root, "runs", id, "state.json"));
    const member = read(join(dir, id + ".member"));
    if (state.team !== config.team || member.id !== id || member.provider !== label(providers[i]) ||
        state.readonly !== config.readonly || state.plan !== config.plan ||
        !state.changes || !Object.keys(config.repos).every(name => state.changes[name] === ""))
      throw Error("Initialization needs review. No team activated.");
    return {id, threadId: turn.thread.threadId, provider: providers[i]};
  });
  if (new Set(members.map(m => m.id)).size !== members.length ||
      new Set(members.map(m => m.threadId)).size !== members.length)
    throw Error("Duplicate team binding.");
  yield* T3.step("Register interactive threads", {returns: Schema.Boolean}, Effect.sync(() => {
    checked();
    const lead = members[0].id;
    create(join(dir, lead + ".interactive"), members);
    create(join(dir, "lead"), lead);
    return true;
  }));
  return {status: "ready", mode, members, delivery: "off", next: "Send TEAM BOARD in the coordinator thread."};
}));
