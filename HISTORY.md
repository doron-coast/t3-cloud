# Earlier versions and test history

These notes describe the releases tested at the time. See [the current guide](PROJECTS.md) for setup and supported workflows.

## Review changes in 0.13.0

Send `TEAM CHANGES` in an idle team thread to see the last captured file summary. For the same overview in Terminal, run `python3 projects.py review RUN_ID --stat`. [Full local review](PROJECTS.md#review-and-optionally-publish) still supplies the digest needed to publish.

For a live development test, Claude Cloud implemented the CLI summary while Codex Cloud wrote its integration assertions against the same source release. Both changes passed together in a disposable clone. Local checks covered binary files, deleted files, long paths and terminal escaping. The in-thread command was checked against both live captures and in a stock T3 browser test with simulated providers.

## Project registration and delivery in 0.12.0

[Register a project and add it to T3](PROJECTS.md#set-up-a-team) with `python3 projects.py wizard --add-to-t3 "$HOME/T3/Example"`. The native delivery workflow checks local authorization before scheduling a peer turn. Keep all workflow files and adapters at the same version. Stop active dispatchers before updating and restart T3 after updating.

A live Linux test on stock T3 Code 0.1.16 ran Codex Cloud and Claude Cloud concurrently on synthetic client and service tasks. T3 restored the review question after a complete server restart. Each step finished in one attempt. A fresh Claude research thread read both proposals and returned a clean checkout. Applying the saved patches to disposable clones passed ten round trips and eight invalid-input tests. The original three repositories stayed clean. The test used an isolated profile and temporary room proofs in place of a deployment secret. No GitHub pushes were performed. This test does not establish exactly-once delivery or eliminate provider approval prompts.

A second live project exercised the native queue. The test issued a fixed question from the Codex worker via TEAM ASK. Claude answered and the original Codex thread received the exact response. T3 recorded one validation and one delivery for each direction. Both checkouts returned clean. Neither test needed a Claude approval after setup. Native connector permissions remain separate.

[Earlier versions and test history](HISTORY.md)

## Interactive delivery in 0.11.0

Launch with `T3_CLOUD_WORKFLOWS=1 bash start.sh live` after completing the setup below. Enable Workflows manually on an existing profile. Use [native delivery](PROJECTS.md#native-delivery-for-interactive-teams) to queue team messages through stock T3. The dispatcher still manages permissions, turn limits and recipient selection. The original CLI transport remains available when the flag `--native-queue` is omitted.

The queue passed simulated question, parallel worker and review tests on T3 Code 0.1.16. Git publishing tests used two local bare repositories and a simulated GitHub CLI. Missing gh now blocks a requested PR before push. After a successful push with an unconfirmed PR, check the remote branch before creating a PR separately. Live provider verification is pending.

## Native T3 workflows in 0.10.0

Use [native paired review](PROJECTS.md#native-paired-review) for two predefined tasks. Stock T3 runs Codex and Claude concurrently and saves both proposals. It can pause before sending both to a fresh Claude research thread. This path needs no dispatcher. Keep using the dispatcher for interactive coordination.

The integration test uses stock T3 Code 0.1.16 on Linux, simulated provider CLIs, a loopback relay and disposable repositories. It checks a server restart with an outstanding question, repeated start with the same key, combined review and stopping before review. This workflow has not been verified against live providers.

## Worker questions in 0.9.1

Start the dispatcher with `--peer-messages` for [worker questions](PROJECTS.md#ask-a-teammate). Use `TEAM ASK lead` followed by your question, or replace `lead` with a short recipient ID from `TEAM BOARD`. Use `TEAM INBOX` for recent messages, delivery status and reasons for held requests. Existing dispatchers keep their previous behavior unless you enable the flag.

A live stock T3 Code 0.1.16 run used the 0.9.0 adapter with isolated test room credentials, a separate profile and disposable repositories. Codex asked the Claude coordinator a question and received the exact expected answer. After restarting the dispatcher and adding another Claude worker, Codex asked that worker a different question. The correct answer returned, both workers saw the exchange in their inboxes and the coordinator inbox excluded it. All four receipts completed. Returned changes and original checkouts were clean. The test needed no provider approval after setup. Native connector permissions remain separate.

Version 0.9.1 adjusts the standalone check for a worker that volunteers a readiness note during initialization. It leaves the note on the board and still rejects unexpected requests. This change is tested locally with simulated providers.

## Projects in 0.8.0

Use the [setup wizard](PROJECTS.md#set-up-a-team) to check repositories locally. Send `TEAM BOARD` in an initialized thread to see the project inside stock T3. Address a member by its short ID, inspect conflict recovery options with `TEAM RECOVER`, or add workers to an existing coordinator with `--add-worker`. This release uses chat commands and a local dispatcher. It requires no T3 fork.

Stock T3 Code 0.1.16 on Linux displayed the board in Chromium and completed a cross-provider research handoff with simulated provider CLIs. Dispatcher tests preserved the coordinator when adding a worker. Local tests restored both sides of a Git conflict independently. These 0.8.0 checks used synthetic repositories. See [workflow tests](CONTRIBUTING.md#project-workflow-checks).

## Verification for 0.7.1

A live stock T3 Code 0.1.16 exercise used the 0.7.0 workflow with isolated test rooms and disposable repositories. The first Codex attempt checked readiness too early. The operator restarted it with explicit setup ordering. A Claude coordinator delegated to Claude and Codex workers. A fresh Claude reviewer identified a mismatch between the service wire field and client parser, and the finding reached the coordinator. In a second round the dispatcher flagged conflicting edits to the same file. The operator selected the earlier clean checkpoints and specified a resolution for a fresh Claude thread. Strict TypeScript checks and four Node tests passed after recovery. Original checkouts stayed clean. Nothing was published.

Version 0.7.1 clarifies startup order and improves the review context and report excerpt. These changes passed local checks, including a parallel review on stock T3 with simulated providers. The revised package has not had another live run.

## Verification for 0.7.0

Version 0.7.0 adds [automatic checkpoint review](PROJECTS.md#automatic-checkpoint-review). The dispatcher can open a fresh research thread after checking worker proposals together locally. Publishing remains manual.

Stock T3 Code 0.1.16 with simulated vendor CLIs ran the handoff with one worker and with two parallel workers. The combined review reached the coordinator. Separate guard tests blocked overlapping files, stale captures and insufficient review budgets before provider launch. A local replay split the earlier TypeScript patches by repository, rebuilt them together and passed all 17 tests.

## Earlier live checks

A live Claude Cloud thread added a TypeScript quote service and a client formatter in separate disposable repositories. The test harness reviewed the patches, explicitly saved a checkpoint and started a fresh Codex Cloud thread with that checkpoint via stock T3. Codex added tests in both repositories. The combined patches applied cleanly to fresh clones and preserved both implementations byte for byte. All 15 returned tests and two independent integration tests passed locally on Node 24. The instructions repository and original working trees stayed clean. No changes were published.

Stock T3 Code 0.1.16 was tested on Linux with simulated Claude and Codex commands and a loopback relay. The browser test selected a project, saved a Codex checkpoint and opened its contents in a new Claude research thread. The dispatcher test assigned two workers concurrently, stopped at the turn limit and delivered both reports after restart. Additional tests exercised real Git snapshots, conflicting files, altered checkpoints, permission handling and local publishing to a disposable bare repository.

A live Claude Cloud coordinator in stock T3 assigned a task to a live Codex Cloud worker. The worker read inputs across three synthetic Git checkouts and reported their sum. The coordinator returned the expected total. Both delivery receipts completed and all six checkouts were clean. This snapshot workflow required initial Claude CLI folder trust and no Claude web approvals. Native connector confirmations are separate.

The test used an isolated adapter profile with temporary, pre-authorized rooms. The first launch exposed different session ID prefixes in the CLI and cloud hook. After correcting the comparison, the test reconnected to the same session. The first reconnect also sent an extra turn because of the T3 CLI wrapper. The wrapper fix, failed-thread filtering and additional Git bundle validation were tested locally. The complete release archive has not been rerun against both live providers. See [Contributing](CONTRIBUTING.md) for reproducible tests and packaging.

## What the earlier live test covered

Four real Claude Cloud sessions ran through stock T3 Code 0.1.16 on Linux using disposable Git repositories. The first launch used a random temporary path. The next used a new fixed private path and required folder trust in the CLI. Two subsequent launches on that path proceeded without a terminal confirmation. No Claude web approvals were needed in these four sessions.

| Run | Result |
| --- | --- |
| Picker | T3 sent Gold. A follow-up read Gold from client and service. The combined SHA-256 prefix was a0eef095c4d7. |
| Isolation | A fresh thread started with no previous result files. Read, Write and Edit left AMBER in client and SILVER in service. Instructions remained clean. |
| Return path | The first hook returned empty data. A follow-up from the launcher root returned two Git patches. Both applied to fresh local test clones and produced 10515 and 5342. Instructions stayed at 740. |
| Permissions | A test-only rule required confirmation for Write. T3 allowed one write and denied another. A separate shell check found only the allowed file, with exactly six bytes. |

The packaged version resolves diff paths relative to the hook file. That change was tested locally from a different directory. The test-only Write rule is absent from normal launches. The cloud sessions used isolated relay rooms and a live Claude CLI. Codex was simulated in browser regression tests. No real GitHub repositories, pushes, PRs, production branch rules or mobile clients were tested. A connector can still require a human response in Claude.


## Optional diagnostics and previous experiments

### Claude project setup experiment

In a fresh Claude Cloud thread, send one line such as `PROJECT TEST example/api example/web`. Use 1–8 trusted GitHub repos with unique directory names. Confirm the list in T3. This starts one scratch cloud session and sends only a generated setup task with the selected names. The test intentionally replaces the prompt, so send other instructions on later turns.

The PermissionRequest hook can return a single allow decision per repo for read attachment and then for registration at /home/user/REPO after checking its Git origin. Approval expires after ten minutes or on a normal Stop or StopFailure. If the provider skips the first hook, registration needs manual approval. Other requests fall back to native permissions. The agent may see a native prompt if the provider requires it. The hook log describes a decision, not provider acceptance. Verify branch, commit and registration for each repo and check for unexpected prompts.

Use trusted disposable repositories only. Registration can load project instructions, skills and plugins. This experiment runs in a writable VM and is not an enforced read-only environment. It does not ask for push or check_repo_access. No credentials are copied from your Git configuration. Repository names appear in the thread history. This does not persist a T3 project or change Codex behavior.

### Single-check diagnostic (0.2.7)

Start a **new** Claude Cloud thread and send only `TRACE CHECK owner/repo` for one trusted GitHub repository. This replaces the prompt with a request for one check_repo_access call. Use Allow once in T3 after inspecting the arguments. This diagnostic thread returns the complete unchanged tool input with an allowed decision for the matching check only. It writes no permission rules. If the same request immediately recurs without a new observed PreToolUse, the adapter defers to Claude for manual review. It never automatically approves a repeat. Close the test thread when done.

Share only the lines beginning with “Trace ·” plus whether Claude required native confirmation and whether the check completed. Tool arguments and repository identifiers are still visible in normal T3 history and the cloud session. Trace lines show no raw arguments, tool IDs, server names, credentials or rule contents. Comparison tags are keyed per session. “Changed” compares each request to the first request within the turn. “Shape” compares top-level field names. “Unexposed” means the hook did not carry a boolean in the tested metadata field. The official flag is on the MCP tools/list entry and is not documented as a hook input.

A receipt indicates that the cloud-side code verified the signed response and wrote its JSON. It cannot prove that Claude applied it. Follow-up requests can be reauthorization or retries. Pre/post IDs describe the outer tool lifecycle. They cannot count internal connector attempts or prove why a request was raised. A missing event can also indicate relay loss.

[Anthropic hook contract](https://code.claude.com/docs/en/hooks#permissionrequest-decision-control) · [MCP user interaction flag](https://code.claude.com/docs/en/mcp#require-approval-for-a-specific-tool) · [Exceptions to automatic approval](https://code.claude.com/docs/en/permission-modes#actions-no-mode-auto-approves)

