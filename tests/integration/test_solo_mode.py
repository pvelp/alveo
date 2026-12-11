import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="SQLite runtime needs WAL fix")


def register(root: Path, kind: str = "standalone") -> None:
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "household", "kind": kind, "roots": ["."]}}
    )
    plan = compile_plan(manifest, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))


def test_solo_records_once_and_reports_without_a_repository_or_second_worker(
    tmp_path: Path,
) -> None:
    register(tmp_path)
    directory = tmp_path / "ledger"
    directory.mkdir(mode=0o700)
    source = tmp_path / "expense.json"
    source.write_text(
        json.dumps(
            {
                "source_ref": "invoice-1",
                "date": "2026-12-10",
                "account": "cash",
                "currency": "USD",
                "amount_minor": 425,
                "direction": "expense",
                "description": "Synthetic record",
            }
        )
    )
    common = ["--root", str(tmp_path), "--store", str(directory), "--json"]
    runner = CliRunner()
    before = (tmp_path / ".alveo/project.json").read_bytes()
    args = [
        "solo",
        "record",
        str(source),
        *common,
        "--idempotency-key",
        "synthetic-expense",
    ]
    first = runner.invoke(app, args)
    duplicate = runner.invoke(app, args)
    assert first.exit_code == duplicate.exit_code == 0, (first.output, duplicate.output)
    recorded = json.loads(first.output)
    assert recorded == json.loads(duplicate.output)
    assert recorded["mode"] == "solo"
    assert len(recorded["agents"]) == 1
    assert recorded["agents"][0]["role"]["id"] == "finance-steward"
    assert recorded["agents"][0]["runtime"] is None
    assert recorded["workflow"] == "direct"
    assert "Synthetic record" not in first.output

    report = runner.invoke(app, ["solo", "monthly", "2026-12", "USD", *common])
    assert report.exit_code == 0, report.output
    assert json.loads(report.output)["actual"] == {
        "income_minor": 0,
        "expense_minor": 425,
        "net_minor": -425,
        "count": 1,
    }
    assert not (tmp_path / ".git").exists()
    assert not (tmp_path / ".specify").exists()
    assert not (tmp_path / "specs").exists()
    assert (tmp_path / ".alveo/project.json").read_bytes() == before


def test_solo_refuses_software_projects_without_creating_a_ledger(tmp_path: Path) -> None:
    register(tmp_path, "software")
    directory = tmp_path / "ledger"
    directory.mkdir(mode=0o700)
    result = CliRunner().invoke(
        app,
        ["solo", "monthly", "2026-12", "USD", "--root", str(tmp_path), "--store", str(directory)],
    )
    assert result.exit_code == 2, result.output
    assert "standalone" in result.output.lower()
    assert not list(directory.iterdir())


def test_transfer_preview_cannot_be_applied_to_another_scope(tmp_path: Path) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    register(first)
    register(second)
    directory = tmp_path / "ledger"
    directory.mkdir(mode=0o700)
    request = tmp_path / "transfer.json"
    request.write_text(
        json.dumps(
            {
                "source_ref": "xfer-1",
                "date": "2026-12-10",
                "from_account": "checking",
                "to_account": "savings",
                "currency": "USD",
                "amount_minor": 425,
            }
        )
    )
    runner = CliRunner()
    args = [
        "solo",
        "transfer",
        str(request),
        "--store",
        str(directory),
        "--idempotency-key",
        "move",
    ]
    preview = runner.invoke(app, [*args, "--root", str(first)])
    assert preview.exit_code == 0, preview.output
    digest = json.loads(preview.output)["digest"]
    rejected = runner.invoke(app, [*args, "--root", str(second), "--approve", digest])
    assert rejected.exit_code == 2, rejected.output
    assert not list(directory.iterdir())

    written = runner.invoke(app, [*args, "--root", str(first), "--approve", digest, "--json"])
    assert written.exit_code == 0, written.output


def test_solo_cli_import_approval_round_trips_csv_and_keeps_forecasts_separate(
    tmp_path: Path,
) -> None:
    register(tmp_path)
    directory = tmp_path / "ledger"
    directory.mkdir(mode=0o700)
    csv = tmp_path / "ledger.csv"
    csv.write_bytes(
        b"alveo-finance-v1\r\n"
        b"kind,source_ref,date,currency,amount_minor,account,direction,from_account,to_account,description\r\n"
        b"transaction,'=ref,2026-12-10,USD,400,cash,expense,,,'=1+1\r\n"
    )
    runner = CliRunner()
    options = ["--root", str(tmp_path), "--store", str(directory)]
    args = ["solo", "import-csv", str(csv), *options, "--json"]
    preview = runner.invoke(app, args)
    assert preview.exit_code == 0, preview.output
    assert not list(directory.iterdir())
    digest = json.loads(preview.output)["digest"]
    created = runner.invoke(app, [*args, "--approve", digest])
    repeated = runner.invoke(app, [*args, "--approve", digest])
    assert created.exit_code == repeated.exit_code == 0, (created.output, repeated.output)
    assert json.loads(created.output) == json.loads(repeated.output)

    snapshot = runner.invoke(app, ["solo", "export-csv", *options])
    assert snapshot.exit_code == 0, snapshot.output
    assert snapshot.stdout_bytes == csv.read_bytes()

    forecasts = tmp_path / "estimate.json"
    forecasts.write_text(
        json.dumps(
            {
                "forecasts": [
                    {
                        "source_ref": "estimate",
                        "date": "2026-12-15",
                        "account": "cash",
                        "currency": "USD",
                        "amount_minor": 500,
                        "direction": "income",
                    }
                ]
            }
        )
    )
    result = runner.invoke(
        app, ["solo", "monthly", "2026-12", "USD", *options, "--forecast", str(forecasts), "--json"]
    )
    assert result.exit_code == 0, result.output
    report = json.loads(result.output)
    assert report["actual"]["net_minor"] == -400
    assert report["forecast"]["net_minor"] == 500
    assert (
        runner.invoke(app, ["solo", "export-csv", *options]).stdout_bytes == snapshot.stdout_bytes
    )


def test_solo_schedule_is_editable_and_manual_ticks_disclose_inactive_service(
    tmp_path: Path,
) -> None:
    register(tmp_path)
    directory = tmp_path / "ledger"
    directory.mkdir(mode=0o700)
    request = tmp_path / "schedule.json"
    request.write_text(
        json.dumps(
            {
                "currency": "USD",
                "schedule": {
                    "id": "monthly",
                    "start_date": "2026-01-01",
                    "time_zone": "UTC",
                    "local_time": "00:00",
                },
            }
        )
    )
    runner = CliRunner()
    command = ["solo", "schedule"]
    options = ["--root", str(tmp_path), "--store", str(directory)]
    setting = runner.invoke(
        app,
        [*command, "set", str(request), *options, "--revision", "0", "--idempotency-key", "set"],
    )
    assert setting.exit_code == 0, setting.output
    result = runner.invoke(
        app,
        [*command, "pause", "monthly", *options, "--revision", "1", "--idempotency-key", "pause"],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["schedule"]["schedule"]["paused"] is True
    result = runner.invoke(
        app,
        [*command, "resume", "monthly", *options, "--revision", "2", "--idempotency-key", "resume"],
    )
    assert result.exit_code == 0, result.output
    state = runner.invoke(app, [*command, "show", "monthly", *options])
    assert state.exit_code == 0, state.output
    assert json.loads(state.output)["schedule"]["schedule"]["paused"] is False
    args = [*command, "tick", "monthly", *options, "--idempotency-key", "tick"]
    tick = runner.invoke(app, args)
    assert tick.exit_code == 0, tick.output
    assert json.loads(tick.output)["scheduler_service"] == "inactive"
    assert runner.invoke(app, args).output == tick.output


def test_solo_plan_execute_requires_exact_approval_and_budget(tmp_path: Path) -> None:
    register(tmp_path)
    directory = tmp_path / "ledger"
    directory.mkdir(mode=0o700)
    runner = CliRunner()
    common = ["--root", str(tmp_path), "--store", str(directory), "--json"]
    expense = tmp_path / "expense.json"
    expense.write_text(
        json.dumps(
            {
                "source_ref": "invoice",
                "date": "2026-12-10",
                "account": "cash",
                "currency": "USD",
                "amount_minor": 425,
                "direction": "expense",
            }
        )
    )
    result = runner.invoke(
        app, ["solo", "record", str(expense), *common, "--idempotency-key", "one"]
    )
    assert result.exit_code == 0, result.output
    request = tmp_path / "report-plan.json"
    document = {
        "reports": [
            {"period": "2026-12", "currency": "USD"},
            {"period": "2026-12", "currency": "JPY"},
        ],
        "reconcile": True,
        "max_steps": 2,
        "max_ledger_events": 10,
    }
    request.write_text(json.dumps(document))
    args = ["solo", "plan-execute", str(request), *common]
    over_budget = runner.invoke(app, args)
    assert over_budget.exit_code == 2, over_budget.output
    assert "step budget" in over_budget.output.lower()

    document["max_steps"] = 3
    request.write_text(json.dumps(document))
    preview = runner.invoke(app, args)
    assert preview.exit_code == 0, preview.output
    plan = json.loads(preview.output)
    assert plan["status"] == "preview"
    assert plan["budget"]["steps"] == 3
    assert "reports" not in plan
    rejected = runner.invoke(app, [*args, "--approve", "wrong"])
    assert rejected.exit_code == 2, rejected.output

    executed = runner.invoke(app, [*args, "--approve", plan["digest"]])
    assert executed.exit_code == 0, executed.output
    result = json.loads(executed.output)
    assert result["workflow"] == "plan-execute"
    assert len(result["agents"]) == 1
    assert [row["actual"]["net_minor"] for row in result["reports"]] == [-425, 0]
    assert result["balances"] == [{"account": "cash", "currency": "USD", "amount_minor": -425}]

    other = tmp_path / "other-project"
    other.mkdir()
    register(other)
    redirected = runner.invoke(
        app,
        [
            "solo",
            "plan-execute",
            str(request),
            "--root",
            str(other),
            "--store",
            str(directory),
            "--approve",
            plan["digest"],
            "--json",
        ],
    )
    assert redirected.exit_code == 2, redirected.output

    expense.write_text(expense.read_text().replace("invoice", "second-invoice"))
    fixed = runner.invoke(
        app, ["solo", "record", str(expense), *common, "--idempotency-key", "two"]
    )
    assert fixed.exit_code == 0, fixed.output
    stale = runner.invoke(app, [*args, "--approve", plan["digest"]])
    assert stale.exit_code == 2, stale.output

    document["max_ledger_events"] = 1
    request.write_text(json.dumps(document))
    limited = runner.invoke(app, args)
    assert limited.exit_code == 0, limited.output
    limited_digest = json.loads(limited.output)["digest"]
    exhausted = runner.invoke(app, [*args, "--approve", limited_digest])
    assert exhausted.exit_code == 2, exhausted.output
    assert "ledger event budget is exhausted" in exhausted.output.lower()
