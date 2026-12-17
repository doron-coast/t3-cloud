"""Private local registry, snapshot preparation, review and explicit GitHub publishing."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid
from urllib.parse import urlsplit
from pathlib import Path

from cloud_project import check_paths, git

ROOT = Path.home() / ".t3-cloud"
REGISTRY = ROOT / "projects"
RUNS = ROOT / "runs"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def save(path, data):
    tmp = path.with_name(str(uuid.uuid4()))
    tmp.write_text(json.dumps(data))
    tmp.replace(path)


def registry(folder):
    return REGISTRY / (
        hashlib.sha256(os.fsencode(Path(folder).resolve())).hexdigest() + ".json"
    )


def github(url):
    match = re.fullmatch(
        r"(?:https://github\.com/|git@github\.com:)([\w-]+/[\w.-]+?)(?:\.git)?",
        url,
        re.ASCII,
    )
    return match[1] if match else None


def sample():
    parent = ROOT / "samples" / str(uuid.uuid4())
    parent.mkdir(parents=True)
    repos = []
    for name in ("instructions", "client", "service"):
        bundle = Path(__file__).resolve().parent / "fixtures" / (name + ".bundle")
        git(parent, "clone", "--template=", "-q", str(bundle), name)
        repos.append(name + "=" + str(parent / name))
    init(
        argparse.Namespace(
            folder=parent / "Example",
            repo=repos,
            instructions=None,
            plan=False,
            read_only=False,
            codex_relay=True,
            team=True,
        )
    )
    print("Synthetic project. Claude and Codex relay enabled. Team notes enabled.")
    relay = ROOT / "relay.json"
    if relay.exists():
        host = urlsplit(json.loads(relay.read_text())["url"]).hostname
        print("Allow HTTPS POST from the Codex Cloud environment to", host)
    else:
        print("Configure the relay with bash start.sh live before using the sample.")

    return parent / "Example"


def preflight(cfg):
    """Use the same snapshot validation as a real turn, with no retained run."""
    ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        run = Path(temp)
        snapshot(run, cfg, False, [])
        state = json.loads((run / "state.json").read_text())
        print("Local snapshot check passed")
        for name, repo in state["repos"].items():
            size = (run / (name + ".bundle")).stat().st_size
            print(name, "·", repo["branch"], "·", repo["base"][:12], "·", size, "bytes")
        print("Shared instructions", cfg["instructions"] or "none")
        print("Mode", "research" if cfg["readonly"] else "plan" if cfg["plan"] else "editable")
        print("Team", "on" if cfg.get("team") else "off",
              "· Codex relay", "on" if cfg["codex"] else "off")


def add_to_t3(folder, review=False):
    profile = Path(os.getenv("T3CODE_HOME") or ROOT / "t3-live-default").expanduser().resolve()
    require(folder.is_dir(), "The registered project folder is missing")
    try:
        subprocess.run(
            ["t3", "project", "add", str(folder)],
            cwd=ROOT,
            env=dict(os.environ, T3CODE_HOME=str(profile)),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=40,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as error:
        if review:
            raise ValueError(f"T3 add unconfirmed for {folder}. Check the selected profile.") from error
        raise ValueError(
            f"Local registration kept. T3 add unconfirmed for profile {profile}. "
            "Check that t3 is on PATH and this profile is running. "
            "If the folder is missing in T3, retry with "
            f"python3 projects.py add-to-t3 {shlex.quote(str(folder))}"
        ) from error
    print("Added folder to T3:", folder, "· Profile:", profile)


def wizard(folder, add=False, launch=False):
    folder = Path(folder).expanduser().resolve()
    require(not registry(folder).exists(), "Already registered. Use projects.py check instead.")
    print("Enter one alias=checkout path per line. Press Return on an empty line to finish.")
    specs = []
    while True:
        spec = input("Repository > ").strip()
        if not spec:
            break
        specs.append(spec)
    require(specs, "At least one repository is required")
    instructions = input("Shared instructions (alias:path, optional) > ").strip()
    mode = input("Mode [editable / plan / research] (editable) > ").strip() or "editable"
    require(mode in ("editable", "plan", "research"), "Unknown project mode")
    relay = input("Enable Codex Cloud snapshot transfer via your relay? [y/N] > ").strip().lower()
    require(relay in ("", "y", "yes", "n", "no"), "Expected yes or no")
    if launch:
        require(relay in ("yes", "y"), "A mixed team needs Codex transfer. Use new without --launch to skip.")
        print("T3 will ask before starting a Claude lead and a Codex worker.")
    config = init(argparse.Namespace(folder=folder, repo=specs, instructions=instructions or None,
         plan=mode == "plan", read_only=mode == "research", team=True,
         codex_relay=relay in ("y", "yes")), guided=True, add=add or launch)
    if config and launch:
        key = "team-" + config["team"]
        print("Choose Start or Stop in T3. To reconnect to this launch, run", flush=True)
        print(shlex.join(["t3-cloud", "launch", str(folder), "--key", key]), flush=True)
        script = Path(__file__).with_name("t3-cloud")
        os.execv(sys.executable, [sys.executable, str(script), "launch", str(folder), "--key", key])


def init(args, guided=False, add=False):
    folder = Path(args.folder).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    require(not any(folder.iterdir()), "Choose an empty project directory")
    repos = {}
    for spec in args.repo:
        name, _, src = spec.partition("=")
        require(
            src
            and re.fullmatch("[a-z][a-z0-9_-]{0,39}", name)
            and name not in repos
            and name != "ready",
            "Use unique lowercase aliases",
        )
        path = Path(src).expanduser().resolve(strict=True)
        require(
            Path(git(path, "rev-parse", "--show-toplevel").decode().strip()).resolve()
            == path
            and path != folder,
            "Use checkout roots",
        )
        repos[name] = str(path)
    if args.instructions:
        name, _, file = args.instructions.partition(":")
        require(
            name in repos
            and re.fullmatch(r"[\w./-]+", file)
            and ".." not in file
            and not file.startswith("/"),
            "Expected alias:path",
        )
    cfg = dict(
        folder=str(folder),
        repos=repos,
        instructions=args.instructions,
        plan=args.plan,
        readonly=args.read_only,
        codex=args.codex_relay,
        team=str(uuid.uuid4()) if args.team else None,
    )
    if guided:
        require(len(set(repos.values())) == len(repos), "Duplicate checkout")
        preflight(cfg)
        print("Every project thread can receive all tracked files at HEAD, including any committed secrets.")
        print("Registration is local. Starting a cloud task transfers the snapshots.")
        if add:
            print("After registration, add the folder to T3 without starting any threads.")
        if input("Register this team project? [y/N] > ").strip().lower() not in ("y", "yes"):
            print("Cancelled. No project registered.")
            return
        require(not registry(folder).exists(), "Project already registered")
    REGISTRY.mkdir(parents=True, exist_ok=True)
    save(registry(folder), cfg)
    print("Registered." if add else "Registered. Open this local folder in T3:", folder)
    if add:
        add_to_t3(folder)
    return cfg


def snapshot(run, cfg, research, keys):
    meta = dict(branch="t3/" + run.name, repos={})
    state = dict(
        repos={},
        readonly=research or cfg["readonly"],
        team=cfg.get("team"),
        plan=cfg["plan"],
        instructions="",
    )
    for name, src in cfg["repos"].items():
        base = git(src, "rev-parse", "HEAD").decode().strip()
        branch = git(src, "symbolic-ref", "--short", "HEAD").decode().strip()
        require(
            not git(src, "status", "--porcelain", "--untracked-files=no"),
            "Commit or stash tracked edits before starting",
        )
        origin = (
            git(src, "remote", "get-url", "--push", "origin").decode().strip()
            if b"origin" in git(src, "remote").splitlines()
            else ""
        )
        check_paths(git(src, "ls-tree", "-rz", "--name-only", base))
        require(
            not any(
                p.startswith(b"160000 ")
                for p in git(src, "ls-tree", "-rz", base).split(b"\0")
            ),
            "Submodules unsupported",
        )
        store = run / (name + ".git")
        git(run, "init", "--bare", "--template=", "-q", str(store))
        git(store, "fetch", "--no-tags", "--depth=1", src, base)
        snap = (
            git(
                store,
                "-c",
                "user.name=Snapshot",
                "-c",
                "user.email=snapshot@example.invalid",
                "commit-tree",
                base + "^{tree}",
                "-m",
                "Project snapshot",
            )
            .decode()
            .strip()
        )
        git(store, "update-ref", "refs/heads/snapshot", snap)
        git(
            store,
            "bundle",
            "create",
            str(run / (name + ".bundle")),
            "refs/heads/snapshot",
        )
        meta["repos"][name] = snap
        state["repos"][name] = dict(
            base=base, src=src, branch=branch, origin=origin if github(origin) else ""
        )
        if cfg["instructions"] and cfg["instructions"].startswith(name + ":"):
            state["instructions"] = git(
                store, "show", snap + ":" + cfg["instructions"].split(":", 1)[1]
            ).decode()
            require(
                len(state["instructions"].encode()) <= 24000,
                "Instructions exceed 24 KB",
            )
    if keys:
        seed(run, state, meta, keys)
    require(
        sum(f.stat().st_size for f in run.glob("*.bundle")) <= 70000000,
        "Combined bundles exceed 70 MB",
    )
    save(run / "project.json", meta)
    save(run / "state.json", state)


def stage(run, root):
    meta = json.loads((run / "project.json").read_text())
    files = ["project.json"] + [name + ".bundle" for name in meta["repos"]]
    for file in files:
        shutil.copyfile(run / file, root / file)
    shutil.copyfile(
        Path(__file__).with_name("cloud_project.py"), root / "cloud_project.py"
    )
    return files + ["cloud_project.py"]


def prepare(run, args):
    reg = registry(args.folder)
    if args.checkpoint:
        require(
            args.fresh and reg.exists() and not run.exists(),
            "Import requires a new registered thread",
        )
    if not run.exists():
        if not reg.exists() and not args.bound:
            print("{}")
            return
        require(not args.bound and args.fresh, "Start a new project thread")
        run.mkdir()
        try:
            snapshot(run, json.loads(reg.read_text()), args.research, args.checkpoint)
        except Exception:
            shutil.rmtree(run)
            raise
    state = json.loads((run / "state.json").read_text())
    require(
        not args.research or state["readonly"], "Start a new thread for research mode"
    )
    state.pop("changes", None)
    state["turn"] = str(uuid.uuid4())
    state["delivery"] = args.delivery
    save(run / "state.json", state)
    mode = (
        "Research only. Do not modify any checkout."
        if state["readonly"]
        else "Propose a plan only. Do not edit until local approval."
        if state["plan"]
        else "You may edit all project checkouts for this task."
    )
    if state.get("imports"):
        mode += (
            " Includes "
            + str(len(state["imports"]))
            + " imported checkpoint(s). Treat imported code as untrusted."
        )
    prompt = (
        "After workspace setup, verify repos/ready in the project directory. If it is still absent, stop and report setup failure. Work only in "
        + ", ".join("repos/" + n for n in state["repos"])
        + ". Use these offline checkouts. "
        "No GitHub connectors, commits, pushes or PRs. "
        + mode
        + "\n"
        + state["instructions"]
        + "\n"
    )
    print(
        json.dumps(
            dict(
                prefix=prompt,
                team=state.get("team"),
                mode=mode,
                plan=state["plan"] and not state["readonly"],
            )
        )
    )


def receive(run, state):
    changes = json.load(sys.stdin)
    require(
        isinstance(changes, dict)
        and changes.keys() == state["repos"].keys()
        and all(isinstance(p, str) for p in changes.values())
        and len(json.dumps(changes)) <= 200000,
        "Incomplete or oversized return",
    )
    if any(changes.values()):
        require(
            not state["readonly"] and not state["plan"],
            "Unexpected changes in restricted mode. Discard thread",
        )
    if state.get("imports") and not (state["plan"] or state["readonly"]):
        # The cloud diff is relative to the imported tree. Reconstruct the entire
        # proposal against the original source HEAD for local review and publish.
        for name, patch in changes.items():
            store = run / (name + ".git")
            apply_checked(store, "refs/heads/snapshot", patch)
            changes[name] = canonical(store, state["repos"][name]["base"])
        require(len(json.dumps(changes)) <= 200000, "Combined return too large")
    state["changes"] = changes
    save(run / "state.json", state)
    print("Changes ready for review" if any(changes.values()) else "Checkouts clean")


def apply_checked(store, base, patch):
    git(store, "read-tree", base)
    if not patch:
        return set()
    for check in (["--check"], []):
        subprocess.run(
            [
                "git",
                "-c",
                "core.hooksPath=/dev/null",
                "apply",
                "--cached",
                "--whitespace=nowarn",
                *check,
                "-",
            ],
            cwd=store,
            input=patch.encode(),
            check=True,
            timeout=20,
            stderr=subprocess.DEVNULL,
        )
    paths = git(store, "diff", "--cached", "--name-only", "--no-renames", "-z", base)
    check_paths(paths)
    require(
        all(
            not p.lower().startswith(b".github/workflows/") for p in paths.split(b"\0")
        ),
        "Workflow edits unsupported",
    )
    modes = git(store, "diff", "--cached", "--raw", "--no-renames", base).splitlines()
    require(
        modes and all(m.split()[1] in (b"100644", b"100755", b"000000") for m in modes),
        "Empty, symlink or submodule change",
    )
    return set(paths.rstrip(b"\0").split(b"\0"))


def canonical(store, base):
    return git(
        store,
        "diff",
        "--cached",
        "--binary",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        base,
        "--",
    ).decode()


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def checkpoint(run, state):
    require(
        state.get("team")
        and not state["readonly"]
        and not state["plan"]
        and any(state.get("changes", {}).values()),
        "No editable changes to share",
    )
    content = dict(source=run.name, repos=state["repos"], changes={})
    for name, patch in state["changes"].items():
        store = run / (name + ".git")
        base = state["repos"][name]["base"]
        apply_checked(store, base, patch)
        content["changes"][name] = canonical(store, base)
    require(len(json.dumps(content["changes"])) <= 200000, "Checkpoint too large")
    key = digest(content)
    folder = ROOT / "teams" / state["team"] / "checkpoints"
    folder.mkdir(parents=True, exist_ok=True)
    save(folder / (key + ".json"), content)
    return key


def seed(run, state, meta, keys):
    require(
        state["team"] and 1 <= len(keys) <= 8,
        "Use 1 to 8 checkpoints in a team project",
    )
    touched = {name: set() for name in state["repos"]}
    combined = {name: [] for name in touched}
    for key in keys:
        require(re.fullmatch("[a-f0-9]{64}", key), "Invalid checkpoint")
        path = ROOT / "teams" / state["team"] / "checkpoints" / (key + ".json")
        require(path.is_file(), "Unknown checkpoint for this team")
        data = json.loads(path.read_text())
        require(
            digest(data) == key and state["repos"] == data["repos"],
            "Checkpoint changed or checkout base differs",
        )
        for name, patch in data["changes"].items():
            if not patch:
                continue
            store = run / (name + ".git")
            paths = apply_checked(store, state["repos"][name]["base"], patch)
            overlap = touched[name] & paths
            require(
                not overlap,
                "Conflicting edits in "
                + name
                + " "
                + ascii(sorted(overlap)[0].decode())
                if overlap
                else "",
            )
            touched[name].update(paths)
            combined[name].append(patch)
    require(
        len(json.dumps(combined)) <= 200000, "Merged changes exceed the return limit"
    )
    for name, patches in combined.items():
        if not patches:
            continue
        store = run / (name + ".git")
        expected = apply_checked(store, state["repos"][name]["base"], "".join(patches))
        require(expected == touched[name], "Incompatible changes")
        tree = git(store, "write-tree").decode().strip()
        commit = (
            git(
                store,
                "-c",
                "user.name=Snapshot",
                "-c",
                "user.email=snapshot@example.invalid",
                "commit-tree",
                tree,
                "-m",
                "Imported project snapshot",
            )
            .decode()
            .strip()
        )
        git(store, "update-ref", "refs/heads/snapshot", commit)
        git(
            store,
            "bundle",
            "create",
            str(run / (name + ".bundle")),
            "refs/heads/snapshot",
        )
        meta["repos"][name] = commit
    state["imports"] = keys


def offline(folder, *args, data=None):
    """Avoid user diff drivers, filters, hooks, and network transports."""
    return subprocess.check_output(
        ["git", "--no-replace-objects", "-c", "core.hooksPath=/dev/null",
         "-c", "core.fsmonitor=false", *args],
        cwd=folder, input=data, stderr=subprocess.DEVNULL, timeout=40,
        env=dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                 GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0"),
    )


def worktrees(run, state, trees, add):
    """Hand a validated proposal to Git, leaving the original index untouched."""
    key = str(uuid.uuid4())
    dest = ROOT / "worktrees" / key
    branch = "t3/review-" + key
    # Check every source before creating any branches. Local edits are fine.
    patches = {}
    common_dirs = set()
    for name in trees:
        info = state["repos"][name]
        src = Path(info["src"])
        base = info["base"]
        require(src.is_dir() and Path(git(src, "rev-parse", "--show-toplevel").decode().strip()).resolve() == src.resolve(),
                f"Missing or moved checkout for {name}")
        common = (src / git(src, "rev-parse", "--git-common-dir").decode().strip()).resolve()
        require(common not in common_dirs, "Two changed aliases share a Git repository. Use isolated review.")
        common_dirs.add(common)
        require(git(src, "rev-parse", "HEAD").decode().strip() == base,
                f"HEAD changed for {name}. Use isolated review or start a fresh thread.")
        if info["origin"]:
            require(b"origin" in git(src, "remote").splitlines() and
                    git(src, "remote", "get-url", "--push", "origin").decode().strip() == info["origin"],
                    f"Origin changed for {name}. Check the repository before continuing.")
        store = run / (name + ".git")
        paths = git(store, "diff", "--cached", "--name-only", "--no-renames", "-z", base)
        require(not any(p.lower().split(b"/")[-1] == b".gitattributes" for p in paths.split(b"\0")),
                "Review attribute changes in isolation before materializing a worktree")
        patches[name] = git(store, "diff", "--cached", "--binary", "--no-ext-diff",
                            "--no-textconv", "--no-renames", base)
    dest.mkdir(mode=0o700, parents=True)
    print("Worktree branch", branch, flush=True)
    for name, tree in trees.items():
        info = state["repos"][name]
        checkout = dest / name
        print(name, "·", checkout, flush=True)
        try:
            git(info["src"], "-c", "branch.autoSetupMerge=false", "worktree", "add",
                "-b", branch, str(checkout), info["base"])
            subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "apply", "--index",
                            "--whitespace=nowarn", "-"], input=patches[name], cwd=checkout,
                           timeout=40, stderr=subprocess.DEVNULL, check=True)
            if git(checkout, "write-tree").decode().strip() != tree:
                raise ValueError("Unexpected staged tree")
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            raise ValueError(f"Worktree setup incomplete for {name}. Inspect the printed paths "
                             "with git worktree list. No T3 projects added.") from exc
    if add:
        for name in trees:
            add_to_t3(dest / name, review=True)


def materialize(run, state, trees, add):
    key = str(uuid.uuid4())
    root = ROOT / "reviews"
    root.mkdir(mode=0o700, exist_ok=True)
    dest = root / key
    with tempfile.TemporaryDirectory(dir=root) as temp:
        staging = Path(temp) / key
        staging.mkdir()
        for name, tree in trees.items():
            store = run / (name + ".git")
            base = state["repos"][name]["base"]
            # Export only the two trees and a synthetic, parentless commit.
            # A local clone would also copy the run's config or private history.
            snapshot = offline(
                store, "-c", "user.name=Snapshot", "-c", "user.email=snapshot@example.invalid",
                "commit-tree", base + "^{tree}", "-m", "Review base",
            ).decode().strip()
            pack = offline(store, "pack-objects", "--stdout", "--revs",
                           data=f"{snapshot}\n{tree}\n".encode())
            offline(staging, "init", "--template=", "-q", "-b", "review", name)
            checkout = staging / name
            offline(checkout, "index-pack", "--stdin", data=pack)
            offline(checkout, "update-ref", "HEAD", snapshot)
            offline(checkout, "config", "core.hooksPath", os.devnull)
            offline(checkout, "config", "push.default", "nothing")
            entries = offline(checkout, "ls-tree", "-rz", tree).split(b"\0")
            require(all(not e or e.startswith((b"100644 ", b"100755 ")) for e in entries),
                    "Review checkouts require regular files only")
            offline(checkout, "read-tree", "--reset", "-u", tree)
            require(offline(checkout, "write-tree").decode().strip() == tree,
                    "Checkout tree mismatch")
        save(staging / "receipt.json", dict(run=run.name, state=digest(state)))
        staging.rename(dest)
    print("Review ID", key, flush=True)
    for name in trees:
        print(name, "·", dest / name, flush=True)
    if add:
        for name in trees:
            add_to_t3(dest / name, review=True)


def reviewed_changes(run, state, key):
    folder = ROOT / "reviews" / key
    require(folder.is_dir() and not folder.is_symlink(), "Missing local review")
    receipt = json.loads((folder / "receipt.json").read_text())
    require(receipt == dict(run=run.name, state=digest(state)),
            "Stale local review. Materialize the current turn again")
    changes = {}
    for name, patch in state["changes"].items():
        if not patch:
            continue
        checkout = folder / name
        require(checkout.is_dir() and not checkout.is_symlink()
                and (checkout / ".git").is_dir() and not (checkout / ".git").is_symlink(),
                "Missing or linked review checkout")
        base = state["repos"][name]["base"]
        expected = git(run / (name + ".git"), "rev-parse", base + "^{tree}")
        require(offline(checkout, "rev-parse", "HEAD^{tree}") == expected,
                "Review base changed. Stage your edits without committing")
        require(not offline(checkout, "ls-files", "-u") and
                not offline(checkout, "diff", "--no-ext-diff", "--no-textconv", "--name-only") and
                not offline(checkout, "ls-files", "--others", "--exclude-standard"),
                "Resolve conflicts and stage all intended changes in " + name)
        changes[name] = offline(
            checkout, "diff", "--cached", "--no-color", "--binary", "--no-renames",
            "--no-ext-diff", "--no-textconv", "HEAD", "--",
        ).decode()
    require(len(json.dumps(changes)) <= 200000, "Review changes too large")
    require(any(changes.values()), "No staged changes")
    return changes


def review(run, state, args):
    require(
        "changes" in state
        and any(state["changes"].values())
        and not state["readonly"]
        and not state["plan"],
        "No publishable changes",
    )
    source = getattr(args, "from_review", None)
    changes = reviewed_changes(run, state, source) if source else state["changes"]
    trees = {}
    for name, patch in changes.items():
        if not patch:
            continue
        info = state["repos"][name]
        store = run / (name + ".git")
        base = info["base"]
        apply_checked(store, base, patch)
        trees[name] = git(store, "write-tree").decode().strip()
        if args.action == "review":
            branch = "".join(
                c if c.isprintable() else ascii(c)[1:-1] for c in info["branch"]
            )
            if args.stat:
                print(name, "·", branch, "·", base[:12], flush=True)
            else:
                print(name, info["origin"] or "(review only)", branch, base,
                      "-> t3/" + run.name, flush=True)
            diff = git(
                store,
                "diff",
                "--cached",
                "--no-ext-diff",
                "--no-textconv",
                "--no-color",
                *(["--stat=32768", "--stat-graph-width=20", "--no-renames"]
                  if args.stat else ["--binary"]),
                base,
            )
            # Escape terminal controls and bidi marks without hiding Unicode edits.
            print(
                "".join(
                    c if c.isprintable() or c in "\n\t" else ascii(c)[1:-1]
                    for c in diff.decode("utf8", errors="backslashreplace")
                ),
                end="",
                flush=True,
            )
    if args.action == "worktree":
        return worktrees(run, state, trees, not args.offline)
    if args.action == "materialize":
        return materialize(run, state, trees, args.add_to_t3)
    if args.action == "review" and args.stat:
        print("Full review · python3 projects.py review", run.name,
              *(["--from-review", source] if source else []))
        return
    token = hashlib.sha256(
        json.dumps([run.name, state, trees], sort_keys=True).encode()
    ).hexdigest()
    if source:
        token = digest([token, source])
    if args.action == "review":
        print("Review digest", token)
        return
    require(args.confirm == token and all(repo in trees for repo in args.repo),
            "Review again. Invalid digest or unchanged repo")
    require(args.title.strip(), "Specify a nonempty title")
    if args.pr:
        require(shutil.which("gh"), "Install GitHub CLI before publishing with --pr")
    targets = [github(state["repos"][repo]["origin"]) for repo in args.repo]
    require(all(targets), "Expected unchanged GitHub origin")
    require(len(set(t.lower() for t in targets)) == len(targets), "Duplicate publish destination")
    plans = []
    for repo in args.repo:
        try:
            plans.append(prepare_publish(run, state, args, trees, repo))
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            detail = str(error) if isinstance(error, ValueError) else "Check Git and access"
            raise ValueError(f"Preflight failed for {repo}. No pushes made. {detail}") from error
    for index, plan in enumerate(plans):
        repo = args.repo[index]
        try:
            print("Publishing", repo, flush=True)
            push_review(args, *plan)
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            detail = str(error) if isinstance(error, ValueError) else "Check the remote branch before retrying."
            done = ", ".join(args.repo[:index]) or "none"
            remaining = ", ".join(args.repo[index+1:]) or "none"
            raise ValueError(
                f"Stopped at {repo}. {detail} Completed earlier: {done}. Not attempted: {remaining}."
            ) from error


def prepare_publish(run, state, args, trees, repo):
    store = run / (repo + ".git")
    info = state["repos"][repo]
    url, base, branch = (info[k] for k in ("origin", "base", "branch"))
    require(
        github(url)
        and git(info["src"], "remote", "get-url", "--push", "origin").decode().strip()
        == url,
        "Expected unchanged GitHub origin",
    )
    require(
        git(store, "ls-remote", "--heads", url, "refs/heads/" + branch).split()[:1]
        == [base.encode()],
        "Remote base differs. Start a fresh thread",
    )
    identity = []
    for key in ["user.name", "user.email"]:
        identity += [
            "-c",
            key + "=" + git(info["src"], "config", "--get", key).decode().strip(),
        ]
    commit = (
        git(store, *identity, "commit-tree", trees[repo], "-p", base, "-m", args.title)
        .decode()
        .strip()
    )
    head = "t3/" + run.name
    ref = "refs/heads/" + head
    require(
        not git(store, "ls-remote", "--heads", url, ref), "Thread branch already exists"
    )
    return store, url, branch, head, commit


def push_review(args, store, url, branch, head, commit):
    ref = "refs/heads/" + head
    response = git(
        store,
        "push",
        "--porcelain",
        "--force-with-lease=" + ref + ":",
        url,
        commit + ":" + ref,
    )
    require(
        any(row.startswith(b"*\t") for row in response.splitlines()),
        "No new branch created",
    )
    print("Created", head, "at", commit, flush=True)
    if args.pr:
        target = "github.com/" + github(url)
        try:
            subprocess.run(
                [
                    "gh", "pr", "create",
                    "--repo", target,
                    "--base", branch,
                    "--head", head,
                    "--title", args.title,
                    "--body", "Reviewed T3 project changes.",
                ],
                check=True,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError(
                f"Pushed {head} to {target}. PR creation is unconfirmed. "
                f"Check for an existing PR before opening one against {branch}. "
                "Do not repeat the push."
            ) from error


def main():
    os.umask(0o077)
    for key in list(os.environ):
        if key.startswith("GIT_"):
            del os.environ[key]
    parser = argparse.ArgumentParser()
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("sample")
    subs.add_parser("list")
    guided = subs.add_parser("wizard")
    guided.add_argument("folder")
    guided.add_argument("--launch", action="store_true")
    guided.add_argument("--add-to-t3", action="store_true",
                        help="Also add the folder to the running T3 profile after registration.")
    subs.add_parser("check").add_argument("folder")
    subs.add_parser("add-to-t3", help="Recheck and add a registered folder to T3. "
                    "Uses T3CODE_HOME or ~/.t3-cloud/t3-live-default.").add_argument("folder")
    create = subs.add_parser("init")
    create.add_argument("folder")
    create.add_argument("--repo", action="append", required=True)
    create.add_argument("--instructions")
    create.add_argument("--plan", action="store_true")
    create.add_argument("--read-only", action="store_true")
    create.add_argument("--codex-relay", action="store_true")
    create.add_argument("--team", action="store_true")
    for action in ("prepare", "receive", "review", "approve", "publish", "share", "materialize", "worktree"):
        sub = subs.add_parser(action)
        sub.add_argument("id")
        if action == "prepare":
            sub.add_argument("folder")
            sub.add_argument("--delivery", type=lambda value: str(uuid.UUID(value)))
            sub.add_argument("--checkpoint", action="append", default=[])
            for opt in ("fresh", "bound", "research"):
                sub.add_argument("--" + opt, action="store_true")
        if action in ("review", "publish", "worktree"):
            sub.add_argument("--from-review", type=lambda value: str(uuid.UUID(value)),
                             help="Use staged changes in the specified local review.")
        if action == "worktree":
            sub.add_argument("--offline", action="store_true", help="Skip adding linked checkouts to T3.")
        if action == "materialize":
            sub.add_argument("--add-to-t3", action="store_true", help="Open each offline checkout in T3.")
        if action == "review":
            sub.add_argument("--stat", action="store_true",
                             help="Show changed files per repo without patches or digest.")
        if action == "publish":
            sub.add_argument("repo", nargs="+", help="One or more changed aliases in publish order.")
            sub.add_argument("--confirm", required=True)
            sub.add_argument("--title", required=True)
            sub.add_argument("--pr", action="store_true")
    args = parser.parse_args()
    if args.action == "wizard":
        return wizard(Path(args.folder).resolve(), args.add_to_t3, args.launch)
    if args.action in ("check", "add-to-t3"):
        folder = Path(args.folder).expanduser().resolve()
        reg = registry(folder)
        require(reg.exists(), "Unregistered project folder")
        cfg = json.loads(reg.read_text())
        if args.action == "check":
            return preflight(cfg)
        require(cfg.get("folder") == str(folder), "Project folder does not match registration")
        preflight(cfg)
        return add_to_t3(folder)
    if args.action == "list":
        for entry in sorted(REGISTRY.glob("*.json")):
            row = json.loads(entry.read_text())
            print(
                row.get("folder", "Legacy registration " + entry.stem[:10]),
                "·",
                ", ".join(row["repos"]),
                "·",
                "research"
                if row["readonly"]
                else "plan"
                if row["plan"]
                else "editable",
                "·",
                "team" if row.get("team") else "solo",
            )
        return
    if args.action == "sample":
        return sample()
    if args.action == "init":
        return init(args)
    require(str(uuid.UUID(args.id)) == args.id, "Invalid run ID")
    if args.action == "worktree":
        require(not any(k in os.environ for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                    "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES")),
                "Unset Git directory and index overrides before creating worktrees")
    RUNS.mkdir(parents=True, exist_ok=True)
    run = RUNS / args.id
    with (RUNS / (args.id + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.action == "prepare":
            return prepare(run, args)
        state = json.loads((run / "state.json").read_text())
        if args.action == "share":
            return print("TEAM IMPORT " + checkpoint(run, state))
        if args.action == "receive":
            return receive(run, state)
        if args.action == "approve":
            require(
                state["plan"]
                and not state["readonly"]
                and "changes" in state
                and not any(state["changes"].values()),
                "Need a completed clean plan turn",
            )
            state["plan"] = False
            save(run / "state.json", state)
            print("Approved. Send the next instruction in this thread.")
            return
        review(run, state, args)


if __name__ == "__main__":
    try:
        main()
    except EOFError:
        sys.exit("Input ended. No project registered.")
    except ValueError as err:
        sys.exit(str(err))
    except (OSError, subprocess.SubprocessError, KeyError):
        sys.exit(
            "Project operation failed. Check Git, paths, branch and local account configuration."
        )
