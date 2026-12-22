"""Fixed GitHub.com GraphQL requests. The installed gh owns native authentication."""

import hashlib
import json
import os
import pwd
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.providers.backlog.github import _TARGET
from alveo.providers.backlog.github_ci import _advice, _Observation, _outcomes

_FIELDS = """
    fragment DraftFields on PullRequest {
    id url state isDraft title body author { login } headRepository { id }
    headRefName headRefOid baseRefName baseRefOid
}
"""
_QUERY = (
    """
query Draft($owner:String!, $name:String!, $head:String!, $base:String!,
            $headRef:String!, $baseRef:String!, $ci:Boolean!) {
  viewer { login }
  repository(owner:$owner, name:$name, followRenames:false) {
    id nameWithOwner visibility
    base:ref(qualifiedName:$baseRef) { target { oid } }
    head:ref(qualifiedName:$headRef) { target {
      oid
      ... on Commit {
        statusCheckRollup @include(if:$ci) {
          contexts(first:100) {
            totalCount
            nodes {
              __typename
              ... on CheckRun {
                name status conclusion checkSuite { app { databaseId } commit { oid } }
              }
            }
          }
        }
      }
    } }
    pullRequests(first:2, headRefName:$head, baseRefName:$base, states:[OPEN]) {
      totalCount nodes { ...DraftFields }
    }
  }
}
"""
    + _FIELDS
)
_CREATE = (
    """
mutation Draft($input:CreatePullRequestInput!) {
  createPullRequest(input:$input) { pullRequest { ...DraftFields } }
}
"""
    + _FIELDS
)

_ERROR = "GitHub could not verify the operation. Check the original reservation before continuing."


def tool(root: Path) -> tuple[str, str]:
    installed = shutil.which("gh", path="/opt/homebrew/bin:/usr/local/bin:/usr/bin")
    if installed is None:
        raise ValueError("Install GitHub CLI in a trusted system location.")
    path = Path(installed).resolve(strict=True)
    if path.is_relative_to(root) or not path.is_file() or path.stat().st_mode & 0o002:
        raise ValueError("Select a trusted system GitHub CLI outside the project.")
    with path.open("rb") as stream:
        return str(path), hashlib.file_digest(stream, "sha256").hexdigest()


def _request(binary: str, query: str, variables: dict[str, Any]) -> dict[str, Any]:
    # No inherited client flags, auth overrides, proxies, git settings or project cwd.
    result = subprocess.run(
        [binary, "api", "graphql", "--hostname", "github.com", "--input", "-"],
        input=json.dumps({"query": query, "variables": variables}).encode(),
        cwd="/",
        env={
            "HOME": pwd.getpwuid(os.geteuid()).pw_dir,
            "PATH": "/usr/bin:/bin",
            "GH_NO_UPDATE_NOTIFIER": "1",
            "GH_NO_EXTENSION_UPDATE_NOTIFIER": "1",
            "GH_PROMPT_DISABLED": "1",
            "GH_TELEMETRY": "0",
        },
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=20,
        check=True,
    )
    if result.returncode or len(result.stdout) > 1024 * 1024:
        raise ValueError
    response = json.loads(
        result.stdout, object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
    )
    if (
        not isinstance(response, dict)
        or "errors" in response
        or not isinstance(response["data"], dict)
    ):
        raise ValueError
    return response["data"]


def _nodes(connection: dict[str, Any]) -> list[dict[str, Any]]:
    nodes = connection["nodes"]
    count = connection["totalCount"]
    if not isinstance(nodes, list) or type(count) is not int or len(nodes) != count:
        raise ValueError
    return nodes


@dataclass(frozen=True)
class GitHub:
    binary: str
    plan: dict[str, Any]

    def _receipt(self, pr: dict[str, Any]) -> dict[str, str]:
        target = _TARGET.fullmatch(pr["url"])
        if (
            not target
            or target["kind"] != "pull"
            or target["repo"] != self.plan["repository"]
            or not re.fullmatch(r"[a-zA-Z0-9_=-]{1,128}", pr["id"])
            or pr["state"] != "OPEN"
            or pr["isDraft"] is not True
            or pr["title"] != self.plan["title"]
            or pr["body"] != self.plan["body"]
            or pr["author"]["login"] != self.plan["account"]
            or pr["headRepository"]["id"] != self.plan["repository_id"]
            or pr["headRefName"] != self.plan["branch"]
            or pr["headRefOid"] != self.plan["head"]
            or pr["baseRefName"] != self.plan["base"]
            or pr["baseRefOid"] != self.plan["base_head"]
        ):
            raise ValueError
        return {"id": pr["id"], "url": pr["url"]}

    def _ci(self, target: dict[str, Any], url: str) -> dict[str, object]:
        required = self.plan["required"]
        checks = []
        for node in _nodes(target["statusCheckRollup"]["contexts"]):
            if node["__typename"] != "CheckRun":
                continue
            suite = node["checkSuite"]
            app = suite["app"]["databaseId"]
            if f"{app}:{node['name']}" not in required:
                continue
            conclusion = node["conclusion"]
            checks.append(
                {
                    "repository": self.plan["repository"],
                    "head": suite["commit"]["oid"],
                    "app_id": app,
                    "name": node["name"],
                    "status": node["status"].lower(),
                    "conclusion": conclusion.lower() if conclusion is not None else None,
                }
            )
        snapshot = _Observation.model_validate(
            {
                "version": 1,
                "url": url,
                "repository": self.plan["repository"],
                "head": self.plan["head"],
                "branch": self.plan["branch"],
                "state": "open",
                "observed_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "checks": checks,
            }
        )
        return _advice(_outcomes(snapshot, required))

    def observe(self, *, empty: bool = False, ci: bool = False) -> dict[str, Any]:
        """Accept only a complete response for the exact account, repository and both refs."""
        try:
            owner, name = self.plan["repository"].split("/")
            head, base = self.plan["branch"], self.plan["base"]
            data = _request(
                self.binary,
                _QUERY,
                {
                    "owner": owner,
                    "name": name,
                    "head": head,
                    "base": base,
                    "headRef": "refs/heads/" + head,
                    "baseRef": "refs/heads/" + base,
                    "ci": ci,
                },
            )
            repo = data["repository"]
            target = repo["head"]["target"]
            prs = _nodes(repo["pullRequests"])
            if (
                data["viewer"]["login"] != self.plan["account"]
                or repo["id"] != self.plan["repository_id"]
                or repo["nameWithOwner"] != self.plan["repository"]
                or repo["visibility"] != self.plan["visibility"]
                or repo["base"]["target"]["oid"] != self.plan["base_head"]
                or target["oid"] != self.plan["head"]
                or len(prs) != (0 if empty else 1)
            ):
                raise ValueError
            if empty:
                return {}
            receipt = self._receipt(prs[0])
            return {**receipt, **(self._ci(target, receipt["url"]) if ci else {})}
        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            RecursionError,
        ):
            raise ValueError(_ERROR) from None

    def create(self) -> dict[str, str]:
        fields = {
            "repositoryId": self.plan["repository_id"],
            "baseRefName": self.plan["base"],
            "headRefName": self.plan["branch"],
            "title": self.plan["title"],
            "body": self.plan["body"],
            "draft": True,
        }
        try:
            data = _request(self.binary, _CREATE, {"input": fields})
            return self._receipt(data["createPullRequest"]["pullRequest"])
        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            RecursionError,
        ):
            raise ValueError(
                "Uncertain draft outcome. Use --follow to reconcile. Never resend."
            ) from None
