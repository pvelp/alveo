"""One local, operator-selected Codex plugin action. Run with python3 -I."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKET = "alveo-local"
PLUGIN = "alveo@alveo-local"
VERSION = "0.1.0"
CLIENT = "codex-cli 0.175.0"
LISTING = ".agents/plugins/marketplace.json"
SKILL = "skills/alveo-start/SKILL.md"
PINS = {
    LISTING: "96de5950e39d6a9b3931372938886fd179504ebe7c2fdc4a24340c46062929d9",
    ".codex-plugin/plugin.json": "677cce47692e62e89b3f6f0720b9f7e1c658a0a24dbb0fc59e95e5ec0ec4811d",
    SKILL: "566c0aa68896064517c5ee1c2417359cb304c3f325911888e69052eb186353f7",
}


def check_file(path, name):
    if (
        path.resolve(strict=True) != path
        or not path.is_file()
        or hashlib.sha256(path.read_bytes()).hexdigest() != PINS[name]
    ):
        raise ValueError("Unexpected catalog or plugin content.")


def check_plugin(folder):
    for name in PINS.keys() - {LISTING}:
        check_file(folder / name, name)
    for path in folder.rglob("*"):
        if path.is_symlink() or (
            not path.is_dir() and path.relative_to(folder).as_posix() not in PINS.keys() - {LISTING}
        ):
            raise ValueError("Unexpected file in plugin catalog.")


def rows(data, key):
    values = data.get(key)
    if not isinstance(values, list) or not all(isinstance(item, dict) for item in values):
        raise ValueError("Unrecognized client list.")
    return values


def state(host, cache):
    markets = rows(host("marketplace", "list"), "marketplaces")
    matching = [item for item in markets if item["name"] == MARKET]
    local = {"sourceType": "local", "source": str(ROOT)}
    if matching and (
        len(matching) != 1
        or matching[0].get("root") != str(ROOT)
        or matching[0].get("marketplaceSource") != local
    ):
        raise ValueError("Check the existing marketplace source.")
    installed = rows(host("list"), "installed")
    plugins = [item for item in installed if item["pluginId"] == PLUGIN]
    if plugins:
        item = plugins[0]
        if (
            len(plugins) != 1
            or not matching
            or item.get("marketplaceSource") != local
            or item.get("source") != {"source": "local", "path": str(ROOT / "plugins/alveo")}
            or item.get("version") != VERSION
            or item.get("installed") is not True
        ):
            raise ValueError("Check the existing plugin source or version.")
        check_plugin(cache)
        if item.get("enabled") is not True:
            raise ValueError("Review the disabled plugin in Codex.")
    elif cache.exists() or cache.is_symlink() or cache.resolve() != cache:
        raise ValueError("Check unmanaged plugin cache before continuing.")
    return bool(matching), bool(plugins)


def configure(action, host, home):
    cache = home / "plugins/cache" / MARKET / "alveo" / VERSION
    check_file(ROOT / LISTING, LISTING)
    check_plugin(ROOT / "plugins/alveo")
    registered, installed = state(host, cache)
    if action == "preview":
        status = "Already installed" if installed else "Ready to install"
        verb = "Reuse" if registered else "Register"
        return (
            f"{status}: {PLUGIN}. {verb} {MARKET} from {ROOT} in {home}. "
            "--remove keeps the marketplace."
        )
    if action == "remove":
        if installed:
            if host("remove", PLUGIN).get("pluginId") != PLUGIN or state(host, cache)[1]:
                raise ValueError("Check plugin removal in Codex.")
        return "Plugin absent. Marketplace registration left unchanged."
    if action != "install":
        raise ValueError("Unknown action.")
    if not registered:
        receipt = host("marketplace", "add", str(ROOT))
        if receipt.get("marketplaceName") != MARKET or receipt.get("installedRoot") != str(ROOT):
            raise ValueError("Check marketplace registration in Codex.")
        print("Marketplace registered. It remains if installation stops.", file=sys.stderr)
        if state(host, cache) != (True, False):
            raise ValueError("Recheck the marketplace before installing.")
    if not installed:
        receipt = host("add", PLUGIN)
        if receipt.get("pluginId") != PLUGIN or not state(host, cache)[1]:
            raise ValueError("Check the plugin installation in Codex.")
    return "ALVEO is enabled. Open a new project chat and ask ALVEO to start."


def run(action, command):
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).resolve()
    env = {**os.environ, "CODEX_HOME": str(home)}

    def invoke(*args):
        return subprocess.run(
            [*command, *args], env=env, cwd=ROOT, timeout=20, check=True, capture_output=True
        ).stdout

    def host(*args):
        response = json.loads(invoke("plugin", *args, "--json"))
        if not isinstance(response, dict):
            raise ValueError("Unexpected client response.")
        return response

    if invoke("--version").strip() != CLIENT.encode():
        raise ValueError("This installer requires Codex 0.175.0.")
    return configure(action, host, home)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--install", action="store_true", help=f"register {ROOT} and add {PLUGIN}")
    actions.add_argument("--remove", action="store_true", help=f"remove only {PLUGIN}")
    parser.add_argument("--codex", default="codex", help="trusted Codex CLI path")
    args = parser.parse_args()
    action = "install" if args.install else "remove" if args.remove else "preview"
    try:
        binary = shutil.which(args.codex)
        if not binary:
            raise ValueError("Codex CLI unavailable.")
        print(run(action, [str(Path(binary).absolute())]))
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        reason = str(exc) if type(exc) is ValueError else "Client or catalog check failed."
        sys.exit(f"{reason} Inspect Codex before retrying. Offline fallback: alveo start --guide")


if __name__ == "__main__":
    main()
