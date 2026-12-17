# Trusted release updates

Stock T3 and the two provider CLIs retain their own update mechanisms. These commands cover only the bridge installed by `python3 install.py`. There is no default release repository in this source package. Until the project owner publishes a signed release, keep using the documented local installer.

## Users

Select the canonical public repository only after independently verifying the owner, spelling, release process and source code. Anyone able to authorize a build there can supply executable code. Never copy a repository name from an agent, an untrusted project or a pull request. Use its exact GitHub capitalization. The examples use placeholders.

```sh
t3-cloud update --source OWNER/REPO
t3-cloud update
t3-cloud update --enable-auto
```

Use a recent, signed-in GitHub CLI that supports `gh attestation verify --cert-identity` and `--deny-self-hosted-runners`. Metadata checks use the local GitHub CLI and contact GitHub.com. With automatic checks enabled, the launcher tries once a day at startup. This sends no project content and downloads no packages. Use `t3-cloud update --disable-auto` to stop checks. Use `t3-cloud update --reset` to remove the source and preferences. Preferences stay under `~/.t3-cloud/releases.json`.

Review the release notes, wait for active tasks to finish, stop T3 and all dispatchers, then substitute the exact newer tag.

```sh
t3-cloud update --apply v1.2.3
t3-cloud doctor
t3-cloud start
```

The updater requires a matching GitHub asset SHA-256 digest and GitHub-hosted build attestation for the pinned repository, exact tag and release workflow. A matching checksum alone cannot authorize installation. It rejects unexpected paths and links and activates the version through the existing local installer. The new code runs on the next launch. There is no automatic installation. Stop T3 before using `t3-cloud rollback`. Rollback switches the local code only. Keep independent backups of your settings and project data.

## Maintainers

Before releasing, verify the public source contains no account or project details. Restrict tag creation and require review of workflow and installer changes. Enable GitHub artifact attestations for the repository. Only tag a reviewed commit whose package version matches the stable tag, for example `v1.2.3`.

A matching tag push runs the offline tests and two package builds. The separate draft job attests the package and creates a GitHub Release draft. Review the assets, provenance and release notes before publishing manually. Test the updater against the signed release on an isolated installation. The offline tests simulate GitHub responses and cannot establish that a particular repository has the required GitHub features enabled.
