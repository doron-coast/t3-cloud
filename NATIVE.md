# What belongs in T3

Use stock T3 Code for the workspace, conversation and Git interface. Keep the bridge responsible for safely moving work between the local project and the two cloud providers. This audit targets T3 Code 0.1.16. CLI capabilities below come from the installed binary's help. Runtime results and proposed changes are listed separately.

## Ownership

| Feature | Decision | Evidence and next action |
| --- | --- | --- |
| Project sidebar and names | Delegate | `t3 project add`, `rename` and `remove` manage the sidebar. Use `t3-cloud new` once to register the snapshot policy and call T3. Skip a second manual Add step. |
| Repository membership, instructions and access | Keep | `t3 project add --track` can include outside folders locally. The bridge also selects committed trees for transfer, injects shared instructions, enforces plan and research capture rules and records consent for Codex uploads. Keep the private registry. |
| Chat history, model choice, progress and manual follow-ups | Delegate | `t3 thread list`, `show`, `configure`, `start` and `send` cover ordinary threads. Keep remote session IDs and delivery receipts in the adapters. Avoid a second transcript service. |
| Team launch and parallel reviews | Delegate | [cloud-team](WORKFLOWS.md) and [cloud-pair](PROJECTS.md#native-paired-review) use T3 agent steps, workflow keys and questions. Use `t3 workflow show` and `questions` for progress. No dispatcher is needed for paired review. |
| Worker questions and automatic replies | Keep policy, delegate scheduling | The foreground router binds recipients, limits turns, prevents loops and issues one-use tickets. T3 queues each authorized turn through cloud-delivery. Keep TEAM BOARD and INBOX for membership, held messages and ticket status. |
| Legacy automatic sends | Remove after migration | `t3 thread send --help` says a message can answer a waiting question. Keep manual sends available. Retire automatic direct sends once native delivery passes recovery, worker addition and mixed-provider tests on supported profiles. Never silently fall back after an unconfirmed delivery. |
| Approvals | Delegate the interface | Use T3 questions for workflow choices and supported provider prompts. Keep signed adapter decisions and local plan restrictions. Claude can still require a separate connector confirmation. Never replay an earlier approval to satisfy it. |
| Cloud execution and tests | Keep | The ACP adapters, hooks, relay and temporary grants handle provider-specific sessions and authenticated transfers. `t3 environment link` links T3 servers. It does not provision either vendor's cloud sessions. Use simulated CLIs for routine tests. |
| Checkpoints, conflicts and review staging | Keep | `t3 thread start --worktree` creates a local checkout from a Git ref. The bridge must also verify each captured base, combine proposals, reject conflicts and check the resulting staged trees. Keep isolated review for untrusted changes. |
| Diff, commit, push and PR | Delegate | Open [one review worktree per changed repository](GIT.md) in T3. Retain digest-confirmed batch publishing as an explicit alternative. Do not build another Git interface. |
| Setup and maintenance | Keep bridge scope only | `t3 doctor` repairs T3 data and `t3 update` updates T3. The bridge checks adapter paths, supports moves and rollback, and verifies its own release provenance. Prefer the stable install path to repeated rebinding. |

## Evidence and remaining checks

- **Stock T3 with simulated providers.** The team test covered declining launch, a registration change, protection of an existing lead, explicit attachment and a returned report. The paired test covered restart during a review question, key reuse and stopping before review. The queue tests preserved a pending question and rejected a spent ticket. See [test commands](CONTRIBUTING.md#stock-t3). These checks do not guarantee exactly-once vendor delivery.
- **Git UI.** In the Chromium probe, adding the common parent of a linked client worktree displayed **Initialize Git** and no changes panel. Adding the checkout directly exposed the staged result. Keep per-checkout registration. Test repeated `--track` separately with two linked worktrees before considering a single review project. Require correct file lists, branches and action targets for both.
- **Live verification.** [Earlier live runs](HISTORY.md) exercised cloud adapters and cross-provider work. Before removing the legacy router path, repeat an interactive exchange with both live providers and an outstanding user question, then verify interruption recovery without duplicate turns. Keep provider-native approval coverage and real GitHub publishing separate from simulated results.
