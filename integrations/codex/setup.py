"""One local, operator-selected Codex plugin action. Run with python3 -I."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKET = "alveo-local"
PLUGIN = "alveo@alveo-local"
VERSION = "0.1.0"
# Local catalog actions only. Worker qualification uses its own runtime pins.
BUNDLED_VERSION = "codex-cli 0.180.0-alpha.5.1"
CLIENTS = ("codex-cli 0.175.0", BUNDLED_VERSION)
CHATGPT_BINARY = Path(
    "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
)
CHATGPT_SHA256 = "f1216cc853fff4bb8a82febef6aa2b6f5569741df1d35fd69c778127b9e1e268"
LISTING = ".agents/plugins/marketplace.json"
SKILL = "skills/alveo-start/SKILL.md"
PINS = {
    LISTING: "96de5950e39d6a9b3931372938886fd179504ebe7c2fdc4a24340c46062929d9",
    ".codex-plugin/plugin.json": "677cce47692e62e89b3f6f0720b9f7e1c658a0a24dbb0fc59e95e5ec0ec4811d",
    SKILL: "d77e44ec42ff6cd209d41e64b7a1e789218ebf2beea1eaff19cec2de7ffe9926",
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


def run(action, command, *, bundle=None):
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).resolve()
    env = {**os.environ, "CODEX_HOME": str(home)}

    def invoke(*args):
        def recheck():
            if bundle is not None and (
                command != [str(CHATGPT_BINARY)] or _identity(CHATGPT_BINARY) != bundle
            ):
                raise ValueError("ChatGPT changed. Check its version and preview again.")

        recheck()
        result = subprocess.run(
            [*command, *args], env=env, cwd=ROOT, timeout=20, check=True, capture_output=True
        )
        recheck()
        return result.stdout

    def host(*args):
        response = json.loads(invoke("plugin", *args, "--json"))
        if not isinstance(response, dict):
            raise ValueError("Unexpected client response.")
        return response

    allowed = (BUNDLED_VERSION,) if bundle is not None else CLIENTS
    if invoke("--version").strip() not in {version.encode() for version in allowed}:
        raise ValueError(
            "Select a trusted client with --codex. Expected " + " or ".join(allowed) + "."
        )
    return configure(action, host, home)


def _identity(path):
    if (
        sys.platform != "darwin"
        or platform.machine() != "arm64"
        or not path.is_file()
        or path.resolve(strict=True) != path
        or not os.access(path, os.X_OK)
    ):
        raise ValueError("The reviewed ChatGPT client is unavailable on this Mac.")
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def chatgpt_binary():
    path = CHATGPT_BINARY
    verified = _identity(path)
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    if sha.hexdigest() != CHATGPT_SHA256:
        raise ValueError("This bundled client has not been verified for plugin setup.")
    subprocess.run(
        ["/usr/bin/codesign", "--verify", "--strict", str(path)],
        check=True,
        timeout=15,
        capture_output=True,
    )
    if _identity(path) != verified:
        raise ValueError("The ChatGPT client changed during verification.")
    return str(path), verified


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--install", action="store_true", help=f"register {ROOT} and add {PLUGIN}")
    actions.add_argument("--remove", action="store_true", help=f"remove only {PLUGIN}")
    clients = parser.add_mutually_exclusive_group()
    clients.add_argument("--codex", default="codex", help="trusted Codex CLI path")
    clients.add_argument(
        "--chatgpt", action="store_true", help="use the verified ChatGPT macOS bundle"
    )
    args = parser.parse_args()
    action = "install" if args.install else "remove" if args.remove else "preview"
    try:
        binary, bundle = chatgpt_binary() if args.chatgpt else (shutil.which(args.codex), None)
        if not binary:
            raise ValueError("Codex CLI unavailable.")
        print(run(action, [str(Path(binary).absolute())], bundle=bundle))
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        reason = str(exc) if type(exc) is ValueError else "Client or catalog check failed."
        sys.exit(f"{reason} Inspect Codex before retrying. Offline fallback: alveo start --guide")


if __name__ == "__main__":
    main()
