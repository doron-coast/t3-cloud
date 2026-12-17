"""Install a local source release without changing shell startup files."""
import argparse
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import sys
import tempfile
import subprocess
import uuid

from release import FILES

SOURCE = Path(__file__).resolve().parent
ROOT = Path.home() / ".local/share/t3-cloud"
CURRENT = ROOT / "current"
PREVIOUS = ROOT / "previous"
COMMAND = Path.home() / ".local/bin/t3-cloud"


def target(link):
    if not link.is_symlink():
        if link.exists():
            raise ValueError(f"Existing path is not a managed link: {link}")
        return None
    dest = link.readlink()
    if (dest.parent != ROOT or not dest.name.startswith("release-")
            or dest.is_symlink() or not (dest / "t3-cloud").is_file()):
        raise ValueError(f"Unrecognized installation at {link}")
    return dest


def point(link, dest):
    tmp = link.with_name("." + uuid.uuid4().hex)
    tmp.symlink_to(dest)
    try:
        tmp.replace(link)
    finally:
        tmp.unlink(missing_ok=True)


def stage(source=SOURCE, files=FILES):
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=ROOT) as directory:
        staged = Path(directory) / "package"
        for name in files:
            src = source / name
            if src.resolve() != src or not src.is_file():
                raise ValueError(f"Invalid package file {name}")
            data = src.read_bytes()
            digest.update(name.encode() + b"\\0" + hashlib.sha256(data).digest())
            dest = staged / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            dest.chmod(0o700 if name in ("t3-cloud", "start.sh", "bridge.mjs",
                        "simulator.mjs", "fixtures/bootstrap.sh", "test/claude", "test/codex") else 0o600)
        dest = ROOT / ("release-" + digest.hexdigest()[:20])
        if dest.is_symlink():
            raise ValueError("Unexpected link in release directory")
        if dest.exists():
            for name in files:
                path = dest / name
                if path.resolve() != path or path.read_bytes() != (staged / name).read_bytes():
                    raise ValueError("Installed files changed. Inspect the release before reinstalling.")
            if set((dest / "workflows").iterdir()) != {dest / n for n in files if n.startswith("workflows/")}:
                raise ValueError("Unexpected workflow in installed release")
        else:
            staged.rename(dest)
        return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--start", action="store_true", help="Install, run offline checks and start stock T3")
    mode.add_argument("--rollback", action="store_true", help="Swap back to the previous installed source")
    args = parser.parse_args()
    activate(args.rollback)
    if args.start:
        status = subprocess.run([sys.executable, COMMAND, "doctor"])
        if status.returncode:
            sys.exit("Installed. Resolve the checks above before running t3-cloud start.")
        if (not (Path.home() / ".t3-cloud/t3-live-default/userdata/settings.json").exists()
                and sys.stdin.isatty() and sys.stdout.isatty()
                and input("Open Claude for folder trust first? Type /exit there to continue. [y/N] ").lower().strip() in ("yes", "y")):
            if subprocess.run([sys.executable, COMMAND, "trust"]).returncode:
                sys.exit("Claude setup stopped. Run t3-cloud trust to retry.")
        os.execv(sys.executable, [sys.executable, str(COMMAND), "start"])


def activate(rollback=False, source=SOURCE, files=FILES):
    if sys.version_info < (3, 11):
        raise ValueError("Use Python 3.11 or newer")
    os.umask(0o077)
    if ROOT.is_symlink():
        raise ValueError("Refusing a linked install root")
    ROOT.mkdir(parents=True, exist_ok=True)
    COMMAND.parent.mkdir(parents=True, exist_ok=True)
    if COMMAND.is_symlink():
        if COMMAND.readlink() != CURRENT / "t3-cloud":
            raise ValueError("Existing t3-cloud command belongs to another installation")
    elif COMMAND.exists():
        raise ValueError("Existing t3-cloud command will not be replaced")
    current, previous = target(CURRENT), target(PREVIOUS)
    dest = previous if rollback else stage(source, files)
    if not dest:
        raise ValueError("No previous installation available")
    if dest != current:
        if current:
            point(PREVIOUS, current)
        point(CURRENT, dest)
    if not COMMAND.is_symlink():
        COMMAND.symlink_to(CURRENT / "t3-cloud")
    print("Installed in", ROOT)
    if shutil.which("t3-cloud") != str(COMMAND):
        print('For this terminal run  export PATH="$HOME/.local/bin:$PATH"')
    if "--start" not in sys.argv:
        print("Next run  t3-cloud doctor")
    if current and current != dest:
        print("Restart T3 to load the selected version. Profiles and projects were left in place.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(str(error))
