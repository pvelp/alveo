"""Local Office projections and optional offline browser journeys."""

import os
import subprocess

import pytest

from alveo.ui.universal_office import render

PNG = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUB"
    "AScY42YAAAAASUVORK5CYII="
)
CASES = [
    ("marketplace", "Catalogue", "Designer", "Analyst", "Cover", "25 L", "active"),
    ("video", "Studio", "Editor", "Sound designer", "Episode", "00:12", "delayed"),
    ("travel", "Sales", "Tour specialist", "Travel agent", "Campaign", "Q-25", "waiting"),
]


def office(domain, desk, role, other, title, comment, status):
    return {
        "id": domain,
        "domain": domain,
        "name": domain.title(),
        "departments": [desk, "Promotion"],
        "employees": [
            {"id": str(i), "name": "Alex", "role": r, "department": desk}
            for i, r in enumerate([role, other])
        ],
        "projects": [
            {"id": "a", "name": "First", "department": desk},
            {"id": "b", "name": title, "department": desk},
            {"id": "p", "name": "Social", "department": "Promotion"},
        ],
        "tasks": [{"id": "edit", "project": "b", "role": role, "status": status, "title": title}],
        "deliverables": {
            title: [
                {
                    "version": i,
                    "revision": f"offer-{i}",
                    "source": "sheet",
                    "status": "returned" if i == 1 else "pending",
                    "components": {
                        "image": {"path": "PRIVATE", "preview": PNG, "sha256": str(i) * 64}
                    },
                    "comment": comment,
                }
                for i in [1, 2]
            ],
            **({"offer": [{"status": "stale", "version": 1}]} if domain == "travel" else {}),
        },
        "decisions": [{"id": "approve", "recipient": "PRIVATE"}] * 2,
        "customers": ["PRIVATE"],
    }


@pytest.mark.parametrize("case", CASES)
def test_projection(case):
    state = office(*case)
    state["name"] = "</script><script>alert(1)</script>"
    html = render([state])
    assert "PRIVATE" not in html and state["name"] not in html
    assert "default-src 'none'" in html
    assert case[5] in html and PNG in html


@pytest.mark.parametrize(
    "bad",
    [
        "https://example.test/PRIVATE",
        "data:image/svg+xml;base64,PRIVATE",
        "data:image/png;base64,PRIVATE",
        PNG.replace("png", "jpeg"),
    ],
)
def test_invalid_previews_excluded(bad):
    state = office(*CASES[0])
    for version in state["deliverables"]["Cover"]:
        version["components"]["image"]["preview"] = bad
    assert bad not in render([state])


@pytest.mark.skipif(
    os.getenv("ALVEO_TEST_OFFICE_BROWSER") != "1",
    reason="Optional installed Playwright required for offline browser journey",
)
@pytest.mark.parametrize("case", CASES)
def test_office_browser(case):
    html = render([office(*c) for c in CASES])
    subprocess.run(["node", "-e", JOURNEY, *case], check=True, text=True, input=html, timeout=30)


JOURNEY = r"""
const assert = require("node:assert/strict");
const [id, department, role, other, title, comment, status] = process.argv.slice(1);
(async () => {
  const browser = await require("playwright").chromium.launch();
  try {
    const page = await browser.newPage({offline:true, reducedMotion:"reduce",
                                         viewport:{width:360,height:800}});
    page.setDefaultTimeout(3000);
    const errors = [];
    page.on("pageerror", e => errors.push(String(e)));
    await page.setContent(require("node:fs").readFileSync(0,"utf8"));
    await page.selectOption("#office",id);
    assert.equal(await page.inputValue("#department"), department);
    await page.focus("#department");
    await page.keyboard.press("Tab");
    assert.ok(await page.locator("#project:focus").count());
    await page.selectOption("#project","b");
    await page.selectOption("#department","Promotion");
    assert.ok(!(await page.innerText("#team")).includes(role));
    await page.selectOption("#department",department);
    await page.selectOption("#office",id==="video"?"travel":"video");
    await page.selectOption("#office",id);
    assert.equal(await page.inputValue("#project"),"b");
    const team = await page.innerText("#team");
    for (const label of [role,other,status]) assert.ok(team.includes(label),team);
    const history = await page.innerText("#history");
    for (const label of [comment,"offer-2","11111111","22222222"]) {
      assert.ok(history.includes(label),history);
    }
    await page.waitForFunction(()=>document.querySelectorAll("#history img").length===2 &&
      Array.from(document.images).every(i=>i.naturalWidth===1));
    const summary = await page.innerText("#summary");
    assert.ok(summary.includes("1 decision") && summary.includes("No data"),summary);
    if(id==="travel") assert.ok(summary.includes("stale"));
    if(id==="video") assert.ok(summary.includes("delayed") && summary.includes(role));
    for (const command of ["correct","pause","chat"]) {
      const [download] = await Promise.all([page.waitForEvent("download"),
        page.click('[data-command="'+command+'"]')]);
      const payload = JSON.parse(require("node:fs").readFileSync(await download.path()));
      assert.deepEqual(payload,{action:"office",workspace:id,task:"edit",role,command,revision:1,employee:"0"});
    }
    assert.ok(await page.evaluate(()=>document.body.scrollWidth <= innerWidth));
    assert.deepEqual(errors,[]);
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
"""
