"""Measure warm, scripted local decisions. No people or model inference."""

import runpy
import tempfile
from pathlib import Path
from time import perf_counter

from pytest import MonkeyPatch

from alveo.bootstrap import universal


def sample(domain: str, author: str, reviewer: str, target: str) -> None:
    checks = runpy.run_path("tests/test_universal_deliverables.py")
    work = universal.workspace
    elapsed = []
    approvals = []

    def observe(root, request, approval=None):
        value = work(root, request, approval)
        elapsed.append(round(1000 * (perf_counter() - start), 1))
        if approval and value["changed"]:
            approvals.append(request.get("action", "create"))
        return value

    with tempfile.TemporaryDirectory() as home, MonkeyPatch.context() as patch:
        patch.setattr(universal, "workspace", observe)
        start = perf_counter()
        checks["test_workspace_approval"](
            Path(home).resolve(), patch, domain, author, reviewer, target
        )
        print(domain, elapsed[0], elapsed[-2], len(approvals))


if __name__ == "__main__":
    sample("marketplace", "copywriter", "editor", "cover")
    sample("video", "video-editor", "reviewer", "title")
    sample("travel", "travel-agent", "editor", "post")
