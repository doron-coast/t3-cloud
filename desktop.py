"""Install into a stopped stock T3 profile without taking over unrelated settings."""
import json
import os
from pathlib import Path
import shutil
import sys
import uuid

root = Path(__file__).resolve().parent
base = Path(os.environ["T3CODE_HOME"]).expanduser().resolve()
data = base / "userdata"
settings = data / "settings.json"
flows = base / "workflows"
record = base / "t3-cloud-install.json"


def write(file, text):
    tmp = file.with_name("." + uuid.uuid4().hex)
    with tmp.open("x") as stream:
        stream.write(text)
    tmp.replace(file)


def install(action):
    if (data / "server-runtime.json").exists():
        sys.exit("Quit T3 and stop its background service before changing the profile.")
    if any(p.is_symlink() for p in (data, settings, flows, record)):
        sys.exit("Refusing linked profile files.")
    original = settings.read_text() if settings.exists() else "{}"
    config = json.loads(original)
    providers = config.setdefault("providerInstances", {})
    prior = json.loads(record.read_text()) if record.exists() else {}
    if prior:
        for name, expected in prior["providers"].items():
            if providers.get(name) != expected:
                sys.exit(f"Review changed provider {name} before continuing.")
        for name, expected in prior["flows"].items():
            path = flows / name
            if path.is_symlink() or path.read_text() != expected:
                sys.exit(f"Review changed workflow {name} before continuing.")
    if action == "remove":
        if not prior:
            sys.exit("No managed installation in this profile.")
        for name in prior["providers"]:
            del providers[name]
        if not providers and prior["noProviders"]:
            config.pop("providerInstances")
        if config.get("workflowsEnabled") is True and not any(
            p.name not in prior["flows"] for p in flows.iterdir()
        ):
            config.pop("workflowsEnabled")
            if prior["enabled"] is not None:
                config["workflowsEnabled"] = prior["enabled"]
        write(settings, json.dumps(config, indent=2))
        for name in prior["flows"]:
            (flows / name).unlink()
        record.unlink()
        print("Removed managed providers and workflows. Project data retained.")
        return
    if os.getenv("T3CODE_WORKFLOWS"):
        sys.exit("Custom workflow directory detected. Use the isolated launcher.")
    tools = {k: shutil.which(k) for k in ("node", "t3", "codex", "claude", "python3")}
    for name, path in tools.items():
        if not path or not Path(path).is_absolute():
            sys.exit("Missing absolute executable for " + name)
    if not (Path.home()/".t3-cloud/relay.json").is_file():
        sys.exit("Configure the relay first with python3 setup.py.")
    env = dict(base=str(base), root=str(root), tools=tools)
    items = {}
    for name in ("codex", "claude"):
        key = name + "-cloud"
        if key in providers and key not in prior.get("providers", {}):
            sys.exit("Existing provider conflict: " + key)
        items[key] = dict(driver="acpRegistry", enabled=True, displayName=name.title()+" Cloud",
                          config=dict(source="local", commandPath=tools["node"],
                                      commandArgs=[str(root/"desktop-entry.mjs"), json.dumps(env), name]))
    files = {p.name:p.read_text() for p in (root/"workflows").glob("cloud-*.mjs")}
    files["cloud-routing.mjs"] = "const host = " + json.dumps(env) + ";\n" + (root/"routing.template").read_text()
    for name in files:
        path = flows/name
        if path.is_symlink() or path.exists() and name not in prior.get("flows", {}):
            sys.exit("Existing workflow conflict: " + name)
    if config.get("workflowsEnabled") is not True and flows.exists() and any(
        f.name not in prior.get("flows", {}) for f in flows.iterdir()
    ):
        sys.exit("Review existing workflows and enable them in T3 first.")
    data.mkdir(parents=True, exist_ok=True)
    flows.mkdir(exist_ok=True)
    state = dict(providers=items, flows=files, enabled=prior.get("enabled", config.get("workflowsEnabled")),
                 noProviders=prior.get("noProviders", "providerInstances" not in json.loads(original)))
    if settings.exists() and not prior:
        write(base/("settings-before-cloud-"+uuid.uuid4().hex+".json"), original)
    providers.update(items)
    config["workflowsEnabled"] = True
    for name, text in files.items():
        write(flows/name, text)
    write(record, json.dumps(state))
    write(settings, json.dumps(config, indent=2))
    print("Installed in", base, "— open T3 normally.")


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] not in (["install"], ["remove"]):
        sys.exit("Use t3-cloud desktop install or remove.")
    install(sys.argv[1])
