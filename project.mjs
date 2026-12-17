import { realpathSync, writeFileSync, existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
export function parseProject(text) {
  const lines = text
    .split(/\r?\n/)
    .map((x) => x.trim())
    .filter((x) => /^PROJECT TEST\b/.test(x));
  if (!lines.length) return null;
  const repos = lines[0].split(/\s+/).slice(2);
  if (
    lines.length !== 1 ||
    repos.length < 1 ||
    repos.length > 8 ||
    repos.some(
      (r) =>
        !/^([a-zA-Z0-9][a-zA-Z0-9-]{0,38})\/[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,99}$/.test(
          r,
        ) || /\.git$/i.test(r),
    ) ||
    new Set(repos.map((r) => r.split("/")[1].toLowerCase())).size !==
      repos.length
  )
    throw Error("invalid");
  return repos;
}
export function setupPrompt(repos) {
  return `Only perform this project setup test. For each of these GitHub repositories in order: ${repos.join(", ")}. Call mcp__claude-code-remote__add_repo with owner, repo and access read. If successful, shallow clone https://github.com/OWNER/REPO.git to /home/user/REPO (use only the repo name for the directory, never overwrite). Verify HEAD and branch, then call mcp__claude-code-remote__register_repo_root for that owner, repo and exact absolute directory. Stop on denial or error. Never call check_repo_access, request push, modify checkout contents, run repo code, open PRs or push. Use existing authentication only. Report each checkout's branch, short HEAD and registration result. No further work.`;
}
function validCheckout(dir, slug) {
  try {
    if (
      realpathSync(dir) !== dir ||
      realpathSync(dir + "/.git") !== dir + "/.git"
    )
      return false;
    const result = spawnSync(
      "git",
      [
        "config",
        "--file",
        dir + "/.git/config",
        "--no-includes",
        "--get-all",
        "remote.origin.url",
      ],
      { encoding: "utf8", timeout: 2500 },
    );
    return (
      result.status === 0 &&
      [
        "https://github.com/" + slug,
        "https://github.com/" + slug + ".git",
      ].includes(result.stdout.trim())
    );
  } catch {
    return false;
  }
}
export function permit(c, d, verify = validCheckout) {
  if (
    !Array.isArray(c.project) ||
    !Number.isSafeInteger(c.until) ||
    Date.now() >= c.until ||
    existsSync(new URL("./.setup-ended", import.meta.url))
  )
    return false;
  const input = d.tool_input;
  if (
    !input ||
    typeof input.owner !== "string" ||
    typeof input.repo !== "string"
  )
    return false;
  const slug = input.owner + "/" + input.repo;
  const index = c.project.indexOf(slug);
  if (index < 0 || input.owner.includes("/") || input.repo.includes("/"))
    return false;
  const prefix = "mcp__claude-code-remote__";
  const add = d.tool_name === prefix + "add_repo";
  const register = d.tool_name === prefix + "register_repo_root";
  if (!add && !register) return false;
  if (
    Object.keys(input).some(
      (k) => !["owner", "repo", add ? "access" : "directory"].includes(k),
    )
  )
    return false;
  if (add && input.access !== undefined && input.access !== "read")
    return false;
  const marker = (action) =>
    new URL("./.setup-" + index + "-" + action, import.meta.url);
  if (
    register &&
    (!existsSync(marker("add")) ||
      input.directory !== "/home/user/" + input.repo ||
      !verify(input.directory, slug))
  )
    return false;
  try {
    writeFileSync(marker(add ? "add" : "register"), "", {
      flag: "wx",
      mode: 0o600,
    });
  } catch {
    return false;
  }
  return true;
}
export function endSetup() {
  writeFileSync(new URL("./.setup-ended", import.meta.url), "", {
    flag: "a",
    mode: 0o600,
  });
}
