"""Update only the default live profile created by start.sh after a move."""

import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import secrets


def require(condition, message="Unrecognized or customized profile. Review it manually."):
    if not condition:
        raise ValueError(message)


def unique_fields(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate settings keys. Review the profile manually.")
    return obj


def absolute(value):
    require(isinstance(value, str) and os.path.isabs(value) and ".." not in Path(value).parts)
    return Path(value)


def managed(settings):
    require(isinstance(settings, dict))
    providers = settings.get("providerInstances")
    require(isinstance(providers, dict) and set(providers) == {
        "codex", "claudeAgent", "codex-cloud", "claude-cloud"
    })
    for key in ("codex", "claudeAgent"):
        item = providers[key]
        require(isinstance(item, dict) and item.get("enabled") is False and
                item == {"driver": key, "enabled": False, "config": {}})
    configs = {}
    for key, display, script, flags in (
        ("codex-cloud", "Codex Cloud (live)", "bridge.mjs", ["--codex"]),
        ("claude-cloud", "Claude Cloud", "claude.mjs", []),
    ):
        item = providers[key]
        require(isinstance(item, dict) and item.get("enabled") is True)
        cfg = item.get("config")
        require(item == {"driver": "acpRegistry", "enabled": True,
                         "displayName": display, "config": cfg})
        require(isinstance(cfg, dict) and set(cfg) == {"source", "commandPath", "commandArgs"}
                and cfg["source"] == "local")
        require(absolute(cfg["commandPath"]).name == "node")
        args = cfg["commandArgs"]
        require(isinstance(args, list) and len(args) == len(flags) + 2 and args[1:-1] == flags)
        require(absolute(args[0]).name == script and absolute(args[-1]).name == key.split("-")[0])
        configs[key] = cfg
    codex, claude = configs.values()
    require(codex["commandPath"] == claude["commandPath"])
    require(Path(codex["commandArgs"][0]).parent == Path(claude["commandArgs"][0]).parent)
    return codex, claude


def read_private(folder):
    # Never follow a settings symlink, even if the file changed after inspection.
    fd = os.open("settings.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1,
                "Expected an owned, regular settings file without links.")
        return source.read()


def install(directory, folder, raw, replacement):
    def save(suffix, data):
        name = "settings.json." + secrets.token_hex(8) + suffix
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=folder)
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
        except BaseException:
            os.unlink(name, dir_fd=folder)
            raise
        return name

    require(os.path.samestat(directory.stat(), os.fstat(folder)), "Profile directory changed.")
    backup = save(".bak", raw)
    print("Private backup:", ascii(str(directory / backup)))
    pending = save(".tmp", replacement)
    try:
        require(read_private(folder) == raw, "Settings changed. Stop T3 and retry.")
        os.replace(pending, "settings.json", src_dir_fd=folder, dst_dir_fd=folder)
    except BaseException:
        os.unlink(pending, dir_fd=folder)
        raise


def rebind(directory, folder, apply):
    raw = read_private(folder)
    settings = json.loads(raw.decode(), object_pairs_hook=unique_fields)
    codex, claude = managed(settings)
    package = Path(__file__).absolute().parent
    require(not Path(__file__).is_symlink(),
            "Refusing a linked rebind script.")
    targets = {}
    for name in ("node", "codex", "claude"):
        path = shutil.which(name)
        require(path and os.path.isabs(path) and Path(path).is_file(),
                f"Expected an installed {name} command on an absolute PATH entry.")
        # Match start.sh: process.execPath for node, command -v for provider launchers.
        targets[name] = str(Path(path).resolve(strict=True)) if name == "node" else path
    require(Path(targets["node"]).name == "node", "Unexpected Node executable name.")
    changed = False
    for cfg, name, script in ((codex, "codex", "bridge.mjs"), (claude, "claude", "claude.mjs")):
        adapter = package / script
        require(adapter.is_file() and not adapter.is_symlink(), f"Missing or linked {script}.")
        args = cfg["commandArgs"]
        for obj, key, target in ((cfg, "commandPath", targets["node"]),
                                 (args, 0, str(adapter)), (args, -1, targets[name])):
            if obj[key] != target:
                print(name, ascii(obj[key]), "->", ascii(target))
                obj[key] = target
                changed = True
    if not changed:
        print("Already current. No changes.")
    elif not apply:
        print("Preview only. Stop T3 and run t3-cloud rebind --apply to update.")
    else:
        replacement = json.dumps(settings, indent=2, allow_nan=False).encode()
        install(directory, folder, raw, replacement)
        print("Updated default live profile. Restart with t3-cloud start.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Back up and update after stopping T3.")
    args = parser.parse_args()
    directory = Path.home()
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    folder = os.open(directory, flags)
    try:
        for part in (".t3-cloud", "t3-live-default", "userdata"):
            child = os.open(part, flags, dir_fd=folder)
            os.close(folder)
            folder = child
            directory /= part
        print("Default live settings:", ascii(str(directory / "settings.json")))
        rebind(directory, folder, args.apply)
    finally:
        os.close(folder)


if __name__ == "__main__":
    try:
        main()
    except OSError as exc:
        raise SystemExit(f"Check the existing profile and file permissions. {exc.strerror}")
    except ValueError as exc:
        raise SystemExit(str(exc))
