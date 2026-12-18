# Claude Cloud and Codex Cloud for stock T3 Code

Use one T3 Code project to work with Claude Cloud and Codex Cloud across multiple repositories. Each thread works in an isolated snapshot. You can message the workers directly, share checkpoints and request a combined review. Review and publish with T3’s Git controls or use the optional batch command. T3 stays unmodified.

This open-source prototype uses your own provider subscriptions, local CLI sign-ins and a personal Cloudflare Worker and D1 database. Live tests consume provider usage. Use trusted synthetic data and keep the T3 profile private. Some connector approvals still require Claude. Local commands and configuration are part of the trust boundary.

## Use your existing T3 profile

This preview runs the adapters and team routing under stock T3. Your Mac still runs T3 and the official CLIs. Cloud sessions run the coding tasks. The relay carries messages and project data. Keep the T3 server running during an exchange. Closing a window may leave the server running.

With a working relay and trusted Claude launch folder, quit T3 including its background server. Use the same account, Node.js 22.13+, Python 3.11+, Git and installed `t3`, `claude` and `codex` commands. From this source directory run once:

```bash
python3 install.py
~/.local/bin/t3-cloud desktop install
```

The default profile is `~/.t3`. If your T3 server uses another profile, set `T3CODE_HOME` to its absolute path for every desktop command. The installer backs up existing settings locally, adds both cloud providers and enables Workflows. It leaves built-in providers and other settings alone. If workflows are disabled and the directory already contains files, review them before enabling Workflows in T3. Keep the profile and its backups private.

Open T3 normally. Choose **Claude Cloud** or **Codex Cloud** in the provider picker. Use **Settings → Providers** for sign-in. You can close the setup terminal. Skip the isolated launcher below.

For a new multi-repo project, run `~/.local/bin/t3-cloud desktop new Example` once with T3 open. Enter trusted checkouts and enable Codex snapshot transfer for a mixed team. For an existing registered project, open its registered folder in T3. Registration and team state are shared across profiles, so avoid running two profiles against the same project. Chat history stays in the original T3 profile.

1. Send `TEAM START` in a cloud thread of a fresh team project. Choose **Start** in T3 Workflows for a Claude lead and a Codex worker. You can message either thread directly.
2. Optionally send `TEAM ROUTE` and choose **Enable** in Workflows within ten minutes. This allows cross-provider assignments, reports and peer questions for the interactive team. It uses subscription quota for up to ten automatic turns over one hour. Only new notes are eligible.
3. Check `TEAM BOARD` in the lead thread. Send `TEAM STOP` or cancel the routing workflow to end new dispatches. Allow a few seconds for cancellation. Already submitted turns may finish. Restart routing explicitly after shutdown.

Quit T3 before running `~/.local/bin/t3-cloud desktop remove`. This removes managed providers and workflows and retains project data, chats and the relay. Rerun desktop install after changing CLI paths or updating the bridge.

Tested with stock T3 0.1.16 on Linux using a temporary profile and simulated cloud providers. To repeat the integration test with the test prerequisites installed, run `TEST_DESKTOP=1 TEST_TEAM=1 python3 test/workspace_ui.py`. The macOS app still needs verification.

## Run on macOS with an isolated profile

Install Node.js 22.13+ with npm, Git, Python 3.11+, and the official Claude Code and Codex CLIs with cloud support. You can sign in after opening T3. Use an Anthropic-hosted environment and turn off any local computer access for Codex Cloud. Confirm your plans and usage settings before starting.

Install the stock `t3` CLI for project and workflow commands. We tested T3 Code 0.1.16 on Linux. The launcher can use npx for the server alone. Stop older T3 Cloud servers and dispatchers first. Extract the trusted release, then run these commands in its folder.

```bash
python3 install.py --start
```

This installs the bridge, checks prerequisites, offers the Claude folder trust step on first use and starts T3. If you open Claude, review the folder and type `/exit` to continue. The live launcher verifies your relay or asks before creating a Worker and D1. Keep this terminal open.

For installation only, omit `--start`. Run `~/.local/bin/t3-cloud doctor` for offline checks and `~/.local/bin/t3-cloud relay check` to verify an existing relay. No shell configuration is changed. In each terminal where `t3-cloud` is missing, run `export PATH="$HOME/.local/bin:$PATH"` or use its full path.

**Moving from a Downloads installation** — if the doctor flags stale adapter paths, stop the server and preview `t3-cloud rebind`. Verify the old and new paths, then run `t3-cloud rebind --apply` and repeat the doctor check. This only updates recognized default live profiles and saves the original settings in a private adjacent backup. Custom profiles require manual review. Keep the previous installation until the new one works.

In stock T3 Code 0.1.16, open **Settings → Providers**, select **Codex Cloud** or **Claude Cloud**, and choose **Sign in** if prompted. T3 opens the official CLI in its embedded terminal on the machine hosting T3. Complete authorization in your browser and return to T3. Repeat for the other provider. Use a trusted local T3 instance. Anyone with terminal access could see the sign-in flow. Never paste login URLs, codes or tokens into a chat.

Existing subscriptions use the host CLI’s saved login. Refresh provider status after changing accounts. A local sign-in check does not verify cloud access, subscription limits, folder trust or connector approvals. If the button is unavailable, run `codex login` or `claude auth login --claudeai` on the host and refresh.

For subsequent launches, run `~/.local/bin/t3-cloud start`.

This uses your default Codex environment, the isolated default live profile and bundled workflows. Keep this terminal open. To try the local Codex simulator instead, run `t3-cloud demo`. Installation alone and offline checks never deploy resources.

If Claude needs onboarding or a folder trust decision, stop T3 and run `t3-cloud trust` in Terminal. This opens Claude in an empty Git repository at the exact staging path. Review the prompt, then type `/exit` without sending a task. The temporary directory is removed on exit. Claude may remember your trust for future launches at that path, including the adapter hooks and project files. Only do this with trusted code. Restart T3 using the command above. Connector approvals are separate.

1. On first deployment only, enter the full **personal** Cloudflare account ID and an API token restricted to that account with **Account Settings Read, Workers Scripts Edit and D1 Edit**. A workers.dev subdomain must already exist. Verify the displayed account name and ID against your dashboard and confirm Workers Free before retyping the ID. Stop if it is your work account. The setup script doesn't check plan or token scope automatically. It creates a randomly named Worker and matching D1 database. It does not change previous tests. No Cloudflare token is saved. Revoke it after setup and create a fresh scoped one for cleanup if preferred.
2. Allow HTTPS POST to the exact printed hostname in your selected [Anthropic Cloud environment](https://code.claude.com/docs/en/cloud-environments). Save before submitting Claude work. Codex needs the same relay access only for opted-in Projects. A transient 403 on first provisioning may resolve after propagation. Rerunning the same launcher checks an existing deployment.
3. T3 opens in a browser on localhost port 49838. It uses an installed t3 command or npx t3@0.1.16. It creates a **new** isolated profile under ~/.t3-cloud/ and disables the two built-in local agent providers and T3 server telemetry. Your previous Codex profile stays separate. Keep Terminal open. Choose the cloud provider in the new-thread model picker. Use separate threads for the two providers.
4. For Claude Cloud, send “Call AskUserQuestion exactly once with the single-select question Which test color? and exactly two labels Blue and Gold. Report only the chosen label. Do not read files or use other tools.” Select within 80 seconds. After the reply, send “Which color did I choose? Do not use tools.” The first reply includes a link to the official session. Check there if the form or reply is missing.
5. For Codex Cloud, start a fresh thread and ask it to run uname -a and remember a unique word. Follow up about that word. The default environment is selected unless you run bash start.sh live ENVIRONMENT_ID. This argument applies only to Codex.

A warning about generateThreadTitle is expected if T3 tries to generate a title. Leave the local agents disabled. Stop the launcher with Ctrl-C. Use the same directory and command to restart. A moved CLI or folder can invalidate the configuration check. Inspect your profile before making changes.

## Choose a workflow

Use a disposable project first. The installed T3 CLI must match your server for the workflow commands. Enable Workflows in settings if this is an existing profile. Keep the server running and open a second terminal with the same PATH.

```bash
~/.local/bin/t3-cloud new Example --launch
```

Enter each trusted checkout as `alias=path`, then press Return on a blank line. Include your shared instructions repository here too. Select the access mode and enable Codex snapshot transfer for this mixed team. After you confirm registration, T3 asks whether to start a Claude lead and a Codex worker. **Stop** leaves the registration in place. **Start** sends committed snapshots to the providers and consumes subscription usage.

Omit `--launch` to register without a team request. Use `--offline` to defer adding the folder to T3, then `t3-cloud add Example`. A short name creates a folder under `~/T3`. Use the full folder path for duplicate names. Inspect registrations with `t3-cloud list` and `t3-cloud check Example`. To recover a launch, reuse the printed key. [Choose other providers and workers](WORKFLOWS.md).

For an existing team project, `t3-cloud launch Example` reuses the project’s workflow key. Check the proposed roster in T3. For plan mode, review the plan and run `t3-cloud approve RUN_ID` only for the thread you want to enable. Research threads cannot be approved. Both modes restrict returned changes and do not provide filesystem isolation.

For an initialized team with a lead and at least one worker, `t3-cloud team Example` starts native queued peer delivery with a default budget of ten automatic turns in sixty minutes. It can spend provider usage. Change the limits with `--limit` and `--minutes`. Stop with Ctrl-C. Use `TEAM CHANGES` in a thread to see its file summary or `t3-cloud review RUN_ID --stat` in Terminal.

After a dispatcher restart, `t3-cloud team Example --recover` also collects pending reports from confirmed assignments within the past hour. This can start paid follow-up turns. Unconfirmed sends stay on the board for inspection.

**Codex disconnects** — For project threads, the bridge can recover a lost completion event when the CLI already supplied a final answer and the same turn’s encrypted return verifies. It retries only relay reads. If confirmation is missing, inspect the remote thread before continuing. The bridge blocks resubmitting the same unconfirmed prompt in the same session, including after restart. A new thread, a changed prompt or a separate T3 workflow attempt can still duplicate work.

**Updates** — stop T3 and the dispatcher, then run `python3 install.py` from the new release and repeat the doctor check. `t3-cloud rollback` swaps the current and previous installed code versions. It does not revert profile data, agent changes or remote resources. The upgrade test used stock T3 and simulated providers with a pending review and a documentation-only package change. Resume compatibility depends on the actual workflow changes.

For the source commands below, run them from the matching release directory or `~/.local/share/t3-cloud/current`.

| Goal | Start here |
| --- | --- |
| Launch an interactive lead and up to four workers | [T3 team workflow](WORKFLOWS.md) |
| Review staged proposals in T3 and reconcile conflicts | [Git review and publishing](GIT.md) |
| Check for verified bridge updates | [Opt-in updates](UPDATES.md) |
| Delegate time-limited testing on the same Worker | [Isolated test grants](RELAY.md) |
| Check trust boundaries or report a problem | [Security](SECURITY.md) |
| See which features use stock T3 | [Native T3 audit](NATIVE.md) |
| Work across several repositories | [Register a project](PROJECTS.md#set-up-a-team) |
| Give two agents independent tasks and combine their work for review | [Native paired review](PROJECTS.md#native-paired-review) |
| Coordinate a lead and workers while messaging individual threads | [Interactive delivery](PROJECTS.md#native-delivery-for-interactive-teams) |
| Verify messaging on disposable repositories | `python3 coordinate.py --native-queue --check-peer` |
| Run tests without provider accounts | [Offline regression checks](CONTRIBUTING.md#offline-regression-checks) |

## What runs where

- T3, the adapter processes and the vendor CLI clients run on the Mac. Live turns always specify --cloud. No fallback to a local agent. Keep local providers off. The T3 terminal, Git controls and filesystem remain local. T3 may add instructions or local context to prompts. Permission modes in T3 do not enforce remote access policies.
- Claude uses an isolated, temporary Git repository containing hooks, per-thread relay configuration and optional project bundles or synthetic fixtures, bundled with CCR_FORCE_BUNDLE=1. Registered projects upload committed files across all configured repositories, plus any explicitly imported checkpoint. Only use repositories cleared for the selected cloud provider. When run from Terminal the launcher uses its visible terminal for the first Claude command. The encrypted start hook reports the remote session ID. Hosts without a visible terminal use a pseudo-terminal and a session URL fallback. It never accepts an interactive approval. Follow-ups use the CLI's existing-session queue. Only the cloud hooks report the actual result. Never publish this scratch repository or its connection.json. Use a trusted environment with no sensitive connectors. A cloud agent that can read the bundle has that thread's key and can read or forge that thread's events.
- Worker and D1 relay project patches, tool names, displayed text, final replies and supported questions and answers. Events are AES-256-GCM encrypted in the hosted hook or local client. Each room uses separate authorization and encryption keys. Cloudflare sees metadata, timing and sizes. The per-thread encryption key stays in the local mapping and disposable cloud bundle. The Worker secret authorizes rooms. API tokens and vendor credentials are not included. Events become unreadable through the API after 24 hours and expired rows are deleted on subsequent writes. This is a temporary trial, not archival sync. Activity consumes Workers and D1 quotas. Local T3 retains conversation history, logs and settings.
- Each thread supports one active turn. Use only one sender at a time. Multiple-choice forms support one single-select question. See the generic permission trial below for approvals and timeouts. During a pending Claude turn, a distinct follow-up waits for the preceding stop event before submission. It does not interrupt Claude. The queue is in memory only. Sending `reconnect` or repeating the pending request just reattaches. If you stop, disconnect or steer again, check Claude before resending. Check the session link before retrying. Polling ends after one hour or two minutes without a start event. Text events are limited to 55,000 characters each. Tool output, attachments, full history recovery, unattended sleep behavior and cloud cancellation are unverified or unsupported. Stopping a client does not confirm remote cancellation.
- Codex streams completed messages, waits for turn.completed and uses the same remote ID for follow-ups. If a turn stays open after a question use the indicated interactive cloud resume command. Ordinary Codex threads bypass the relay. Opted-in project turns use it for snapshot transfer and changes. Codex mappings stay under ~/.codex-cloud-acp/ as before. The demo mode is Codex-only with a simulator.
- Use coordinate.py for opt-in local dispatch. No always-on service, production authorization, mobile access or automatic Git synchronization is included.

## Cleanup

After stopping your trial and finishing the vendor sessions, run:

```bash
cd ~/Downloads/t3-cloud
python3 setup.py cleanup
```

Review the account and matching resource names before confirming. Keep ~/.t3-cloud/relay.json private until cleanup. The Worker and database persist until removed. Remove the domain from the Claude allowlist and revoke the temporary API token. Cleanup leaves local T3 history, session mappings and vendor sessions intact. A fresh relay requires fresh Claude threads.

## Review in T3

For trusted repositories, run `t3-cloud review RUN_ID` and then `t3-cloud worktree RUN_ID`. Open the printed projects in T3 to inspect and commit the staged changes on fresh branches. Use `t3-cloud materialize RUN_ID --add-to-t3` for isolated copies without remotes. See [Git review and cleanup](GIT.md) before publishing.

## Tests and references

Run npm test with Node 22.13+ and python3 test/deploy.py. Tests use synthetic data. test/claude is a test double. Never put test/ on your normal PATH. The integrated check used stock Linux T3 0.1.16 thread commands, simulated vendor CLIs, the real hook code and Worker handler backed by local SQLite. It verified both providers, T3's input form, an encrypted round trip, follow-up and Claude session reuse after a server restart. See the live test notes above. The updated launcher has not been tested on macOS.

[T3 ACP](https://github.com/pingdotgg/t3code/blob/main/docs/user/providers-acp.md) · [Claude Cloud](https://code.claude.com/docs/en/claude-code-on-the-web) · [Claude hooks](https://code.claude.com/docs/en/hooks) · [Codex Cloud](https://learn.chatgpt.com/docs/cloud) · [Workers limits](https://developers.cloudflare.com/workers/platform/limits/)

### Claude scratch bundles and privacy settings

The launcher uses T3CODE_TELEMETRY_ENABLED=false specifically for T3. Claude inherits your own privacy settings. Under [Anthropic's documented feature-flag requirements](https://code.claude.com/docs/en/env-vars#features-that-need-feature-flag-fetching), disabling feature fetching also disables local repository uploads. The launcher stops before creating a Claude session if it detects a conflicting environment variable. Settings applied by Claude itself may also affect this. Each launch uses a new disposable repository and can prompt for folder trust. Review the path and only approve a scratch directory you recognize. A session already launched without its bundle cannot pick up the hooks retroactively.

### Claude tool permissions

Only newly launched Claude Cloud threads receive the updated hook. No relay redeployment is required. In an ordinary new thread ask Claude to check repository access for a trusted GitHub repository using the built-in check_repo_access tool. Use no PROJECT TEST prefix for this trial. Choose Deny, Allow once, or Review in Claude. Check the tool result as well as the decision message. The relay confirms transmission, not provider acceptance.

- [PermissionRequest](https://code.claude.com/docs/en/hooks#permissionrequest-decision-control) events for main-agent tools with small JSON inputs can open T3 forms. This is separate from the existing AskUserQuestion flow and the optional PROJECT TEST batch consent. Some actions never raise this event. Unsupported forms, ExitPlanMode, detected secrets, long inputs, relay outages and timeouts fall back to Claude's normal behavior, which can include a prompt or denial. Dismissal does not mean deny. Select Deny explicitly. T3 waits up to 82 seconds, the hook about 95. Overlapping requests may expire while queued. Reconnect before expiry to handle an interrupted form.
- **Privacy**. Exact tool inputs may include commands, file contents or private data. They travel through the encrypted relay and can appear in local T3 history. Secret detection is heuristic. Use disposable trusted test data. Per-thread Ed25519 approval signatures bind the exact request, random token, decision and deadline. The signing key stays in the Mac's private session mapping. A writable cloud checkout can modify hooks or fabricate events. This is not a sandbox or access-control boundary.
- Only matching GitHub access checks and read attachments offer session reuse. PROJECT TEST sessions may additionally save a matching rule for the same local working directory and sorted repository list. These local rules are not account-bound. Remove the matching .allow files in ~/.t3-cloud/permissions to revoke them or move the whole folder to reset all project rules before switching accounts. Use a fresh session to clear session-only rules. No blanket approvals for arbitrary commands, edits, registration, push or unknown tools.

### Repeat approval handling

When a permission event explicitly includes [Anthropic’s human interaction flag](https://code.claude.com/docs/en/mcp#require-approval-for-a-specific-tool), the adapter directs you to Claude immediately. The flag can be absent even for tools requiring confirmation. A T3 allow receipt confirms only the hook response. Check the tool outcome before assuming success.

If the same MCP permission follows an allow without another observed tool start, the adapter defers the repeat to Claude's native approval UI. Repeated denials stay denied. Event ordering is a heuristic because PermissionRequest has no tool call ID. A signed decision receipt confirms only that the hook verified it. Check the actual result before assuming an operation ran. Run `node permission-trace.mjs` to read the latest retained permission sequence without printing thread IDs, arguments or secrets. A request number represents a hook nonce, not a tool execution. Old threads still have their original cloud hooks.

## Local browser regression test

Run `python3 test/ui.py` from the extracted trial on Linux with stock T3 Code 0.1.16 on PATH as t3, Chromium as chromium, Python Playwright, Git and Node.js 22.13+ installed. Preserve executable bits when extracting the archive.

The test launches a fresh loopback T3 server with temporary storage, two simulated vendor CLIs and an in-memory relay. It exercises the real browser UI, ACP adapters, hook processes, encryption and Worker handler. The provider label may say “live” because the test uses the live adapter configuration with test commands. No vendor sign-in or Cloudflare deployment is needed.

The Claude model may appear as “Cloud · default” after selection. T3's “Full access” label does not determine Claude Cloud permissions. Selecting a single choice submits it immediately. A second native connector challenge still needs review in Claude. The test checks that the bridge reports the challenge. It cannot prove that a live connector accepted an approval.

The browser suite includes the synthetic project. Run python3 test/fixture.py to check diff capture independently.

## Optional synthetic project

Stop the old launcher before extracting this version into the same application path. Keep your existing private relay configuration outside the application folder. To run the three-repository test with your existing setup, use a new Claude Cloud thread after starting with

```bash
T3_SYNTHETIC_PROJECT=1 bash start.sh live
```

The launcher includes only three tiny synthetic bundles in addition to its normal helper files. It recreates the private staging path ~/.t3-cloud/claude-launch-v1 for each new session. Review the folder before trusting it. Launch one new thread at a time. An existing staging directory blocks startup and is never reused. Inspect it locally if a previous launch crashed. It can contain a room key.

Example prompt

> Check repos/ready. Add the integer in repos/instructions/input to the number in each of repos/client/input and repos/service/input, writing only the new numbers and a newline to those last two files. Report Git status for all three repositories. No connectors, network, commits or pushes.

Only tracked changes to the three sample input files are captured, up to 4096 bytes per diff. Review the saved JSON locally. The adapter never applies cloud-supplied changes automatically. New files, general repository import and publishing are outside this test. Restart without T3_SYNTHETIC_PROJECT to return to normal mode.

