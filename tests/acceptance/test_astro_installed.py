"""Opt-in real compiler observation with the approved temporary offline inventory."""

import hashlib
import json
import os
from pathlib import Path

import pytest


def _inputs(tmp_path):
    inputs = Path(os.environ["ALVEO_ASTRO_QUALIFICATION"])
    for name, digest in {
        "package.json": "ae456420e7483622a7fb6276ecc13fc95779950701263090f62df4c7e547f94b",
        "package-lock.json": "39324571342a7a8209a92f47530e155aa0d0f10ea81a14744ad8d9331dc4dd78",
    }.items():
        raw = (inputs / "site" / name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == digest
        (tmp_path / name).write_bytes(raw)
    return inputs


@pytest.mark.skipif(not os.getenv("ALVEO_ASTRO_QUALIFICATION"), reason="requires approved cache")
def test_real_astro_static_export(wheel_cli, installed_command, tmp_path):
    inputs = _inputs(tmp_path)
    page = tmp_path / "src/pages/index.astro"
    page.parent.mkdir(parents=True)
    args = [
        "team",
        "astro",
        "--npm-cache",
        str(inputs / "cache"),
        "--file",
        "src/pages/index.astro",
    ]

    def build(markup):
        page.write_text(markup)
        preview = json.loads(installed_command(wheel_cli, *args))
        assert preview["state"] == "preview" and len(preview["packages"]) == 266
        result = json.loads(
            installed_command(wheel_cli, *args, "--approve-plan", preview["digest"], timeout=170)
        )
        assert result["digest"] == preview["digest"]
        assert page.read_text() == markup
        assert not (tmp_path / "node_modules").exists() and not (tmp_path / "dist").exists()
        return result

    assert build('---\nconst title = "Autumn";\n---\n<h1>{title}</h1>')["pages"] == 1
    assert build('---\nimport Absent from "./absent.astro";\n---\n<Absent />')["state"] == "failed"


@pytest.mark.skipif(
    not os.getenv("ALVEO_ASTRO_QUALIFICATION") or not os.getenv("ALVEO_WEB_STORE"),
    reason="requires approved Astro cache and pinned web parser",
)
def test_real_astro_content_collections(wheel_cli, installed_command, tmp_path):
    inputs = _inputs(tmp_path)
    page = "src/pages/index.astro"
    sources = {
        page: """---
import { getCollection } from 'astro:content';
const posts = (await getCollection('posts')).filter(p => !p.data.draft);
---
<html><head><title>Articles</title></head>
<body>
{posts.length ? posts.map(p => <article>{p.data.title}</article>) : <p>No articles</p>}
</body></html>
""",
        "src/content.config.ts": """import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
const posts = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/posts' }) });
export const collections = { posts };
""",
        "src/content/posts/orbit.md": "---\ntitle: Orbit Diagram\n---\nArticle\n",
        "src/content/posts/early-draft.md": "---\ntitle: Midnight Notebook\ndraft: true\n---\n",
    }
    args = [
        "team",
        "astro",
        "--npm-cache",
        str(inputs / "cache"),
        "--collections",
        "--store",
        os.environ["ALVEO_WEB_STORE"],
    ]
    for name, text in sources.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        args.extend(["--file", name])
    checks = json.dumps(
        {
            "route": "/",
            "published": "Orbit Diagram",
            "draft": "Midnight Notebook",
            "empty": "No articles",
            "absent_routes": ["/posts/early-draft/"],
        }
    )

    def verify(markup):
        (tmp_path / page).write_text(markup)
        preview = json.loads(installed_command(wheel_cli, *args, answers=checks))
        assert preview["builds"] == ["populated", "empty"] and len(preview["packages"]) == 266
        report = json.loads(
            installed_command(
                wheel_cli, *args, "--approve-plan", preview["digest"], answers=checks, timeout=350
            )
        )
        assert report["digest"] == preview["digest"]
        assert not (tmp_path / "node_modules").exists() and not (tmp_path / "dist").exists()
        return report

    valid = sources[page]
    good = verify(valid)
    assert good["state"] == "passed" and good["pages"] == good["empty_pages"] == 1
    leaked = verify(valid.replace(".filter(p => !p.data.draft)", ""))
    assert leaked["state"] == "failed" and leaked["variant"] == "populated"
    broken = verify(valid.replace("No articles", ' <span aria-hidden="true">No articles</span>'))
    assert broken["state"] == "failed" and broken["variant"] == "empty"
    split = verify(
        valid.replace("</body>", "<span>Midnight </span><span hidden>gap</span>Notebook</body>")
    )
    assert split["state"] == "failed" and split["variant"] == "populated"
    invisible = verify(valid.replace("<article>", '<article style="display: none">'))
    assert invisible["state"] == "failed" and invisible["variant"] == "populated"
    draft_page = "src/pages/posts/early-draft.astro"
    (tmp_path / draft_page).parent.mkdir()
    (tmp_path / draft_page).write_text("<p>Unlisted article</p>")
    args.extend(["--file", draft_page])
    route = verify(valid)
    assert route["state"] == "failed" and route["variant"] == "populated"
    for name, text in sources.items():
        if name != page:
            assert (tmp_path / name).read_text() == text
