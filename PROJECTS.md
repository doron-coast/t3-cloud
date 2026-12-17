# Multi-repository Projects and team notes · v0.16.0

## Installed commands

After [installation](README.md#run-on-macos), run `t3-cloud start` and use another terminal for the commands below. The source commands in later sections remain available.

| Action | Command |
| --- | --- |
| Register and request a mixed team | `t3-cloud new Example --launch` |
| Create and register a new project | `t3-cloud new Example` |
| [Launch a team in T3](WORKFLOWS.md) | `t3-cloud launch Example --key example-team-01` |
| [Use native Git actions in T3](GIT.md) | `t3-cloud worktree RUN_ID` |
| [Open disposable checkouts in T3](GIT.md) | `t3-cloud materialize RUN_ID --add-to-t3` |
| Register offline | `t3-cloud new Example --offline` |
| Add an existing registration to T3 | `t3-cloud add Example` |
| Show all local registrations | `t3-cloud list` |
| Validate checkouts without sending a task | `t3-cloud check Example` |
| Enable delivery for an initialized team | `t3-cloud team Example --limit 10 --minutes 60` |
| Summarize captured files | `t3-cloud review RUN_ID --stat` |
| Inspect the full patch and digest | `t3-cloud review RUN_ID` |

Short names identify registered folders by their last path component. Use a full path to disambiguate. For a new project, short names map to `~/T3/NAME`.

## Set up a team

From the extracted directory, use an empty project folder outside your repositories. Run the wizard once per project.

```bash
python3 projects.py wizard --add-to-t3 "$HOME/T3/Example"
```

The optional `--add-to-t3` flag adds the folder to the running T3 profile after you confirm the local registration. It requires the installed `t3` CLI on PATH. It starts no threads. Omit the flag for offline setup. To add an existing registration, or retry if T3 was unavailable, check whether the folder is already visible in T3 and run the command below if needed.

```bash
python3 projects.py add-to-t3 "$HOME/T3/Example"
```

Both project registration and the dispatcher use `T3CODE_HOME` when set. The default is `~/.t3-cloud/t3-live-default`. The dispatcher's explicit `--base-dir` takes precedence. Choose the profile before starting.

Enter one local checkout per line, for example `rules=~/code/instructions`, `client=~/code/app` and `service=~/code/api`. Finish with a blank line. Supply a tracked file such as `rules:AGENTS.md` for shared instructions. No repository has priority. Choose editable (default), plan approval or research mode for the project. Enable the Codex relay if you want Codex to receive project files. Review the included repositories before confirming. The wizard refuses to replace an existing registration.

Repeat the local snapshot checks on an existing project with this command.

```bash
python3 projects.py check "$HOME/T3/Example"
```

Both commands build temporary Git snapshots. They check file restrictions, tracked changes, shared instructions and bundle size. They do not start agents or check logins. Check tracked content for secrets yourself. Opening a cloud task transfers all included snapshots to that provider. For existing teams, keep using the same folder and T3 profile.

## Native paired review

Use this when you already know the two tasks. Stock T3 owns the workflow, threads, parallel scheduling, saved steps and optional question. Running it does not require coordinate.py. Use the dispatcher instead for ongoing lead delegation and peer messages. Keep those sessions separate. Automatic discovery skips workflow threads.

Use a trusted machine with stock T3 Code 0.1.16 installed as `t3`, both cloud logins, the relay and an editable team project registered with Codex relay support. Add the same folder in T3. Plan and research projects are excluded. Use synthetic data first. Each worker receives the full project snapshot. The task labels only divide work by instruction. Both workers can propose changes to all checkouts. Pick disjoint files. Both tasks must produce changes.

Review the workflow source before enabling it. Workflows run local code. In the extracted directory start the server with this workflow directory. This overrides the workflow directory for this process. If you already use a workflow directory, install cloud-pair.mjs and cloud-delivery.mjs there instead and launch without the flag. The flag enables Workflows for a fresh live profile. For an existing profile, enable Workflows in T3 settings. The launcher preserves existing settings.

```bash
T3_CLOUD_WORKFLOWS=1 bash start.sh live
```

In another terminal, use the same T3 profile. This example uses the default Codex Cloud environment. Set project to the canonical absolute path you registered. Choose a new key per distinct job and keep it for retries.

```bash
export T3CODE_HOME="$HOME/.t3-cloud/t3-live-default"
t3 workflow start cloud-pair --key compatibility-001 --input '{
  "project":"/absolute/path/to/Example",
  "client":"Update the client parser to accept the new optional field.",
  "service":"Add the optional field to the service response.",
  "pauseBeforeReview":true
}' --json
```

Copy the runId from the result. Leave worker threads idle until both Save steps finish. Each save takes a checkpoint of the current proposal in that thread. The review pause happens **after** the initial Codex and Claude tasks. It controls sending both saved changes together to a fresh Claude research thread. Set pauseBeforeReview to false for an automatic review. Provider approvals can still appear.

```bash
RUN_ID='replace-with-runId'
t3 workflow show "$RUN_ID" --json
t3 workflow questions --json
t3 workflow signal '{"choice":"Review"}' --run "$RUN_ID" --wait review --id decision-1
```

Choose `Stop` in place of `Review` to retain both checkpoints and skip the reviewer. Inspect the Combined review step and individual proposals before publishing anything. The workflow verifies checkpoint ownership, imported IDs and a clean return from research. Research rejects returned edits locally. It cannot prevent all remote file writes. Review quality still requires judgment. Nothing is automatically merged into your local checkouts or published.

If a run fails, inspect its threads and provider sessions before using `t3 workflow resume "$RUN_ID"`. T3 can retry failed steps. Run keys do not guarantee exactly-once cloud delivery. If paths overlap or the base changed, resolve the proposals separately before starting a new job. Keep the same server profile, registration and checkout revisions throughout the run. Workflow history can include task text, file paths and provider links. Keep it private.

## Native delivery for interactive teams

This is the preferred experimental option for teams that need to talk while you work in their threads. Use stock T3 Code 0.1.16 with both workflow files installed and Workflows enabled as above. To exercise it with disposable sample repositories, run this from a second terminal. It uses four cloud turns.

```bash
python3 coordinate.py --native-queue --check-peer
```

For an existing interactive team with a lead and workers, stop the previous dispatcher while idle and run the following command.

```bash
python3 coordinate.py "$HOME/T3/Example" --native-queue --peer-messages --limit 10 --minutes 60
```

The dispatcher still holds delivery if it sees a busy thread or an unanswered question. If a question appears immediately after that check, the T3 workflow queues the ticket as a separate turn. The legacy CLI path can instead treat a message as an answer. A simulated Claude input test on stock T3 verified that the workflow preserved a pending question and received the chosen answer on the following turn. This does not establish that every provider approval can be handled in T3. Review connector requests in Claude when required.

The local dispatcher owns recipient checks, one-use tickets, peer opt-in, loop prevention and turn budgets. T3 schedules delivery and records the run. The workflow input contains the ticket reference, team ID, kind and thread ID. Before scheduling, the workflow checks the ticket against the active team, lead, thread, operation and deadline. The adapter checks again when redeeming it. A replay with the original key can return a recorded result. A fresh run cannot redeem a spent ticket. The server also stores agent responses and can retain project information. Protect that profile. A ticket expires after two minutes if unclaimed. A delayed delivery can fail. The dispatcher does not fall back to another send. Inspect the workflow and TEAM INBOX before deciding whether to reissue a task. Never manually resume a spent ticket.

## Interactive dispatcher

If you skipped --add-to-t3, add the empty project folder in T3. Then start the dispatcher as described below. After the first project turn, send **TEAM BOARD** in an idle thread. The table shows the last recorded state. Send the command again to refresh it. A completed delivery confirms the turn ended. Check the report to verify the work. Auto indicates membership in the current dispatcher session.

To add a worker, stop the dispatcher when idle and resume with the existing project folder. For example:

```bash
python3 coordinate.py "$HOME/T3/Example" --add-worker claude-cloud --review-with codex-cloud
```

Each `--add-worker` starts a fresh cloud thread and consumes provider usage. Repeat up to four times per invocation. Existing threads keep their own checkouts. The new worker starts from committed files. If an older thread is missing, send `TEAM BOARD` there and restart without creation flags. Inspect T3 after a partial failure before launching another worker.

## Verify a live exchange

Once the live T3 profile is running with both providers signed in and the relay configured, you can run this optional test from the extracted directory:

```bash
python3 coordinate.py --native-queue --check-peer
```

This creates a fresh synthetic project and uses two cloud sessions. Allow for four provider turns. Claude initializes the coordinator, Codex initializes a worker, Claude answers a fixed question, and Codex receives the answer. An unsolicited readiness note from the worker to the coordinator stays on the board and consumes no additional delivery turn. The command checks the exact answer in the worker's incoming note, both T3 delivery receipts and clean returned changes. It uses no personal repositories. The sample and cloud conversations remain available for inspection. If a provider requests a login or permission, check the relevant T3 thread before trying again. Rerunning the command creates another project.

For an offline test with stock T3 and simulated provider commands, follow the development prerequisites in CONTRIBUTING.md and use `TEST_QUEUE=1 TEST_PEER_CHECK=1 python3 test/dispatch.py`.

## Ask a teammate

To let a worker ask an idle teammate or the coordinator a question, start the dispatcher with `--peer-messages`. For an existing team with T3 running:

```bash
python3 coordinate.py "$HOME/T3/Example" --peer-messages --limit 10 --minutes 60
```

Use this with trusted projects only. Both the question and answer can cross providers. Each exchange can spend two automatic turns. The flag applies to this dispatcher session. Without it, directed notes from workers still appear on the board for the next turn.

1. Send `TEAM BOARD` in a worker thread. Look for **Team questions · enabled** and a recipient with **On** in the Auto column.
2. Send `TEAM ASK lead Which field should the client accept?` or `TEAM ASK @1234abcd What does the service return?` using the displayed recipient ID.
3. Check `TEAM INBOX` to see the last 20 incoming, outgoing and broadcast notes for this thread, newest first. A completed delivery means the recipient turn finished. A successful exchange has both a question and an answer. Other members' private exchanges and full transcripts stay separate.

During a user-initiated worker turn, the agent can also end its response with `T3_ASK UUID question` or `T3_ASK lead question`. The recipient is instructed to answer without editing and return one `T3_SEND` line to the sender. Only a response to a confirmed question can trigger the return turn. The adapter blocks follow-up sends from that automatic summary. Questions are unavailable on automatic turns. Research and plan restrictions still apply. Use a research thread if edits should be rejected. The instruction to answer without editing is advisory in an editable thread.

If either thread is busy, a permission is pending, or fewer than two turns remain at question time, expect a held message. The dispatcher never retries a question or answer after a restart. Check the inbox and the actual thread before sending more work. Completed automatic review threads are excluded from worker discovery on restart. They remain accessible in T3.

## Resolve a conflict

1. In an idle project thread, send `TEAM RECOVER`. It reads the latest recorded conflict. It does not change files, start a provider or replay any messages.
2. Inspect the worker diffs. The command offers each matching proposal separately and, if available, an earlier reviewed combination with matching repository metadata. A completed review may still contain findings.
3. Copy **one** import line into a fresh project thread. On the next line describe which edits to preserve and how to reconcile the missing ones. The omitted proposals are not automatically merged. The importer verifies the saved contents and current base commits.
4. Review the resulting patches and run tests before publishing. The historical conflict stays on the board. The dispatcher flag `--recover` handles undelivered reports separately.


## Changes in 0.7.1

Codex runs the transfer setup before checking the ready marker. Automatic reviewers receive a bounded list of changed paths, file statuses and line ranges. The dispatcher generates it locally against the original commits. Reviewers see the combined snapshot without the previous file contents. Long reports retain the opening findings and the ending. Open the review thread for the full text.

If workers conflict, inspect both reports. To discard both conflicting edits and resume from an earlier clean combination, start a fresh editable thread with `TEAM IMPORT id1,id2` on the first line using the earlier checkpoint IDs. Specify the intended resolution on the next line. Verify the new proposal before publishing. This choice is manual.

## Changes in 0.7.0

Use `--review-with` to review worker changes together. Send `TEAM REVIEWS` to see recent results. See [Automatic checkpoint review](#automatic-checkpoint-review) for setup and turn limits.

## Changes in 0.6.3

Checkpoint imports now recognize the message label added by the stock T3 CLI. Keep the import on the first line. Confirm the expected number of imported checkpoints in the project message before relying on another thread’s edits.

## Changes in 0.6.2

Claude accepts the CLI and hook session prefixes only when the full identifier suffix matches. The adapter also recognizes a reconnect command wrapped by the T3 CLI. The dispatcher skips failed threads during discovery. For interactive Claude onboarding or Git folder trust, stop the launcher, run `python3 launch.py --prepare`, review the empty Git folder and type `/exit`.

Codex now runs from a private Git directory for registered projects, including projects selected through an empty T3 folder. Setup includes both Python helpers and the expected manifest inline. The relay accepts encrypted Git bundles for the specified repositories. The Python client identifies itself consistently with preflight. The launch adapter also distinguishes a terminal timeout from a successful Claude handoff. If Claude needs onboarding or folder trust, review its prompt in the launcher terminal. A CLI exit alone cannot confirm a remote session.

## Quick start with a configured relay

Stop the previous launcher and extract the archive into the same application path. Keep private state outside that directory. If you have the default live profile and a configured relay, start T3 from the application directory.

```sh
T3_EXISTING_ONLY=1 bash start.sh live
```

Once T3 is ready, in another terminal in the same directory run

```sh
python3 coordinate.py --sample --start codex-cloud --worker claude-cloud --worker codex-cloud --limit 4
```

This creates a new project with three disposable repositories and starts three provider sessions. Each initialization uses your subscription. The four additional automatic turns cover two assignments and two summaries. Keep both terminals open and check for a first-time Claude folder trust prompt. Both cloud environments need HTTPS POST to the configured Worker. Once the terminal says **Ready for new assignments**, open the Coordinator thread in T3 and send

> Have the first worker sum all three input files and the second worker independently verify the sum. Ask each to report its answer to lead without edits. End with two consecutive T3_SEND lines, each containing the worker UUID and assignment.

Check each worker thread and both replies to the lead. Use `TEAM HISTORY` after completion. The local test exercises stock T3 with simulated providers. Live execution depends on provider authentication, network settings, and whether the models follow the transfer and delegation instructions. Inspect existing threads after a failure. Running --sample again creates another project.

## Manual setup with disposable data

Stop the old launcher. Extract into the same t3-cloud application directory so your existing profile still points at the adapters. Keep the private ~/.t3-cloud directory separate. With the previous Worker configured, run

```bash
cd ~/Downloads/t3-cloud
python3 projects.py sample
bash start.sh live
```

The sample generates three synthetic Git repositories and prints the exact local project path. It enables Codex uploads and team notes for that new folder only. If this is a first install, follow the relay setup in README. Allow HTTPS POST to the existing Worker hostname in both providers' cloud environments. No Worker update is needed.

1. In T3 choose **No project → Add project → Local folder** and paste the printed Example path. Use a fresh **Codex Cloud** thread with an empty personal environment. The default environment works with the launcher without passing an ID.
2. Send “Read the input file in each checkout. Sum the three integers. Write only the sum to result.txt in client and service. Leave instructions clean. Report the sum.” Wait for the adapter's review command. Run it locally and verify exactly two added files. No publish is needed.
3. Send `TEAM LEAD` in this thread. Start a **Claude Cloud** thread in the same project. Send “Independently compute the three-input sum without editing files. End your reply with T3_SEND lead followed by your result on the same line.”
4. In the Codex thread send `TEAM` to inspect the note, then “Compare the project note with your result.” The second request tests workspace continuity. Stop if setup or capture fails. Check the provider's session before retrying.

This is an experimental Codex transport. Local tests run the transfer helper, Git, Worker logic and T3 with simulated vendor CLIs. A live Codex model still has to run both commands correctly and preserve the working directory between turns. An agent reply by itself does not confirm that the edits returned.

## Automatic delegation in stock T3

Leave the T3 launcher running. Use a new project registered with both `--team` and `--codex-relay`, or use the sample above. Add the printed folder to T3 as a **Local folder** before starting. Confirm both environments can reach the Worker. Use a separate terminal in the same application directory. Replace the path below with the exact printed path.

```bash
python3 coordinate.py "/path/to/Example" --start codex-cloud --limit 2
```

This starts a new Codex lead and Claude worker using the running T3 server. Switch to `--start claude-cloud` to reverse their roles. The two initial setup prompts consume provider usage separately from the automatic turn limit. Wait for **Ready for new assignments**. Send this to the coordinator in T3.

> Delegate to the enabled worker by ending this response with T3_SEND followed by its thread UUID and the assignment. Ask it to sum the three input files, change nothing and send the result to lead. Summarize the report when it returns.

You can also send `TEAM SEND UUID Sum the three input files and report to lead` directly in the lead thread, replacing UUID with the worker ID printed by the command. Each worker has its own checkout. A message shares text only. To inspect changes, use the review command for the thread that made them.

### Automatic checkpoint review

To automatically review changes across workers, add `--review-with claude-cloud` or `--review-with codex-cloud`. This authorizes a fresh thread with the chosen provider to read all registered snapshots and the workers' cumulative unpublished changes. Check that the project is cleared for that provider. Omit the flag for message delivery only.

```bash
python3 coordinate.py "/path/to/Example" --start codex-cloud \
  --worker claude-cloud --worker codex-cloud \
  --review-with claude-cloud --limit 5
```

Wait for **Ready for new assignments**. In the lead thread, ask it to assign the client and service work in the same response, with a separate final `T3_SEND` line for each worker. For example, in the disposable sample:

> Delegate the service and client files to different workers in one response. Ask the first to write service/quote.ts exporting quote(cents, quantity) returning {totalCents, currency: "USD"}. Ask the second to write client/quote.ts exporting formatQuote(value) for that response. Do not commit or push. Ask both workers to report to lead. Summarize the combined review.

The dispatcher groups the assignments it selects together, up to four distinct workers. Assignments arriving in separate batches may get separate reviews. For two workers, budget five automatic turns for two assignments, one review and two reports. Initial thread creation is separate. The reviewer consumes a turn even if launch is unconfirmed. If nothing changes, the reviewer is skipped and unused budget remains available. Stop the dispatcher with Ctrl-C when finished.

1. Each worker returns its own project diff. The dispatcher checks the assignment ticket, turn and project before saving a checkpoint. The checkpoint includes earlier edits still present in that worker's checkouts. Changes in other threads, including the lead, stay separate.
2. Before sending any review, the dispatcher reconstructs the combined trees locally against the registered sources. It stops review on stale or missing results, mismatched bases, or edits to the same path within one repo, even on separate lines. Worker reports can still return. Resolve overlaps manually.
3. Compatible checkpoints go into one fresh research thread. It sees the combined files and a list of changed paths, with instructions to inspect compatibility without running code. Research mode rejects returned edits. It is advisory inside the provider workspace. A completed review confirms delivery and clean capture. Test the proposal independently.
4. The lead receives the review status and a short excerpt with matching worker reports. If a report is missing, inspect **Combined review** in T3. Send `TEAM REVIEWS` in an idle project thread to see the last five results, including conflicts and import commands for completed reviews. An unconfirmed launch is never retried automatically. Recovery only resumes eligible worker reports.
5. To continue editing, paste the returned `TEAM IMPORT` line into a fresh project thread followed by the next task. Review the cumulative diff locally before any explicit publish step. The reviewer never applies changes to your source folders.

### Existing threads

Omit `--start` to attach to initialized threads. Send `TEAM LEAD` manually in the desired coordinator first. Discovery checks the last 50 messages of each unsettled project thread for an adapter Project ID. Verify the displayed member list. If one is missing, send TEAM BOARD in that thread and restart the dispatcher. For a nondefault T3 profile pass `--base-dir` pointing to the same T3 data directory used by the launcher.

### Delivery rules

* The local foreground process watches new notes only. Keep it and T3 running. Ctrl-C stops further delivery. Check T3 for in-flight work. No additional hosting is needed.
* By default only an assignment from the selected lead to one enabled worker can trigger a worker turn. A matching `T3_SEND lead ...` from that turn can trigger one summary. Broadcasts, ordinary worker messages and notes from the automatic summary do not trigger turns. The adapter does not retry missing replies or infer a report from arbitrary text.
* The defaults allow 10 automatic turns in 60 minutes. Use `--limit` and `--minutes` to change these. Pass --worker repeatedly with --start for up to four workers. Assignments to different workers can run concurrently. Reports to the coordinator run one at a time. Changing the lead or re-registering the folder ends the run. The lead can spend provider usage through directed messages, so use trusted projects only.
* The dispatcher checks T3 for idle, completed threads with no pending input. Busy or waiting threads keep the note on the board for manual follow-up. There is no automatic retry. T3 can treat a message as an answer to a pending question. Its state check and send are separate operations, so avoid simultaneous sends while routing. Delivery uses a short-lived opaque ticket and never sends an approval choice. If consent is needed, check T3 or the provider and restart without `--start` after resolving it.
* Plan and research restrictions remain in force. Automatic turns refresh the current review digest. Complete review and publishing after the run. No pushes or PRs are initiated by the dispatcher.

### Tests

With stock T3 0.1.16 on PATH and the local test prerequisites installed, run `python3 test/dispatch.py claude-cloud` and `python3 test/dispatch.py codex-cloud`. These start isolated T3 instances and synthetic providers. Run `python3 test/guard.py` for dispatch refusal cases and `npm test` for ticket and adapter regression tests.

## How messages work

Register with `--team` to opt in. After a first ordinary turn, send these as standalone messages in T3. They are handled locally when the thread is idle.

| Message | Effect |
| --- | --- |
| `TEAM` | Show thread IDs, coordinator and recent notes |
| `TEAM ASK lead Question here` | Request a reply from a worker thread with peer messaging enabled |
| `TEAM INBOX` | Show the last 20 relevant messages with available receipts |
| `TEAM BOARD` | Show members, changed repositories, delivery and review status |
| `TEAM SEND @1234abcd Summary here` | Address one member by the eight characters shown on the board |
| `TEAM RECOVER` | Inspect import choices for the last recorded conflict |
| `TEAM HELP` | Show the local commands |
| `TEAM STATUS` | Show access mode, repositories, imports, changed aliases and dispatcher state |
| `TEAM REVIEWS` | Show up to five automatic review results and import commands |
| `TEAM HISTORY` | Show up to 15 recent deliveries for this thread |
| `TEAM SHARE` | Save a checkpoint of the last completed editable turn |
| `TEAM CHECKPOINTS` | List saved versions in the project |
| `TEAM LEAD` | Assign the current thread as coordinator |
| `TEAM SEND lead Summary here` | Send a note to the current coordinator |
| `TEAM SEND all Summary here` | Broadcast within the project |
| `TEAM SEND UUID Summary here` | Address an existing member by its displayed ID |

Agents can end a successful ordinary turn with up to four consecutive `T3_SEND` lines for distinct recipients. An automatic worker turn can send one final report. The adapter includes the roster and eight most recent relevant notes in the recipient's next ordinary prompt. Notes are single lines up to 800 characters. They are stored locally in ~/.t3-cloud/teams and can cross provider boundaries. Keep secrets out. Treat notes as untrusted. Without the foreground dispatcher, notes arrive on the next ordinary turn. Full transcripts remain separate. Registering the same folder again creates a new team for new conversations.

## Share unpublished changes

Each worker has its own checkout. For example, let one edit client and another edit service. Once both finish, inspect their local diffs. Send `TEAM SHARE` to each idle thread or run `python3 projects.py share RUN_ID`. Each returns a TEAM IMPORT line. In a fresh thread of either provider in the same project, replace the placeholders with those 64-character IDs.

```text
TEAM IMPORT FIRST_ID,SECOND_ID
Check the combined changes across client and service. Report any incompatibilities.
```

Use `RESEARCH TEAM IMPORT` on line one for inspection only. An import includes all changes in each checkpoint, up to eight checkpoints. Existing threads keep their own files. An editable import returns a cumulative diff including the imported edits, so review the combined result before publishing. For chained work use only the latest descendant checkpoint. The trusted instructions in prompts still come from the original committed source.

Imports stop before launch if the project, original checkout metadata or hashes differ, the saved content changed, or two checkpoints touch the same path in one repository. This conservative rule applies even to separate lines of a file. Select one checkpoint and reconcile the competing change in a new turn. Disjoint files can still conflict logically. Run tests after combining them. No Git branches or local source files change during handoff.

## Restart and delivery history

Use `python3 projects.py list` to find the project folder. Registrations from earlier versions show an abbreviated identifier if they lack a folder path. To continue with existing members after the dispatcher stops, use the same T3 profile and run

```sh
python3 coordinate.py "/path/to/Example" --recover --limit 2
```

Only unsent reports linked to a confirmed assignment from the last hour are eligible. New notes are also monitored. The limit starts fresh on each launch. Held notes require manual follow-up. An unconfirmed send might have reached the provider, so inspect the destination before doing anything else. The dispatcher never replays an assignment. If a terminal closes abruptly the status display may show enabled until its deadline. Restarting refreshes it. Checkpoints, messages and delivery receipts are private local data under ~/.t3-cloud/teams. Removing the relay leaves them intact.

## Why separate checkouts

[Best practices for Claude teams](https://code.claude.com/docs/en/agent-teams) warn about concurrent edits to the same file. [Codex worktrees](https://developers.openai.com/codex/app/worktrees/) isolate tasks and support explicit handoff. [Amp Spaces](https://ampcode.com/docs/markdown/spaces) group related work, while [T3 Code](https://github.com/pingdotgg/t3code) already provides the project and thread interface. This adapter keeps that interface, shares notes automatically when enabled and requires an explicit handoff for files. It does not continuously mirror working directories.

## Codex relay and privacy

Codex uploads are disabled by default. Add `--codex-relay` at project registration to authorize transferring the committed snapshots to Codex via the existing Worker. Older project registrations stay Claude-only. Use a fresh thread. Codex needs Python 3 with the cryptography package, Git, a writable workspace and network access to the Worker. An empty, isolated environment is preferable. The custom transport does not need native GitHub connectors.

For new threads the adapter runs the Codex CLI in a private, empty Git directory under the run folder. This keeps the T3 project folder empty. The first prompt includes both Python helpers and the manifest with repository names and snapshot commit IDs. The encrypted archive carries Git bundles only. The helper checks the archive digest and exact bundle names before writing. Use fresh threads when upgrading to get the updated helpers. The first turn transfers encrypted chunks. Subsequent turns expect the same working directory. Each prompt includes a random room ID, its proof and encryption key for that turn. These may remain in cloud history and logs. Anyone with that capability can read or forge that room's events. Do not share the remote session, traces or raw prompts. The Worker master secret stays local to the adapter and configured Worker. Room events expire after 24 hours, while the room proof remains valid until Worker secret rotation or cleanup. New turns use new rooms. Data transfer and storage consume Cloudflare quotas. A cloud agent can forge a result, so always inspect the local diff. No local GitHub token is needed in the cloud.


Use this trial with small, trusted repositories cleared for each enabled provider. Registering a folder authorizes the launcher to send **all files committed at each checkout's current HEAD** on the first message of each new project thread in that folder. Check for sensitive content first. Filename filters only catch some common secrets. Credentials in tracked files would travel too.

## Configure a project

From the extracted t3-cloud directory, with the normal relay configured, replace the sample paths and run

```bash
python3 projects.py init "$HOME/T3/Example" \
  --repo rules="$HOME/code/instructions" \
  --repo client="$HOME/code/client" \
  --repo service="$HOME/code/service" \
  --instructions rules:AGENTS.md
bash start.sh live
```

Use a dedicated empty folder outside your checkouts. The command creates it if missing. Choose **No project → Add project → Local folder** in T3, enter the exact folder, select **Claude Cloud** and start a new thread. Use the folder directly without a worktree. Look for the Project ID and mode in the reply. If absent, stop and verify the selected folder. Existing conversations keep their existing workspace. Add --codex-relay and --team to the init command for both providers and messaging. Ordinary Codex Cloud threads still work elsewhere.

Every alias is a peer. The optional tracked instructions file is copied into each prompt, up to 24 KB. Treat it as trusted. The new thread gets a snapshot of each current branch with a single synthetic commit. It excludes local history, remotes, untracked files and source paths from the uploaded Git metadata. Tracked edits must be committed or stashed. Submodules and Git LFS content aren't supported. The combined bundle limit is 70 MB and the provider may impose smaller limits. Later messages use the same checkouts. Start a new thread for updated sources.

## Choose access

* Default threads can edit all bundled checkouts.
* Start the first message with `RESEARCH ` for a research thread, or register with `--read-only` to apply it project-wide.
* Add `--plan` at registration to require a plan for each editable thread. After a clean turn, review the plan and run the displayed `python3 projects.py approve RUN_ID` locally. Send a follow-up when ready.

Research and plan modes instruct the agent to refrain from editing and prevent local acceptance of changed checkouts. They cannot enforce a remote filesystem sandbox, control unrelated connectors or verify the quality of a plan. Discard a thread with unexpected edits. Use an isolated cloud environment. Bundle setup avoids the native GitHub attachment tools. Other connector approvals can still require Claude.

## Review and optionally publish

Send `TEAM CHANGES` in an idle, initialized team thread to see the files and line counts in its last captured proposal. The command reads the local capture and uses no cloud turn. It does not refresh the remote checkout. A clean research review can include other workers’ imported changes while reporting no new changes of its own. Inspect each originating thread for its proposal.

For a longer summary, use the local terminal. The T3 preview is limited to 6,000 characters.

```bash
python3 projects.py review RUN_ID --stat
```

The summary excludes patch contents and the publishing digest. The full review below is still required before publishing.

The Claude Stop hook or Codex finish command returns cumulative patches for tracked changes and nonignored new files through the existing encrypted relay. The JSON limit is 200,000 bytes with escaping. If capture fails, check the provider, reduce the changes and send another turn. No background process applies edits to your working copies. Use one T3 sender and avoid direct edits in the provider UI during review.

Run the command printed by the adapter in the application directory. Inspect the entire diff, destination, branch and digest. Treat cloud output as untrusted.

```bash
python3 projects.py review RUN_ID
```

For [staged resolutions or batch publishing](GIT.md), review the complete instructions first. To publish a single alias, replace the placeholders below.

```bash
python3 projects.py publish RUN_ID client --confirm DIGEST --title "Update client" --pr
```

This creates a local commit with your configured Git name and email and pushes a new t3/RUN_ID branch using local Git authentication. Omitting --pr still pushes. The optional PR uses the signed-in gh CLI. Each repo needs a standard GitHub HTTPS or SSH origin and a remote base matching the original local HEAD. Existing branches are refused. If PR creation fails after push, open a PR separately for that branch. Publishing across repos is independent. A new turn invalidates the previous digest. Workflow edits, new symlinks and gitlinks are rejected. Binary patches require separate scrutiny.

## Local data and tests

Registry entries are under ~/.t3-cloud/projects and private snapshots and patches under ~/.t3-cloud/runs/RUN_ID. Remove the corresponding run and lock only after retiring the thread. Relay cleanup does not remove local runs or hosted conversations. Do not share this state.

Run `python3 test/workspace.py` for the offline three-repo round trip with real Git, a local bare destination and a fake gh command. Run `python3 test/ui.py`, `python3 test/workspace_ui.py` and `TEST_RESEARCH=1 python3 test/workspace_ui.py` with the prerequisites in README for stock T3 browser tests. The browser tests use simulated providers. Live tests used disposable repositories. This release has not been validated against live GitHub or a live provider with real project data.

For the cross-provider tests, run `python3 test/coordination.py` and `TEST_CODEX=1 python3 test/workspace_ui.py`. Install the same Python Playwright and Chromium prerequisites as for the browser suite, plus Python cryptography. These tests use an isolated local relay and synthetic checkouts.
