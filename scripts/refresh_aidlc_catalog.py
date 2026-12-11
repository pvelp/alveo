"""Extract stage metadata from the audited AI-DLC release checkout.

Usage: uv run python scripts/refresh_aidlc_catalog.py /path/to/aidlc-workflows
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

RELEASE = "2.12.0"
COMMIT = "a278ff752ef08068e491adaebd191767e4e203d9"
STAGE_DIRECTORY = "core/aidlc-common/stages"
DESTINATION = Path(__file__).resolve().parents[1] / "src" / "alveo" / "catalog" / "aidlc.json"


def read_git(repo: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(repo), *args], timeout=20)


def extract(repo: Path) -> dict[str, object]:
    commit = read_git(repo, "rev-parse", f"v{RELEASE}^{{commit}}").decode().strip()
    if commit != COMMIT:
        raise ValueError(f"AI-DLC release must resolve to {COMMIT}.")
    paths = read_git(repo, "ls-tree", "-r", "--name-only", COMMIT, STAGE_DIRECTORY)
    stages = []
    for path in paths.decode().splitlines():
        stage_path = PurePosixPath(path)
        if stage_path.suffix != ".md":
            continue
        raw = read_git(repo, "show", f"{COMMIT}:{path}")
        marker, frontmatter, _ = raw.split(b"---\n", 2)
        if marker:
            raise ValueError(f"Invalid stage frontmatter in {path}.")
        # AI-DLC reads its stage header field by field. Some unrelated prose fields
        # are not valid generic YAML, so extract only the single-token identity fields.
        header = frontmatter.decode()
        fields = re.findall(r"(?m)^(slug|phase|mode):[ \t]*([a-z0-9-]+)[ \t]*$", header)
        stage = dict(fields)
        if len(fields) != 3 or len(stage) != 3:
            raise ValueError(f"Missing or duplicate stage identity fields in {path}.")
        if stage["slug"] != stage_path.stem or stage["phase"] != stage_path.parent.name:
            raise ValueError(f"Stage identity mismatch in {path}.")
        execution = re.findall(r"(?m)^execution: (ALWAYS|CONDITIONAL)$", header)
        requires = re.findall(r"(?m)^requires_stage:(?: \[\]|((?:\n +\- [a-z0-9-]+)+))$", header)
        if len(execution) != 1 or len(requires) != 1:
            raise ValueError(f"Invalid stage routing fields in {path}.")
        stages.append(
            {
                "id": stage["slug"],
                "phase": stage["phase"],
                "mode": stage["mode"],
                "conditional": execution[0] == "CONDITIONAL",
                "requires_stages": re.findall(r"\n +\- ([a-z0-9-]+)", requires[0]),
                "source_path": path,
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
        )
    if len(stages) != 33 or len({stage["id"] for stage in stages}) != 33:
        raise ValueError("The pinned release must contain 33 distinct stages.")
    return {
        "release": RELEASE,
        "commit": COMMIT,
        "repository": "https://github.com/awslabs/aidlc-workflows",
        "license": "MIT-0",
        "stages": stages,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    catalog = extract(Path(sys.argv[1]))
    DESTINATION.write_text(
        json.dumps(catalog, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
