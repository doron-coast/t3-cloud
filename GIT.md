# Review project changes in T3

Use a trusted local machine. The project folder groups multiple repositories. Each review folder is a separate Git checkout so T3 can inspect its staged changes. Use a completed editable thread with a captured proposal. Replace RUN_ID with the ID in the adapter's review message.

## Use native Git actions in T3

For trusted local repositories, review the proposal and then open one linked Git worktree per changed repository.

```bash
t3-cloud review RUN_ID
t3-cloud worktree RUN_ID
```

In T3, choose **New thread**, select the printed path, then check the **t3/review-** branch under **Version Control**. Open **Changes** to inspect the staged files. On T3 Code 0.1.16, the primary action can be **Commit, push & PR** when a remote exists. Open **Git action options** to choose a narrower action before clicking. A repository without a remote can still offer **Commit**. Check the remote and PR target for each repository. No cloud prompt is necessary. These are ordinary Git projects. Continue cloud conversations in their original threads.

The command creates a branch with a fresh ID in each changed repository at its captured commit. The checkouts live under `~/.t3-cloud/worktrees/ID/ALIAS`. They share the source repository's Git configuration, history, remotes and refs. They have separate files and staging areas. Only use this path with trusted Git configuration and filters. Native actions can run hooks and publish independently of bridge digest checks. Setup itself never commits or pushes.

Use `--offline` to skip T3 registration or `--from-review REVIEW_ID` to bring staged resolutions from isolated review. Rerunning creates fresh branches. Edits and commits stay local until pushed and do not update the cloud proposal. Avoid publishing the same change again through the batch command.

A changed source HEAD or known GitHub push destination blocks setup. Attribute changes require isolated review. If setup is interrupted, inspect `git worktree list` in each source repository and the paths already printed. If only T3 registration failed, open those paths manually. After preserving your work, close the review projects and run `git worktree remove PATH` in each source repository. Git retains the branch. Never delete the worktree directory by hand.

## Isolated review and optional batch publishing

```bash
t3-cloud review RUN_ID --stat
t3-cloud materialize RUN_ID --add-to-t3
```

The second command creates a fresh private directory under `~/.t3-cloud/reviews/REVIEW_ID` and prints its ID and checkout paths. It calls `t3 project add` once per changed repository in the running profile selected by T3CODE_HOME, defaulting to `~/.t3-cloud/t3-live-default`. Omit `--add-to-t3` for local files only. If T3 is offline or only some adds succeeded, open the remaining printed paths manually in the intended profile. The command starts no agent threads.

In T3, choose **New thread**, select the review folder in the project picker and open **Changes** under **Version Control**. Match the full path against the printed review ID when names repeat. Inspect the staged files without sending a prompt. Leave changes staged for the bridge to review and publish. Committing in this disposable checkout changes the expected base.

Each checkout has a single synthetic base commit, staged proposal, no configured remote, and no original Git configuration or history. Only regular files are supported in the proposed tree. The original source folders and captured proposals remain unchanged. Tracked files can contain private data. Treat proposed files as untrusted. Review before running code, enabling scripts or starting any thread. Review checkouts are local copies and do not synchronize with cloud sessions.

## Reconcile proposals locally

Open the staged diff in T3 or use `git diff --cached` inside a printed checkout. To reconcile overlapping work, materialize each worker independently and compare the relevant files. Pick one review as the destination, manually reconcile edits in that copy and stage only the intended files. Each review covers the aliases changed by that worker. To combine other aliases in one proposal, use the project checkpoint workflow in PROJECTS.md.

Leave the review base unchanged. Resolve any merge conflicts and stage edits with `git add -- PATH`. Do not commit, push, or add a remote from the review checkout. Unstaged edits and untracked nonignored files block review. Ignored untracked files are excluded. Review the entire staged result from the package directory.

```bash
t3-cloud review RUN_ID --from-review REVIEW_ID
```

The full review prints a digest bound to the specific review, run state and all staged trees. A new captured turn invalidates the old review. To discard local edits, leave out `--from-review REVIEW_ID` and review the original proposal instead. Keep review directories private. Once finished, remove their entries from T3 and discard only the disposable folders you no longer need.

## Explicit publishing

**This command writes to GitHub.** Use only after checking the diff, destinations and branches. Replace the example aliases with the changed repositories you want to publish, in order. Use the digest from the corresponding full review.

```bash
t3-cloud publish RUN_ID client service --from-review REVIEW_ID --confirm DIGEST --title "Update the client and service" --pr
```

For an original proposal, omit `--from-review REVIEW_ID` from both review and publish. Giving one alias publishes one repository. Omitting `--pr` still pushes. Publishing uses the locally configured Git identity, Git authentication and optionally the signed-in gh command. The adapter checks every selected destination, remote base, branch availability and local commit creation before pushing the first branch. Each push creates a new `t3/RUN_ID` branch with a lease requiring its absence. The optional PR targets the captured base branch.

GitHub cannot update several repositories atomically. A remote may change after preflight. On failure, the batch stops and reports earlier completions, the affected alias and any remaining aliases. Check the actual remote branch and any PR before retrying. Keep successful branches. If a branch exists and the PR is missing, create the PR separately. Re-run the full review and publish only aliases still lacking a branch. If the base changed, start a fresh thread on the updated base and reconcile the old proposal there. Never overwrite an existing branch as a recovery step.
