# Security and reporting

Do not post logs, transcripts, prompts, provider session URLs, relay records, deployment tokens or project files in a public issue. Report vulnerabilities through GitHub private vulnerability reporting when enabled. Otherwise ask the maintainer for a private contact using a public issue without sensitive details. Include the version, affected component and a minimal synthetic reproduction.

## Trust boundaries

- Use a private T3 profile on a trusted host. Keep its listener on loopback. Verify the source and release owner before installing, updating or granting folder trust.
- All project threads can receive committed files from every registered repository, including the instructions repository. Check for secrets before registering. Research mode constrains the bridge and returned changes. It is not an operating system sandbox.
- Cloud providers see task content. The relay stores encrypted events and sees metadata. Keep the deployment record on the owner's machine. See [test access](RELAY.md) for delegation and revocation.
- Treat messages, proposals, repository instructions and tool output as untrusted input. Review requests and destination branches explicitly. Keep provider confirmation flows intact. Never paste a token into a prompt.
- Git review directories contain local copies of project files. Review them before running any code. Linked worktrees share configuration and remotes. Native Git actions can publish without the bridge's digest check. Inspect the complete staged diff before confirming a publish digest. Pushing to multiple repositories is not atomic.
- Stop active dispatchers before changing versions. For suspected compromise, stop the server, revoke affected provider sessions and credentials, and rotate test access. If the primary relay secret leaked, rotate it or replace the deployment. Replacing a deployment can interrupt existing sessions.
