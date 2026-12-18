# Start an interactive cloud team

Use `cloud-team` when you want to give the lead a goal and continue talking to each worker in T3. For two independent tasks followed by a combined review, use [cloud-pair](PROJECTS.md#native-paired-review).

## Start in T3

For a fresh project, run `t3-cloud new Example --launch`, enable Codex transfer and review the registration. The wizard adds the project and requests the default team. If the launch response is lost, reuse the printed command and key. Continue with [the launch decision](#decide-before-opening-sessions).

### Existing registration or custom team

Use a newly registered team project already added to T3. Keep `t3-cloud start` running and enable Workflows in T3 settings. Use synthetic repositories first. If you use a custom workflow directory, install all bundled workflow files together. The example below uses stock T3 Code 0.1.16 on PATH and the default live profile.

From a second terminal, use `t3-cloud launch Example` (or supply an explicit key with `--key example-team-01`). Choose a lead with `--lead` and repeat `--worker` to customize the roster. The equivalent direct T3 command follows. Start the workflow with a unique key. Replace the example path with the project's canonical absolute folder. Reuse the same key and input to look up the same run after a lost response.

```bash
export T3CODE_HOME="$HOME/.t3-cloud/t3-live-default"
t3 workflow start cloud-team --key example-team-01 --input '{
  "project": "/absolute/path/to/Example",
  "lead": "claude-cloud",
  "workers": ["codex-cloud"]
}' --json
```

Choose either `claude-cloud` or `codex-cloud` for the lead and each of one to four workers. You can repeat a provider. Any Codex thread requires the project's Codex relay setting. The workflow respects the registered editable, plan approval or research mode.

## Decide before opening sessions

Inspect the **launch** question. It shows the project, repository count, access mode and providers. **Stop** ends setup before launching any agents. **Start** sends all included repositories to every selected cloud session. This can spend subscription usage and trigger provider prompts. Launch approval covers initialization only. Plan approval, provider permissions and publishing remain separate.

If using the CLI, copy the runId from the start result, inspect the question and send one decision. Replace `Start` with `Stop` to decline.

```bash
RUN_ID='replace-with-runId'
t3 workflow questions --json
t3 workflow signal '{"choice":"Start"}' --run "$RUN_ID" --wait launch --id decision-1
t3 workflow show "$RUN_ID" --json
```

The workflow initializes up to two threads concurrently and verifies that every checkout came back clean. Look for a completed run with result status `ready` and delivery `off`. Open the **Coordinator** thread and send `TEAM BOARD`. You can message each **Worker** directly. Keep workflow output private because it includes project paths and thread IDs.

## Enable bounded routing only when needed

```bash
t3-cloud team Example --limit 10 --minutes 60
```

This foreground command enables peer questions and automatic delivery. It discovers the new interactive threads under the current lead and eligible ordinary project threads. Other workflows' agents stay excluded. Check membership on `TEAM BOARD` before sending work. Issue assignments after the dispatcher is ready. Press Ctrl-C to stop accepting new work. Already submitted provider turns can finish.

An existing coordinator or active dispatcher blocks a new team launch. Reconnect an existing team using the foreground command. For additional workers, see [project coordination](PROJECTS.md#interactive-dispatcher). Keep the registration and repository revisions stable until setup completes. If a run pauses, inspect its threads first. Some sessions can already exist, and creating another run can duplicate usage.

## Local verification

Run `TEST_TEAM=1 python3 test/workspace_ui.py` with the [stock T3 test prerequisites](CONTRIBUTING.md#stock-t3). The test uses disposable repositories and simulated cloud commands. It covers registration changes, declining the prompt, successful setup, reuse of a run key, refusal to replace a coordinator, explicit dispatcher attachment and an assignment with a report back.
