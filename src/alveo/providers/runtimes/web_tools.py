"""Owner-approved provisioning of immutable, offline Node tools."""

import base64
import hashlib
import http.client
import json
import os
import platform
import re
import stat
import subprocess
import time
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files as resources
from pathlib import Path
from tempfile import TemporaryDirectory

from alveo.bootstrap._workspace_store import _store_dir
from alveo.bootstrap.project import _publish_registration
from alveo.bootstrap.workspace import _ancestor_ids
from alveo.storage import StorageLocation, owner_storage_location

from .codex_client import _run

IMAGE = (
    "docker.io/library/node:24-bookworm-slim@sha256:"
    "115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8"
)
BROWSER = (
    "mcr.microsoft.com/playwright:v1.64.0-noble@sha256:"
    "06a9939e57531807f8d5fd76ce44b53165ffb7d7501d87ab10e285c20b1e971f"
)
FRONTENDS = ("react", "next")
_MAX = 6 * 1024 * 1024


@dataclass(frozen=True)
class Package:
    name: str
    version: str
    sha512: str

    @property
    def url(self) -> str:
        base = self.name.split("/")[-1]
        return f"https://registry.npmjs.org/{self.name}/-/{base}-{self.version}.tgz"

    @property
    def file(self) -> str:
        return ".web-" + base64.b64decode(self.sha512).hex() + ".tgz"

    @property
    def limit(self) -> int:
        if self.name == "next" or self.name.startswith("@next/swc-"):
            return 60 * 1024 * 1024
        return _MAX

    def check(self, data: bytes) -> None:
        if len(data) > self.limit or hashlib.sha512(data).digest() != base64.b64decode(self.sha512):
            raise ValueError(f"Check the pinned {self.name} archive. No replacement allowed.")


PACKAGES = (
    Package(
        "typescript",
        "5.9.3",
        "jl1vZzPDinLr9eUt3J/t7V6FgNEw9QjvBPdysz9KfQDD41fQrC2Y4vKQdiaUpFT4bXlb1RHhLpp8wtm6M5TgSw==",
    ),
    Package(
        "@types/node",
        "24.10.9",
        "ne4A0IpG3+2ETuREInjPNhUGis1SFjv1d5asp8MzEAGtOZeTeHVDOYqOgqfhvseqg/iXty2hjBf1zAOb7RNiNw==",
    ),
    Package(
        "undici-types",
        "7.16.0",
        "Zz+aZWSj8LE6zoxD+xrjh4VfkIG8Ya6LvYkZqtUQGJPZjYl53ypCaUwWqo7eI0x66KBGeRo+mlBEkMSeSZ38Nw==",
    ),
    Package(
        "esbuild-wasm",
        "0.28.2",
        "GccVwhv3mmOUVQHCQm2Ox/rby8n/EqUwvZxE6Pjfikrq/lWw9g9WX/u9EykWnpot3Ko6j426DgQdea2xWKIAQA==",
    ),
    Package(
        "parse5",
        "7.3.0",
        "IInvU7fabl34qmi9gY8XOVxhYyMyuH2xUNpb2q8/Y+7552KlejkRvqvD19nMoUW/uQGGbqNpA6Tufu5FL5BZgw==",
    ),
    Package(
        "entities",
        "6.0.1",
        "aN97NXWF6AWBTahfVOIrB/NShkzi5H7F9r1s9mD3cDj4Ko5f2qhhVoYMibXF7GlLveb/D2ioWay8lxI97Ven3g==",
    ),
)


@lru_cache(maxsize=1)
def _lock(text: str) -> tuple[Package, ...]:
    """Share only immutable definitions from the exact packaged lock contents."""
    return tuple(Package(row["name"], row["version"], row["sha512"]) for row in json.loads(text))


def packages(profile: str) -> tuple[Package, ...]:
    if profile == "web":
        return PACKAGES
    if profile not in (*FRONTENDS, "browser"):
        raise ValueError("Select web, react or next.")
    path = resources(__package__).joinpath("frontend.lock.json")
    pins = {p.name: p for p in _lock(path.read_text(encoding="utf-8"))}
    browser = pins.pop("playwright-core")
    if profile == "browser":
        return (browser,)
    shared: tuple[str, ...] = ("typescript", "@types/node", "undici-types")
    if profile == "react":
        shared += ("esbuild-wasm",)
        names = ("react", "react-dom", "scheduler", "@types/react", "@types/react-dom", "csstype")
        pins = {name: pins[name] for name in names}
    else:
        cpu = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "x64", "amd64": "x64"}.get(
            platform.machine().lower()
        )
        if not cpu:
            raise ValueError("Use a supported Linux Docker architecture.")
        pins.pop("@next/swc-linux-" + ("arm64" if cpu == "x64" else "x64") + "-gnu")
    return (*[p for p in PACKAGES if p.name in shared], *pins.values())


def manifest(profile: str = "web") -> list[dict[str, str]]:
    return [
        {"name": p.name, "version": p.version, "url": p.url, "sha512": p.sha512}
        for p in packages(profile)
    ]


def _download(p: Package) -> bytes:
    # No redirect, npm configuration, ambient authorization or project data.
    conn = http.client.HTTPSConnection("registry.npmjs.org", timeout=30)
    try:
        conn.request("GET", p.url.removeprefix("https://registry.npmjs.org"))
        with conn.getresponse() as r:
            if r.status != 200:
                raise ValueError("The pinned npm archive is unavailable.")
            return r.read(p.limit + 1)
    except (OSError, http.client.HTTPException):
        raise ValueError("Cannot fetch a pinned web tool from npm.") from None
    finally:
        conn.close()


def _docker(*args: str, timeout: int, image: str = IMAGE) -> tuple[int, bytes, bytes]:
    from .testbox import _command

    try:
        with TemporaryDirectory(dir="/tmp") as directory:
            root = Path(directory)
            return _run(
                (*_command(root), *args, image),
                root,
                {"HOME": directory},
                b"",
                time.monotonic() + timeout,
            )
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        raise ValueError("Check local Docker and its Unix socket.") from None


def _present(image: str = IMAGE) -> bool:
    code, out, err = _docker("image", "inspect", "--format", "{{.Id}}", timeout=10, image=image)
    if code == 0 and not err and re.fullmatch(rb"sha256:[a-f0-9]{64}\n", out):
        return True
    if code and b"no such image" in err.lower():
        return False
    raise ValueError("Cannot inspect the pinned local image.")


def check_native() -> None:
    """The local Linux Node engine must load the selected native SWC binary."""
    arm = any(p.name == "@next/swc-linux-arm64-gnu" for p in packages("next"))
    code, out, err = _docker(
        "image", "inspect", "--format", "{{.Os}}/{{.Architecture}}", timeout=10
    )
    if code or err or out != (b"linux/arm64\n" if arm else b"linux/amd64\n"):
        raise ValueError("Check the Node image architecture against the approved Next compiler.")


def _pull(image: str = IMAGE) -> None:
    code, _, _ = _docker("pull", timeout=480, image=image)
    if code:
        raise ValueError("Check the image download and preview again.")


def _cached(location: StorageLocation, selected: tuple[Package, ...]) -> dict[str, bytes]:
    store = location[0]
    verified = {}
    with _store_dir(store, location) as fd:
        for p in selected:
            try:
                child = os.open(p.file, os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDONLY, dir_fd=fd)
            except FileNotFoundError:
                continue
            with os.fdopen(child, "rb") as stream:
                info = os.fstat(child)
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_nlink != 1
                    or info.st_size > p.limit
                    or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077
                ):
                    raise ValueError("Use only private, regular web tool archives.")
                raw = stream.read(p.limit + 1)
                p.check(raw)
                after = os.stat(p.file, dir_fd=fd, follow_symlinks=False)
                if not os.path.samestat(info, after) or info.st_ctime_ns != after.st_ctime_ns:
                    raise ValueError("A web tool changed while reading.")
                verified[p.name] = raw
    if owner_storage_location(store) != location:
        raise ValueError("The reviewed web store changed.")
    return verified


def archives(
    store: Path, expected: StorageLocation | None = None, *, profile: str = "web"
) -> dict[str, bytes]:
    location = owner_storage_location(store)
    if expected and location != expected:
        raise ValueError("Check the web tool directory.")
    selected = packages(profile)
    data = _cached(location, selected)
    if len(data) != len(selected):
        raise ValueError("Prepare the approved web tools first with alveo team web.")
    return data


def provision(
    root: Path, store: Path, approval: str | None, profile: str = "web"
) -> dict[str, object]:
    if profile not in ("web", *FRONTENDS):
        raise ValueError("Choose web, react or next.")
    location = owner_storage_location(store)
    info = root.stat()
    if (info.st_dev, info.st_ino) in _ancestor_ids(location[0]) | {location[1]}:
        raise ValueError("Keep the tool directory outside the project.")
    plan, missing = inventory(profile, location)
    plan.update(store=str(location[0]), identity=location[1])
    browser = profile in FRONTENDS
    pull = plan["pull"]
    browser_pull = plan.get("browser_pull")
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    if not pull and not browser_pull and not missing:
        if approval is not None:
            raise ValueError("Web tools are already prepared.")
        return {**plan, "state": "ready"}
    if approval is None:
        return {**plan, "digest": digest, "state": "preview"}
    if digest != approval:
        raise ValueError("The web tool plan changed. Preview again.")
    for p in missing:
        data = _download(p)
        p.check(data)
        with _store_dir(store, location) as fd:
            _publish_registration(fd, data, name=p.file)
    if pull:
        _pull()
    if browser_pull:
        _pull(BROWSER)
    if profile == "next":
        check_native()
    archives(store, location, profile=profile)
    if browser:
        archives(store, location, profile="browser")
    if not _present() or (browser and not _present(BROWSER)):
        raise ValueError("Confirm the local image before running web checks.")
    return {"state": "ready", "image": IMAGE, "store": str(location[0]), "digest": digest}


def inventory(
    profile: str, location: StorageLocation | None
) -> tuple[dict[str, object], list[Package]]:
    """Preview even when startup has not yet created the private store."""
    if profile not in ("web", *FRONTENDS):
        raise ValueError("Choose web, react or next.")
    browser = profile in FRONTENDS
    selected = packages(profile) + (packages("browser") if browser else ())
    ready = _cached(location, selected) if location else {}
    missing = [p for p in selected if p.name not in ready]
    pull = not _present()
    browser_pull = browser and not _present(BROWSER)
    if not pull and profile == "next":
        check_native()
    plan: dict[str, object] = {
        "image": IMAGE,
        "pull": pull,
        "packages": manifest(profile) + (manifest("browser") if browser else []),
        "download": [p.url for p in missing],
    }
    if browser:
        plan.update(profile=profile, browser=BROWSER, browser_pull=browser_pull)
    return plan, missing
