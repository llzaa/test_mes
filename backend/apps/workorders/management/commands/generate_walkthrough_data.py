"""Generate data.json for the MES Flow Visualizer skill.

Loads scenarios from YAML, runs the real services on a transactional sandbox,
captures SQL + before/after row snapshots per step, and emits a single JSON.

Run from inside the backend container:

    docker compose exec backend uv run python manage.py generate_walkthrough_data \\
      --scenarios /workspace/.claude/skills/mes-flow-visualizer/scenarios.yaml \\
      --validators /tmp/walkthrough-validators.json \\
      --out /workspace/docs/system-walkthrough/data.json

All DB writes are rolled back at the end — host DB stays clean.
"""

from __future__ import annotations

import json
import subprocess
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import argparse

    from django.db.models import Model

import yaml
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext
from django.utils.functional import Promise

from apps.inventory.models import (
    MaterialStockItem,
    MaterialStockLot,
    StockItem,
)
from apps.warehouse.models import GoodsReceipt, GoodsReceiptLine
from apps.workorders.models import (
    MaterialIssueNote,
    MaterialIssueNoteLine,
    ProductionReport,
    ProductionReportLine,
    WorkOrder,
    WorkOrderCutPlanLine,
    WorkOrderCutPlanPlacement,
    WorkOrderIssueLine,
    WorkOrderOutputLine,
    WorkOrderTaskLine,
)
from apps.workorders.scenarios import ScenarioEnv, build_env, resolve_action, resolve_setup

SNAPSHOT_MODELS: list[tuple[str, type[Model], str]] = [
    # (label, model, project filter expression — empty if no direct project FK)
    ("workorders_workorder", WorkOrder, "project_id"),
    ("workorders_workordertaskline", WorkOrderTaskLine, "work_order__project_id"),
    ("workorders_workorderissueline", WorkOrderIssueLine, "work_order__project_id"),
    ("workorders_workorderoutputline", WorkOrderOutputLine, "work_order__project_id"),
    ("workorders_workordercutplanline", WorkOrderCutPlanLine, "work_order__project_id"),
    (
        "workorders_workordercutplanplacement",
        WorkOrderCutPlanPlacement,
        "cut_plan_line__work_order__project_id",
    ),
    ("workorders_materialissuenote", MaterialIssueNote, "work_order__project_id"),
    ("workorders_materialissuenoteline", MaterialIssueNoteLine, "note__work_order__project_id"),
    ("workorders_productionreport", ProductionReport, "work_order__project_id"),
    ("workorders_productionreportline", ProductionReportLine, "report__work_order__project_id"),
    ("warehouse_goodsreceipt", GoodsReceipt, "project_id"),
    ("warehouse_goodsreceiptline", GoodsReceiptLine, "receipt__project_id"),
    ("inventory_materialstocklot", MaterialStockLot, "project_id"),
    ("inventory_materialstockitem", MaterialStockItem, "project_id"),
    ("inventory_stocklot", StockItem, "project_id"),
]

# Fields we strip from snapshots — high-noise auto fields that obscure the real diff.
NOISE_FIELDS = {"created_at", "updated_at", "history_date"}


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------


def _serialize_value(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Promise):
        return str(value)
    if isinstance(value, (list, tuple)):
        return [_serialize_value(v) for v in value]
    if isinstance(value, dict):
        return {k: _serialize_value(v) for k, v in value.items()}
    return str(value)


def _serialize_row(obj: Model) -> dict[str, Any]:
    row: dict[str, Any] = {}
    for field in obj._meta.fields:
        attname = field.attname
        if field.name in NOISE_FIELDS or attname in NOISE_FIELDS:
            continue
        row[attname] = _serialize_value(getattr(obj, attname))
    return row


def _capture_state(project_id: int) -> dict[str, list[dict[str, Any]]]:
    snapshot: dict[str, list[dict[str, Any]]] = {}
    for label, model, project_filter in SNAPSHOT_MODELS:
        qs = model._default_manager.all().order_by("pk")
        if project_filter:
            qs = qs.filter(**{project_filter: project_id})
        snapshot[label] = [_serialize_row(obj) for obj in qs]
    return snapshot


def _compute_diff(
    before: dict[str, list[dict[str, Any]]],
    after: dict[str, list[dict[str, Any]]],
) -> dict[str, list[dict[str, Any]]]:
    diff: dict[str, list[dict[str, Any]]] = {}
    for label in before.keys() | after.keys():
        before_by_id = {row["id"]: row for row in before.get(label, []) if "id" in row}
        after_by_id = {row["id"]: row for row in after.get(label, []) if "id" in row}
        entries: list[dict[str, Any]] = []
        for new_id in after_by_id.keys() - before_by_id.keys():
            entries.append({"op": "insert", "id": new_id, "row": after_by_id[new_id]})
        for deleted_id in before_by_id.keys() - after_by_id.keys():
            entries.append({"op": "delete", "id": deleted_id, "row": before_by_id[deleted_id]})
        for common_id in before_by_id.keys() & after_by_id.keys():
            old, new = before_by_id[common_id], after_by_id[common_id]
            changed = {k: (old.get(k), v) for k, v in new.items() if old.get(k) != v}
            if changed:
                entries.append({"op": "update", "id": common_id, "changed": changed})
        if entries:
            diff[label] = entries
    return diff


def _normalise_sql(sql: str) -> dict[str, Any]:
    upper = sql.lstrip().upper()
    if upper.startswith("SELECT"):
        kind = "select"
    elif upper.startswith("INSERT"):
        kind = "insert"
    elif upper.startswith("UPDATE"):
        kind = "update"
    elif upper.startswith("DELETE"):
        kind = "delete"
    elif upper.startswith("SAVEPOINT") or upper.startswith("RELEASE"):
        kind = "savepoint"
    elif upper.startswith("ROLLBACK"):
        kind = "rollback"
    else:
        kind = "other"
    return {
        "sql": sql,
        "kind": kind,
        "locks": "FOR UPDATE" in upper or "FOR SHARE" in upper,
    }


def _run_step(env: ScenarioEnv, step: dict[str, Any]) -> dict[str, Any]:
    setup_name = step.get("setup", "env_only")
    action_name = step["action"]
    setup_fn = resolve_setup(setup_name)
    action_fn = resolve_action(action_name)

    sp = transaction.savepoint()
    error: dict[str, str] | None = None
    result: Any = None
    try:
        prev = setup_fn(env)
        before = _capture_state(env.project.id)
        with CaptureQueriesContext(connection) as ctx:
            try:
                result = action_fn(env) if prev is None else action_fn(env, prev)
            except Exception as exc:
                error = {"type": exc.__class__.__name__, "message": str(exc)}
        after = _capture_state(env.project.id)
        diff = _compute_diff(before, after)
        sql_entries = [_normalise_sql(q["sql"]) for q in ctx.captured_queries]
    finally:
        transaction.savepoint_rollback(sp)

    return {
        "id": step["id"],
        "title": step.get("title", step["id"]),
        "mermaid_file": step.get("mermaid_file"),
        "step_actor": step.get("step_actor"),
        "side_effects": step.get("side_effects", []),
        "invariants_step_id": step.get("invariants_step_id"),
        "setup": setup_name,
        "action": action_name,
        "before": before,
        "after": after,
        "diff": diff,
        "sql": sql_entries,
        "result_repr": repr(result) if result is not None and not error else None,
        "error": error,
    }


def _run_scenario(scenario: dict[str, Any]) -> dict[str, Any]:
    sp_outer = transaction.savepoint()
    try:
        env = build_env()
        steps = [_run_step(env, step) for step in scenario["steps"]]
    finally:
        transaction.savepoint_rollback(sp_outer)
    return {
        "id": scenario["id"],
        "title": scenario["title"],
        "description": scenario.get("description", ""),
        "actor": scenario.get("actor"),
        "steps": steps,
    }


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip() or None
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


class Command(BaseCommand):
    help = "Generate docs/system-walkthrough/data.json from scenarios.yaml."

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--scenarios", type=Path, required=True)
        parser.add_argument("--validators", type=Path, required=False)
        parser.add_argument("--out", type=Path, required=True)
        parser.add_argument(
            "--scenario",
            type=str,
            default=None,
            help="Run only one scenario by id (debug mode).",
        )

    def handle(self, *args: Any, **opts: Any) -> None:
        scenarios_path: Path = opts["scenarios"]
        validators_path: Path | None = opts.get("validators")
        out_path: Path = opts["out"]
        only_scenario: str | None = opts.get("scenario")

        if not scenarios_path.exists():
            raise CommandError(f"Scenarios YAML not found: {scenarios_path}")

        manifest = yaml.safe_load(scenarios_path.read_text(encoding="utf-8"))
        scenarios = manifest.get("scenarios", [])
        invariants_mapping = manifest.get("invariants_mapping", {})
        if only_scenario:
            scenarios = [s for s in scenarios if s["id"] == only_scenario]
            if not scenarios:
                raise CommandError(f"Scenario '{only_scenario}' not found in manifest.")

        validators_data: dict[str, Any] = {}
        if validators_path and validators_path.exists():
            validators_data = json.loads(validators_path.read_text(encoding="utf-8"))

        scenario_outputs: list[dict[str, Any]] = []
        with transaction.atomic():
            sp_root = transaction.savepoint()
            try:
                for scenario in scenarios:
                    self.stdout.write(f"  · {scenario['id']}")
                    scenario_outputs.append(_run_scenario(scenario))
            finally:
                transaction.savepoint_rollback(sp_root)

        payload = {
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "git_commit": _git_commit(),
            "scenarios": scenario_outputs,
            "invariants_mapping": invariants_mapping,
            "validators": validators_data,
        }

        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        self.stdout.write(
            self.style.SUCCESS(
                f"Wrote {out_path} ({len(scenario_outputs)} scenarios, "
                f"{sum(len(s['steps']) for s in scenario_outputs)} steps)."
            )
        )
