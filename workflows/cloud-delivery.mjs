import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;

function authorized(input) {
  try {
    const directory = join(homedir(), ".t3-cloud", "teams", input.team);
    const read = name => JSON.parse(readFileSync(join(directory, name), "utf8"));
    const ticket = read(input.ticket + ".ticket");
    const active = read("active");
    const now = Date.now();
    return ticket.key === input.ticket && ticket.kind === input.kind &&
      ticket.threadId === input.threadId && ticket.expires > now &&
      ticket.lead === read("lead") && active.expires > now &&
      active.members.includes(ticket.to) && active.members.includes(ticket.from) &&
      (!ticket.peer || active.peers === true);
  } catch {
    return false;
  }
}

// Only the addressed ACP session can redeem this one-use local ticket.
T3.workflow("cloud-delivery", {
  version: 1,
  resumeAfter: [],
  payload: Schema.Struct({
    threadId: Schema.String,
    team: Schema.String,
    kind: Schema.String,
    ticket: Schema.String,
  }),
}, input => Effect.gen(function* () {
  if (!["assignment", "report", "question", "answer"].includes(input.kind) ||
      !uuid.test(input.ticket) || !uuid.test(input.team))
    throw Error("Invalid delivery.");
  // Journal only the decision. ACP still requires the original unspent ticket.
  const allowed = yield* T3.step("Validate ticket", { returns: Schema.Boolean },
    Effect.sync(() => authorized(input)));
  if (!allowed) throw Error("Missing, expired or mismatched delivery.");
  const reply = yield* T3.agent("Deliver", {
    thread: { threadId: input.threadId },
    brief: "Project " + input.kind + " · " + input.ticket,
  });
  return { threadId: reply.thread.threadId, ticket: input.ticket };
}));
