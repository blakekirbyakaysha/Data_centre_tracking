"""Produce analyst-friendly pipeline and location summaries from Renewmap snapshots."""

from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from renewmap_compare import (
    CAPACITY_FIELDS,
    IDENTIFIER_FIELDS,
    LOCATION_FIELDS,
    STATUS_FIELDS,
    compare_projects,
    load_snapshot,
    nested_field,
)
from manual_overrides import (
    OVERRIDES_FILE,
    apply_overrides,
    load_overrides,
    override_source_updates,
    project_capacity_basis,
)


ROOT = Path(__file__).resolve().parent
REPORT_DIR = ROOT / "data" / "renewmap" / "reports"
MISSING = "<missing>"
INVALID = "<invalid>"
NEM_STATES = frozenset({"NSW", "VIC", "QLD", "SA", "TAS", "ACT"})
ACTIVE_PIPELINE_STATUSES = frozenset({
    "operating", "construction", "commissioning", "development",
})
STATE_PIPELINE_STATES = ("NSW", "QLD", "SA", "TAS", "VIC", "ACT", "Other / unknown")
STATE_PIPELINE_STAGES = (
    "Operating",
    "Construction",
    "Development — DA approved",
    "Development — DA in assessment",
    "Development — DA not submitted",
    "Development — DA withdrawn / not approved",
    "Development — other DA status",
    "Development — DA status missing",
    "Commissioning",
    "Active pipeline total",
)
STATE_REZ_CLASSIFICATIONS = ("REZ", "No REZ recorded", "Active pipeline total")


def new_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def load_run_manifest(path: Path) -> dict:
    if not path.exists():
        return {"schema_version": 1, "latest_run_id": None, "runs": []}
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != 1
        or not isinstance(manifest.get("runs"), list)
    ):
        raise ValueError(f"{path} has an unsupported or invalid report run manifest")
    return manifest


def archive_report_files(
    files: Iterable[Path],
    archive_path: Path,
) -> list[str]:
    archive_path.mkdir(parents=True, exist_ok=False)
    names = []
    for source in files:
        if source.is_file():
            shutil.copy2(source, archive_path / source.name)
            names.append(source.name)
    return sorted(names)


def write_run_manifest(path: Path, manifest: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def valid_scalar(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        text = str(value).strip()
        return text or None
    return INVALID


def status_value(project: dict) -> str:
    for field in STATUS_FIELDS:
        if field not in project:
            continue
        value = valid_scalar(project[field])
        if value is INVALID:
            return INVALID
        if value is not None:
            return value
    return MISSING


def capacity_value(project: dict) -> tuple[float | None, str]:
    for field in CAPACITY_FIELDS:
        if field not in project:
            continue
        value = project[field]
        if value is None:
            continue
        if isinstance(value, bool):
            return None, "invalid"
        if isinstance(value, (int, float)):
            number = float(value)
        elif isinstance(value, str):
            text = value.strip().replace(",", "")
            if text.lower().endswith("mw"):
                text = text[:-2].strip()
            try:
                number = float(text)
            except ValueError:
                return None, "invalid"
        else:
            return None, "invalid"
        if not math.isfinite(number) or number < 0:
            return None, "invalid"
        return number, "known"
    return None, "missing"


# Report grouping -> Renewmap fields tried in order (top level, then nested "fields").
LOCATION_ALIASES = {
    "lga": ("lga", "council_area"),
    "region": ("region", "aemo_sub_region_prj"),
    "aemo_rez": (
        "aemo_rez",
        "aemo_rez_2026_prj",
        "aemo_rez_2024_prj",
    ),
}


def location_value(project: dict, field: str) -> str:
    for name in LOCATION_ALIASES.get(field, (field,)):
        result = _location_value(project, name)
        if result != MISSING:
            return result
    return MISSING


def _location_value(project: dict, field: str) -> str:
    value = project.get(field)
    if value is None:
        value = nested_field(project, field)
        if isinstance(value, list) and all(isinstance(v, str) for v in value):
            value = "; ".join(v.strip() for v in value if v.strip()) or None
    if value is None:
        nested = project.get("location")
        if isinstance(nested, dict):
            value = nested.get(field)
    if value is None:
        nested = project.get("address")
        if isinstance(nested, dict):
            value = nested.get(field)
    result = valid_scalar(value)
    return MISSING if result is None else result


def increment(counter: Counter, key: str, amount: float = 1) -> None:
    counter[key] += amount


def report_network_group(project: dict) -> str | None:
    network = valid_scalar(project.get("network"))
    if network and network.casefold() == "nem":
        return "nem"
    state = location_value(project, "state")
    if network and network.casefold() == "off-grid" and state.upper() in NEM_STATES:
        return "off_grid"
    return None


def filter_report_scope(payload: dict, network_group: str) -> dict:
    return {
        **payload,
        "projects": [
            project for project in payload["projects"]
            if isinstance(project, dict)
            and report_network_group(project) == network_group
        ],
    }


def rez_classification(project: dict) -> str:
    for field in ("rez", "aemo_rez", "aemo_rez_2026_prj", "aemo_rez_2024_prj"):
        value = _location_value(project, field)
        if value not in (MISSING, INVALID) and value.casefold() not in {
            "none", "n/a", "na", "[]",
        }:
            return "REZ"
    return "No REZ recorded"


def state_pipeline_stage(project: dict) -> str | None:
    status = status_value(project).strip().casefold()
    if status == "operating":
        return "Operating"
    if status == "construction":
        return "Construction"
    if status == "commissioning":
        return "Commissioning"
    if status != "development":
        return None

    da_status = valid_scalar(project.get("da_status"))
    if da_status is None:
        return "Development — DA status missing"
    if da_status == INVALID:
        return "Development — other DA status"
    normalized_da = da_status.casefold().replace("-", " ").replace("_", " ")
    if normalized_da == "approved":
        return "Development — DA approved"
    if normalized_da in {"assessment", "in assessment"}:
        return "Development — DA in assessment"
    if normalized_da == "not submitted":
        return "Development — DA not submitted"
    if normalized_da in {"withdrawn", "not approved"}:
        return "Development — DA withdrawn / not approved"
    return "Development — other DA status"


def state_pipeline_state(project: dict) -> str:
    state = location_value(project, "state")
    normalized_state = state.upper()
    if normalized_state in STATE_PIPELINE_STATES:
        return normalized_state
    return "Other / unknown"


def snapshot_report(payload: dict, source: str) -> dict:
    projects = payload["projects"]
    status_counts = Counter()
    da_status_counts = Counter()
    network_counts = Counter()
    development_da_status_counts = Counter()
    state_counts = Counter()
    region_counts = Counter()
    rez_counts = Counter()
    aemo_rez_counts = Counter()
    lga_counts = Counter()
    postcode_counts = Counter()
    known_capacity_by_status = defaultdict(float)
    capacity_basis_counts = Counter()
    known_capacity_by_basis = defaultdict(float)
    known_capacity_by_state = defaultdict(float)
    known_capacity_by_region = defaultdict(float)
    known_capacity_by_rez = defaultdict(float)
    known_capacity_by_aemo_rez = defaultdict(float)
    status_state_capacity = defaultdict(float)
    status_region_capacity = defaultdict(float)
    development_da_capacity = defaultdict(float)
    rez_class_capacity = defaultdict(float)
    active_capacity_by_state = defaultdict(float)
    active_capacity_by_rez_classification = defaultdict(float)
    state_pipeline_capacity = defaultdict(float)
    state_pipeline_counts = Counter()
    state_rez_capacity = defaultdict(float)
    state_rez_counts = Counter()
    active_pipeline_capacity = 0.0
    active_project_count = 0

    missing_capacity = 0
    invalid_capacity = 0
    invalid_status = 0
    missing_location = Counter()
    invalid_location = Counter()

    for project in projects:
        if not isinstance(project, dict):
            invalid_status += 1
            invalid_capacity += 1
            for field in ("state", "region", "rez", "aemo_rez", "lga", "postcode"):
                invalid_location[field] += 1
            continue

        status = status_value(project)
        capacity_basis = project_capacity_basis(project)
        active_status = status.strip().casefold() in ACTIVE_PIPELINE_STATUSES
        if active_status:
            active_project_count += 1
            pipeline_stage = state_pipeline_stage(project)
            pipeline_state = state_pipeline_state(project)
            if pipeline_stage:
                state_pipeline_counts[(pipeline_stage, pipeline_state)] += 1
            rez_class = rez_classification(project)
            state_rez_counts[(rez_class, pipeline_state)] += 1
        if status == INVALID:
            invalid_status += 1
        increment(status_counts, status)
        da_status = valid_scalar(project.get("da_status"))
        increment(da_status_counts, da_status or MISSING)
        network = valid_scalar(project.get("network"))
        increment(network_counts, network or MISSING)
        if str(status).strip().casefold() == "development":
            increment(
                development_da_status_counts,
                da_status or MISSING,
            )

        location_counts = (
            ("state", state_counts),
            ("region", region_counts),
            ("rez", rez_counts),
            ("aemo_rez", aemo_rez_counts),
            ("lga", lga_counts),
            ("postcode", postcode_counts),
        )
        for field, counts in location_counts:
            location = location_value(project, field)
            increment(counts, location)
            if location == MISSING:
                missing_location[field] += 1
            elif location == INVALID:
                invalid_location[field] += 1

        capacity, capacity_state = capacity_value(project)
        if capacity_state == "missing":
            missing_capacity += 1
        elif capacity_state == "invalid":
            invalid_capacity += 1
        else:
            increment(known_capacity_by_status, status, capacity)
            increment(capacity_basis_counts, capacity_basis)
            increment(known_capacity_by_basis, capacity_basis, capacity)
            increment(status_state_capacity, f"{status}\0{location_value(project, 'state')}", capacity)
            increment(status_region_capacity, f"{status}\0{location_value(project, 'region')}", capacity)
            increment(rez_class_capacity, rez_classification(project), capacity)
            if active_status:
                active_pipeline_capacity += capacity
                state = location_value(project, "state")
                if state not in (MISSING, INVALID):
                    increment(active_capacity_by_state, state, capacity)
                increment(
                    active_capacity_by_rez_classification,
                    rez_classification(project),
                    capacity,
                )
                if pipeline_stage:
                    state_pipeline_capacity[(pipeline_stage, pipeline_state)] += capacity
                state_rez_capacity[(rez_class, pipeline_state)] += capacity
            if str(status).strip().casefold() == "development":
                increment(development_da_capacity, da_status or MISSING, capacity)
            state = location_value(project, "state")
            region = location_value(project, "region")
            if state != MISSING and state != INVALID:
                increment(known_capacity_by_state, state, capacity)
            if region != MISSING and region != INVALID:
                increment(known_capacity_by_region, region, capacity)
            rez = location_value(project, "rez")
            if rez not in (MISSING, INVALID):
                increment(known_capacity_by_rez, rez, capacity)
            aemo_rez = location_value(project, "aemo_rez")
            if aemo_rez not in (MISSING, INVALID):
                increment(known_capacity_by_aemo_rez, aemo_rez, capacity)

    known_capacity = sum(known_capacity_by_status.values())
    project_count = len(projects)
    for state in STATE_PIPELINE_STATES:
        state_pipeline_counts[("Active pipeline total", state)] = sum(
            state_pipeline_counts[(stage, state)]
            for stage in STATE_PIPELINE_STAGES
            if stage != "Active pipeline total"
        )
        state_pipeline_capacity[("Active pipeline total", state)] = sum(
            state_pipeline_capacity[(stage, state)]
            for stage in STATE_PIPELINE_STAGES
            if stage != "Active pipeline total"
        )
        state_rez_counts[("Active pipeline total", state)] = sum(
            state_rez_counts[(classification, state)]
            for classification in STATE_REZ_CLASSIFICATIONS
            if classification != "Active pipeline total"
        )
        state_rez_capacity[("Active pipeline total", state)] = sum(
            state_rez_capacity[(classification, state)]
            for classification in STATE_REZ_CLASSIFICATIONS
            if classification != "Active pipeline total"
        )

    return {
        "source": source,
        "project_count": project_count,
        "status_counts": dict(sorted(status_counts.items())),
        "da_status_counts": dict(sorted(da_status_counts.items())),
        "network_counts": dict(sorted(network_counts.items())),
        "development_da_status_counts": dict(sorted(development_da_status_counts.items())),
        "known_capacity_by_development_da_status_mw": {
            key: round(value, 6)
            for key, value in sorted(development_da_capacity.items())
        },
        "state_counts": dict(sorted(state_counts.items())),
        "region_counts": dict(sorted(region_counts.items())),
        "rez_counts": dict(sorted(rez_counts.items())),
        "aemo_rez_counts": dict(sorted(aemo_rez_counts.items())),
        "lga_counts": dict(sorted(lga_counts.items())),
        "postcode_counts": dict(sorted(postcode_counts.items())),
        "known_capacity_mw": round(known_capacity, 6),
        "capacity_basis_counts": dict(sorted(capacity_basis_counts.items())),
        "known_capacity_by_basis_mw": {
            key: round(value, 6)
            for key, value in sorted(known_capacity_by_basis.items())
        },
        "active_project_count": active_project_count,
        "active_pipeline_capacity_mw": round(active_pipeline_capacity, 6),
        "active_capacity_by_state_mw": {
            key: round(value, 6) for key, value in sorted(active_capacity_by_state.items())
        },
        "active_capacity_by_rez_classification_mw": {
            key: round(value, 6)
            for key, value in sorted(active_capacity_by_rez_classification.items())
        },
        "state_pipeline_capacity_mw": {
            f"{stage}\0{state}": round(value, 6)
            for (stage, state), value in sorted(state_pipeline_capacity.items())
        },
        "state_pipeline_project_counts": {
            f"{stage}\0{state}": count
            for (stage, state), count in sorted(state_pipeline_counts.items())
        },
        "state_rez_capacity_mw": {
            f"{classification}\0{state}": round(value, 6)
            for (classification, state), value in sorted(state_rez_capacity.items())
        },
        "state_rez_project_counts": {
            f"{classification}\0{state}": count
            for (classification, state), count in sorted(state_rez_counts.items())
        },
        "known_capacity_by_status_mw": {
            key: round(value, 6) for key, value in sorted(known_capacity_by_status.items())
        },
        "known_capacity_by_state_mw": {
            key: round(value, 6) for key, value in sorted(known_capacity_by_state.items())
        },
        "known_capacity_by_region_mw": {
            key: round(value, 6) for key, value in sorted(known_capacity_by_region.items())
        },
        "known_capacity_by_rez_mw": {
            key: round(value, 6) for key, value in sorted(known_capacity_by_rez.items())
        },
        "known_capacity_by_aemo_rez_mw": {
            key: round(value, 6) for key, value in sorted(known_capacity_by_aemo_rez.items())
        },
        "known_capacity_by_status_state_mw": {
            key.replace("\0", " | "): round(value, 6)
            for key, value in sorted(status_state_capacity.items())
        },
        "known_capacity_by_status_region_mw": {
            key.replace("\0", " | "): round(value, 6)
            for key, value in sorted(status_region_capacity.items())
        },
        "known_capacity_by_rez_classification_mw": {
            key: round(value, 6)
            for key, value in sorted(rez_class_capacity.items())
        },
        "data_quality": {
            "missing_capacity": missing_capacity,
            "invalid_capacity": invalid_capacity,
            "projects_with_known_capacity": sum(
                1 for project in projects
                if isinstance(project, dict) and capacity_value(project)[1] == "known"
            ),
            "invalid_status": invalid_status,
            "missing_location": dict(missing_location),
            "invalid_location": dict(invalid_location),
        },
    }


def parse_mw(value) -> float | None:
    return capacity_value({"project_size_mw": value})[0]


def capacity_deltas(before: dict, after: dict, key: str) -> list[dict]:
    old_values = before.get(key, {})
    new_values = after.get(key, {})
    return [
        {
            "group": group,
            "before_mw": round(old_values.get(group, 0), 6),
            "after_mw": round(new_values.get(group, 0), 6),
            "change_mw": round(new_values.get(group, 0) - old_values.get(group, 0), 6),
        }
        for group in sorted(set(old_values) | set(new_values))
    ]


def state_pipeline_deltas(before: dict, after: dict) -> list[dict]:
    before_capacity = before["state_pipeline_capacity_mw"]
    after_capacity = after["state_pipeline_capacity_mw"]
    before_counts = before["state_pipeline_project_counts"]
    after_counts = after["state_pipeline_project_counts"]
    rows = []
    for stage in STATE_PIPELINE_STAGES:
        for state in STATE_PIPELINE_STATES:
            key = f"{stage}\0{state}"
            old_capacity = before_capacity.get(key, 0)
            new_capacity = after_capacity.get(key, 0)
            old_count = before_counts.get(key, 0)
            new_count = after_counts.get(key, 0)
            rows.append({
                "stage": stage,
                "state": state,
                "before_project_count": old_count,
                "after_project_count": new_count,
                "project_count_change": new_count - old_count,
                "before_capacity_mw": round(old_capacity, 6),
                "after_capacity_mw": round(new_capacity, 6),
                "capacity_change_mw": round(new_capacity - old_capacity, 6),
            })
    return rows


def state_pipeline_markdown(snapshot: dict, change_rows: list[dict] | None = None) -> list[str]:
    headings = ["Pipeline stage", *STATE_PIPELINE_STATES, "Total"]
    lines = [
        "| " + " | ".join(headings) + " |",
        "|" + "|".join("---" for _ in headings) + "|",
    ]
    changes_by_cell = {
        (row["stage"], row["state"]): row for row in change_rows or []
    }
    for stage in STATE_PIPELINE_STAGES:
        row_values = []
        for state in STATE_PIPELINE_STATES:
            key = f"{stage}\0{state}"
            if change_rows is None:
                value = snapshot["state_pipeline_capacity_mw"].get(key, 0)
            else:
                change = changes_by_cell[(stage, state)]
                value = change["capacity_change_mw"]
            row_values.append(value)
        total = sum(row_values)
        formatted = [
            f"{value:+,.0f}" if change_rows is not None else f"{value:,.0f}"
            for value in row_values
        ]
        total_text = f"{total:+,.0f}" if change_rows is not None else f"{total:,.0f}"
        lines.append(f"| {stage} | {' | '.join(formatted)} | {total_text} |")
    return lines


def state_rez_deltas(before: dict, after: dict) -> list[dict]:
    before_capacity = before["state_rez_capacity_mw"]
    after_capacity = after["state_rez_capacity_mw"]
    before_counts = before["state_rez_project_counts"]
    after_counts = after["state_rez_project_counts"]
    rows = []
    for classification in STATE_REZ_CLASSIFICATIONS:
        for state in STATE_PIPELINE_STATES:
            key = f"{classification}\0{state}"
            old_capacity = before_capacity.get(key, 0)
            new_capacity = after_capacity.get(key, 0)
            old_count = before_counts.get(key, 0)
            new_count = after_counts.get(key, 0)
            rows.append({
                "classification": classification,
                "state": state,
                "before_project_count": old_count,
                "after_project_count": new_count,
                "project_count_change": new_count - old_count,
                "before_capacity_mw": round(old_capacity, 6),
                "after_capacity_mw": round(new_capacity, 6),
                "capacity_change_mw": round(new_capacity - old_capacity, 6),
            })
    return rows


def state_rez_markdown(snapshot: dict, change_rows: list[dict] | None = None) -> list[str]:
    headings = ["REZ classification", *STATE_PIPELINE_STATES, "Total"]
    lines = [
        "| " + " | ".join(headings) + " |",
        "|" + "|".join("---" for _ in headings) + "|",
    ]
    changes_by_cell = {
        (row["classification"], row["state"]): row for row in change_rows or []
    }
    for classification in STATE_REZ_CLASSIFICATIONS:
        row_values = []
        for state in STATE_PIPELINE_STATES:
            key = f"{classification}\0{state}"
            if change_rows is None:
                value = snapshot["state_rez_capacity_mw"].get(key, 0)
            else:
                change = changes_by_cell[(classification, state)]
                value = change["capacity_change_mw"]
            row_values.append(value)
        total = sum(row_values)
        formatted = [
            f"{value:+,.0f}" if change_rows is not None else f"{value:,.0f}"
            for value in row_values
        ]
        total_text = f"{total:+,.0f}" if change_rows is not None else f"{total:,.0f}"
        lines.append(
            f"| {classification} | {' | '.join(formatted)} | {total_text} |"
        )
    return lines


def pipeline_changes(before: dict, after: dict, comparison: dict) -> dict:
    status_movements = defaultdict(lambda: {"project_count": 0, "capacity_mw": 0.0})
    for transition in comparison["status_transitions"]:
        old_status = transition.get("old_status") or MISSING
        new_status = transition.get("new_status") or MISSING
        movement = status_movements[f"{old_status} -> {new_status}"]
        movement["project_count"] += 1
        movement["capacity_mw"] += parse_mw(transition.get("capacity")) or 0

    da_approvals = []
    for project_change in comparison["field_changes"]:
        for change in project_change["changes"]:
            if change["field"] != "da_status":
                continue
            if str(change["new"]).strip().casefold() != "approved":
                continue
            project = project_change["project"]
            da_approvals.append({
                **project,
                "capacity_mw": parse_mw(project.get("capacity")),
                "old_da_status": change["old"],
                "new_da_status": change["new"],
            })

    return {
        "capacity_delta_by_status_mw": capacity_deltas(
            before, after, "known_capacity_by_status_mw"
        ),
        "capacity_delta_by_state_mw": capacity_deltas(
            before, after, "active_capacity_by_state_mw"
        ),
        "capacity_delta_by_rez_classification_mw": capacity_deltas(
            before, after, "active_capacity_by_rez_classification_mw"
        ),
        "state_pipeline": state_pipeline_deltas(before, after),
        "state_rez": state_rez_deltas(before, after),
        "status_movements": [
            {
                "movement": movement,
                "project_count": values["project_count"],
                "capacity_mw": round(values["capacity_mw"], 6),
            }
            for movement, values in sorted(status_movements.items())
        ],
        "da_approvals": da_approvals,
    }


def off_grid_changes(before: dict, after: dict, comparison: dict) -> dict:
    status_deltas = capacity_deltas(
        before, after, "known_capacity_by_status_mw"
    )
    return {
        "before_active_capacity_mw": before["active_pipeline_capacity_mw"],
        "after_active_capacity_mw": after["active_pipeline_capacity_mw"],
        "active_capacity_change_mw": round(
            after["active_pipeline_capacity_mw"]
            - before["active_pipeline_capacity_mw"],
            6,
        ),
        "active_project_count_change": (
            after["active_project_count"] - before["active_project_count"]
        ),
        "capacity_delta_by_status_mw": [
            row for row in status_deltas
            if row["group"].strip().casefold() in ACTIVE_PIPELINE_STATUSES
        ],
        "additions": comparison["additions"],
        "observed_disappearances": comparison["observed_disappearances"],
        "status_transitions": comparison["status_transitions"],
    }


def format_gw(value) -> str:
    return "n/a" if value is None else f"{value / 1000:,.3f}"


def off_grid_markdown(report: dict) -> list[str]:
    snapshot = report["off_grid_snapshots"][-1]
    lines = [
        "## Off-grid pipeline (separate from NEM)",
        "",
        "A concise side-interest view for off-grid data centres located in NEM states.",
        "",
        f"**Active capacity:** {format_gw(snapshot['active_pipeline_capacity_mw'])} GW "
        f"across {snapshot['active_project_count']} projects.",
        "",
        "| Development status | Projects | Capacity (GW) |",
        "|---|---:|---:|",
    ]
    for status in ("Operating", "Construction", "Commissioning", "Development"):
        count = snapshot["status_counts"].get(status, 0)
        capacity = snapshot["known_capacity_by_status_mw"].get(status, 0)
        lines.append(f"| {status} | {count} | {format_gw(capacity)} |")
    if not report["off_grid_trends"]:
        lines.extend(["", "No earlier off-grid snapshot was supplied for comparison."])
        return lines

    trend = report["off_grid_trends"][-1]
    changes = trend["changes"]
    status_deltas = {
        row["group"]: row for row in changes["capacity_delta_by_status_mw"]
    }
    lines.extend([
        "",
        f"Compared with `{Path(trend['before']).stem}`:",
        "",
        "| Development status | Before (GW) | Now (GW) | Change (GW) |",
        "|---|---:|---:|---:|",
    ])
    for status in ("Operating", "Construction", "Commissioning", "Development"):
        delta = status_deltas.get(status, {})
        before_capacity = delta.get("before_mw", 0)
        after_capacity = delta.get("after_mw", 0)
        lines.append(
            f"| {status} | {format_gw(before_capacity)} | {format_gw(after_capacity)} | "
            f"{format_gw(after_capacity - before_capacity)} |"
        )
    lines.extend([
        f"| **Active pipeline** | {format_gw(changes['before_active_capacity_mw'])} | "
        f"{format_gw(changes['after_active_capacity_mw'])} | "
        f"{format_gw(changes['active_capacity_change_mw'])} |",
        "",
        f"Entries: {len(changes['additions'])}; observed disappearances: "
        f"{len(changes['observed_disappearances'])}.",
    ])
    return lines


def monthly_update_markdown(report: dict) -> str:
    snapshot = report["snapshots"][-1]
    lines = [
        "# Data centre pipeline update",
        "",
        f"**As at:** `{Path(snapshot['source']).stem}`  ",
        f"**Scope:** {report['scope']}",
        f"**Off-grid side-interest:** {report['off_grid_scope']}",
        "",
        "Capacity totals show Renewmap's reported MW values in GW; they do not "
        "convert between IT and facility load. Totals include known, valid values "
        "only and are not demand forecasts.",
        "",
        "## Recorded capacity load basis",
        "",
        "| Load basis | Projects | Reported capacity (GW) |",
        "|---|---:|---:|",
    ]
    for basis, count in snapshot["capacity_basis_counts"].items():
        capacity = snapshot["known_capacity_by_basis_mw"].get(basis, 0)
        lines.append(f"| {basis} | {count} | {format_gw(capacity)} |")
    lines.extend([
        "",
        "## Current pipeline",
        "",
        "| Development status | Projects | Capacity (GW) |",
        "|---|---:|---:|",
    ])
    for status, count in snapshot["status_counts"].items():
        if status.strip().casefold() not in ACTIVE_PIPELINE_STATUSES:
            continue
        capacity = snapshot["known_capacity_by_status_mw"].get(status, 0)
        lines.append(f"| {status} | {count} | {format_gw(capacity)} |")
    lines.append(
        f"| **Active pipeline** | {snapshot['active_project_count']} | "
        f"**{format_gw(snapshot['active_pipeline_capacity_mw'])}** |"
    )
    other_statuses = [
        (status, count) for status, count in snapshot["status_counts"].items()
        if status.strip().casefold() not in ACTIVE_PIPELINE_STATUSES
    ]
    if other_statuses:
        lines.extend([
            "",
            "Other and terminal statuses (excluded from active pipeline):",
            "",
            "| Status | Projects | Known capacity (GW) |",
            "|---|---:|---:|",
        ])
        for status, count in other_statuses:
            capacity = snapshot["known_capacity_by_status_mw"].get(status, 0)
            lines.append(f"| {status} | {count} | {format_gw(capacity)} |")

    development_capacity = snapshot["known_capacity_by_status_mw"].get("Development", 0)
    approved_capacity = snapshot["known_capacity_by_development_da_status_mw"].get(
        "Approved", 0
    )
    lines.extend([
        "",
        f"**Development with DA approved:** {format_gw(approved_capacity)} GW "
        f"of {format_gw(development_capacity)} GW.",
        "",
        "## State pipeline capacity (MW)",
        "",
        "Development is split by DA status. DA withdrawn and not approved are grouped; "
        "missing and other DA statuses remain separate. Values are rounded to the nearest MW.",
        "",
    ])
    lines.extend(state_pipeline_markdown(snapshot))
    lines.extend([
        "",
        "### Active pipeline by state and REZ classification (MW)",
        "",
        "“No REZ recorded” means no REZ value was present in the source; it is not "
        "independently verified as outside a REZ.",
        "",
    ])
    lines.extend(state_rez_markdown(snapshot))
    lines.extend(["", *off_grid_markdown(report), "", "## Changes since previous snapshot", ""])
    if not report["trends"]:
        lines.append("No earlier snapshot was supplied for comparison.")
        return "\n".join(lines) + "\n"

    trend = report["trends"][-1]
    changes = trend["pipeline_changes"]
    lines.extend([
        f"Compared with `{Path(trend['before']).stem}`:",
        "",
        "### State pipeline capacity change (MW)",
        "",
        "Positive values indicate growth; negative values indicate a reduction. "
        "Values are rounded to the nearest MW.",
        "",
    ])
    lines.extend(state_pipeline_markdown(snapshot, changes["state_pipeline"]))
    lines.extend([
        "",
        "### REZ classification by state change (MW)",
        "",
    ])
    lines.extend(state_rez_markdown(snapshot, changes["state_rez"]))
    lines.extend([
        "",
        "### REZ and non-REZ pipeline",
        "",
        "| Classification | Before (GW) | Now (GW) | Change (GW) |",
        "|---|---:|---:|---:|",
    ])
    for row in changes["capacity_delta_by_rez_classification_mw"]:
        lines.append(
            f"| {row['group']} | {format_gw(row['before_mw'])} | "
            f"{format_gw(row['after_mw'])} | {format_gw(row['change_mw'])} |"
        )
    lines.extend([
        "",
        "_“No REZ recorded” means no REZ value was present in the source; it is "
        "not independently verified as outside a REZ._",
        "",
        "### Status and DA movements",
        "",
    ])
    if changes["status_movements"]:
        lines.extend([
            "| Status change | Projects | Capacity (GW) |",
            "|---|---:|---:|",
        ])
        for row in changes["status_movements"]:
            lines.append(
                f"| {row['movement']} | {row['project_count']} | "
                f"{format_gw(row['capacity_mw'])} |"
            )
    else:
        lines.append("No matched projects changed development status.")
    approved_projects = changes["da_approvals"]
    approved_mw = sum(row["capacity_mw"] or 0 for row in approved_projects)
    lines.extend([
        "",
        f"**New DA approvals recorded:** {len(approved_projects)} projects, "
        f"{format_gw(approved_mw)} GW.",
        "",
    ])
    if approved_projects:
        lines.extend(
            f"- DA approved: {project.get('name') or project.get('identity') or 'Unnamed project'} "
            f"({project.get('location') or 'state unknown'}) — "
            f"{format_gw(project['capacity_mw'])} GW"
            for project in approved_projects
        )
        lines.append("")
    lines.extend([
        "### New entries and observed disappearances",
        "",
    ])
    comparison = trend["comparison"]
    for heading, key in (
        ("New entries", "additions"),
        ("Observed disappearances (not confirmed withdrawals)", "observed_disappearances"),
    ):
        projects = comparison[key]
        lines.append(f"**{heading}:** {len(projects)}")
        if projects:
            lines.append("")
            lines.extend(
                f"- {project.get('name') or project.get('identity') or 'Unnamed project'} "
                f"— {project.get('status') or 'status unknown'}, "
                f"{project.get('location') or 'state unknown'}, "
                f"{format_gw(parse_mw(project.get('capacity')))} GW"
                for project in projects
            )
        lines.append("")
    lines.extend([
        "## Data notes",
        "",
        f"- {snapshot['data_quality']['missing_capacity']} projects have missing "
        f"capacity and {snapshot['data_quality']['invalid_capacity']} have invalid "
        "capacity; these are excluded from capacity totals.",
        "- A project missing from a later snapshot is an observed disappearance, "
        "not proof of cancellation or withdrawal.",
    ])
    return "\n".join(lines) + "\n"


def write_csv(path: Path, fieldnames: list[str], rows: Iterable[dict]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


def write_count_csv(path: Path, counts: dict) -> Path:
    return write_csv(
        path,
        ["value", "project_count"],
        [{"value": key, "project_count": value} for key, value in counts.items()],
    )


def write_capacity_csv(path: Path, prefix: str, capacities: dict) -> Path:
    rows = [{"value": key, "known_capacity_mw": value} for key, value in capacities.items()]
    return write_csv(path, ["value", "known_capacity_mw"], rows)


def save_report(report: dict, output_dir: Path) -> dict[str, Path]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = output_dir / "run_manifest.json"
    manifest = load_run_manifest(manifest_path)
    archive_root = output_dir / "archive"
    archive_root.mkdir(parents=True, exist_ok=True)
    if not manifest["runs"]:
        existing_files = [
            path for path in output_dir.iterdir()
            if path.is_file() and path.name != manifest_path.name
        ]
        if existing_files:
            legacy_run_id = f"pre-manifest-{new_run_id()}"
            legacy_archive = archive_root / legacy_run_id
            archived_files = archive_report_files(existing_files, legacy_archive)
            manifest["runs"].append({
                "run_id": legacy_run_id,
                "generated": None,
                "snapshots": [],
                "archive_dir": str(Path("archive") / legacy_run_id),
                "files": archived_files,
                "kind": "pre-manifest reports",
            })

    run_id = new_run_id()
    while (archive_root / run_id).exists():
        run_id = new_run_id()
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    report["generated"] = generated
    report["run_id"] = run_id

    summary_path = output_dir / "summary.json"
    summary_tmp = summary_path.with_suffix(".tmp")
    summary_tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    summary_tmp.replace(summary_path)

    snapshot = report["snapshots"][-1]
    outputs = {"summary": summary_path}
    monthly_path = output_dir / "monthly_update.md"
    monthly_path.write_text(monthly_update_markdown(report), encoding="utf-8")
    outputs["monthly_update"] = monthly_path
    pipeline_rows = []
    for status, count in snapshot["status_counts"].items():
        pipeline_rows.append({
            "measure": "development_status",
            "group": status,
            "project_count": count,
            "known_capacity_mw": snapshot["known_capacity_by_status_mw"].get(status, 0),
        })
    for da_status, capacity in snapshot["known_capacity_by_development_da_status_mw"].items():
        pipeline_rows.append({
            "measure": "development_da_status",
            "group": da_status,
            "project_count": snapshot["development_da_status_counts"].get(da_status, 0),
            "known_capacity_mw": capacity,
        })
    for rez_class, capacity in snapshot["active_capacity_by_rez_classification_mw"].items():
        pipeline_rows.append({
            "measure": "rez_classification",
            "group": rez_class,
            "project_count": "",
            "known_capacity_mw": capacity,
        })
    for state, capacity in snapshot["active_capacity_by_state_mw"].items():
        pipeline_rows.append({
            "measure": "state",
            "group": state,
            "project_count": "",
            "known_capacity_mw": capacity,
        })
    pipeline_rows.append({
        "measure": "active_pipeline_total",
        "group": "Operating, construction, commissioning, development",
        "project_count": snapshot["active_project_count"],
        "known_capacity_mw": snapshot["active_pipeline_capacity_mw"],
    })
    outputs["pipeline_summary"] = write_csv(
        output_dir / "pipeline_summary.csv",
        ["measure", "group", "project_count", "known_capacity_mw"],
        pipeline_rows,
    )
    off_grid_snapshot = report["off_grid_snapshots"][-1]
    off_grid_summary_rows = [
        {
            "status": status,
            "project_count": off_grid_snapshot["status_counts"].get(status, 0),
            "capacity_mw": off_grid_snapshot["known_capacity_by_status_mw"].get(status, 0),
        }
        for status in ("Operating", "Construction", "Commissioning", "Development")
    ]
    off_grid_summary_rows.append({
        "status": "Active pipeline total",
        "project_count": off_grid_snapshot["active_project_count"],
        "capacity_mw": off_grid_snapshot["active_pipeline_capacity_mw"],
    })
    outputs["off_grid_summary"] = write_csv(
        output_dir / "off_grid_summary.csv",
        ["status", "project_count", "capacity_mw"],
        off_grid_summary_rows,
    )
    off_grid_change_rows = []
    for trend in report["off_grid_trends"]:
        changes = trend["changes"]
        off_grid_change_rows.append({
            "before": trend["before"],
            "after": trend["after"],
            "measure": "active_pipeline_total",
            "status": "Active pipeline total",
            "before_capacity_mw": changes["before_active_capacity_mw"],
            "after_capacity_mw": changes["after_active_capacity_mw"],
            "capacity_change_mw": changes["active_capacity_change_mw"],
            "active_project_count_change": changes["active_project_count_change"],
            "new_entries": len(changes["additions"]),
            "observed_disappearances": len(changes["observed_disappearances"]),
        })
        for row in changes["capacity_delta_by_status_mw"]:
            off_grid_change_rows.append({
                "before": trend["before"],
                "after": trend["after"],
                "measure": "development_status",
                "status": row["group"],
                "before_capacity_mw": row["before_mw"],
                "after_capacity_mw": row["after_mw"],
                "capacity_change_mw": row["change_mw"],
                "active_project_count_change": "",
                "new_entries": "",
                "observed_disappearances": "",
            })
    outputs["off_grid_changes"] = write_csv(
        output_dir / "off_grid_changes.csv",
        [
            "before", "after", "measure", "status",
            "before_capacity_mw", "after_capacity_mw", "capacity_change_mw",
            "active_project_count_change", "new_entries", "observed_disappearances",
        ],
        off_grid_change_rows,
    )
    state_pipeline_rows = []
    for stage in STATE_PIPELINE_STAGES:
        for state in STATE_PIPELINE_STATES:
            key = f"{stage}\0{state}"
            state_pipeline_rows.append({
                "stage": stage,
                "state": state,
                "project_count": snapshot["state_pipeline_project_counts"].get(key, 0),
                "capacity_mw": snapshot["state_pipeline_capacity_mw"].get(key, 0),
            })
    outputs["state_pipeline"] = write_csv(
        output_dir / "state_pipeline.csv",
        ["stage", "state", "project_count", "capacity_mw"],
        state_pipeline_rows,
    )
    state_pipeline_change_rows = []
    for trend in report["trends"]:
        for row in trend["pipeline_changes"]["state_pipeline"]:
            state_pipeline_change_rows.append({
                "before": trend["before"],
                "after": trend["after"],
                **row,
            })
    outputs["state_pipeline_changes"] = write_csv(
        output_dir / "state_pipeline_changes.csv",
        [
            "before", "after", "stage", "state",
            "before_project_count", "after_project_count", "project_count_change",
            "before_capacity_mw", "after_capacity_mw", "capacity_change_mw",
        ],
        state_pipeline_change_rows,
    )
    state_rez_rows = []
    for classification in STATE_REZ_CLASSIFICATIONS:
        for state in STATE_PIPELINE_STATES:
            key = f"{classification}\0{state}"
            state_rez_rows.append({
                "classification": classification,
                "state": state,
                "project_count": snapshot["state_rez_project_counts"].get(key, 0),
                "capacity_mw": snapshot["state_rez_capacity_mw"].get(key, 0),
            })
    outputs["state_rez_pipeline"] = write_csv(
        output_dir / "state_rez_pipeline.csv",
        ["classification", "state", "project_count", "capacity_mw"],
        state_rez_rows,
    )
    state_rez_change_rows = []
    for trend in report["trends"]:
        for row in trend["pipeline_changes"]["state_rez"]:
            state_rez_change_rows.append({
                "before": trend["before"],
                "after": trend["after"],
                **row,
            })
    outputs["state_rez_pipeline_changes"] = write_csv(
        output_dir / "state_rez_pipeline_changes.csv",
        [
            "before", "after", "classification", "state",
            "before_project_count", "after_project_count", "project_count_change",
            "before_capacity_mw", "after_capacity_mw", "capacity_change_mw",
        ],
        state_rez_change_rows,
    )
    approval_rows = []
    for trend in report["trends"]:
        for project in trend["pipeline_changes"]["da_approvals"]:
            approval_rows.append({
                "before": trend["before"],
                "after": trend["after"],
                "identity": project.get("identity"),
                "name": project.get("name"),
                "old_da_status": project.get("old_da_status"),
                "new_da_status": project.get("new_da_status"),
                "capacity_mw": project.get("capacity_mw"),
                "state": project.get("location")
                if isinstance(project.get("location"), str) else "",
            })
    outputs["da_approvals"] = write_csv(
        output_dir / "da_approvals.csv",
        ["before", "after", "identity", "name", "old_da_status",
         "new_da_status", "capacity_mw", "state"],
        approval_rows,
    )
    outputs["status_counts"] = write_count_csv(
        output_dir / "status_counts.csv", snapshot["status_counts"]
    )
    outputs["da_status_counts"] = write_count_csv(
        output_dir / "da_status_counts.csv", snapshot["da_status_counts"]
    )
    outputs["network_counts"] = write_count_csv(
        output_dir / "network_counts.csv", snapshot["network_counts"]
    )
    outputs["development_da_status_counts"] = write_count_csv(
        output_dir / "development_da_status_counts.csv",
        snapshot["development_da_status_counts"],
    )
    for field in ("state", "region", "rez", "aemo_rez", "lga", "postcode"):
        outputs[f"{field}_counts"] = write_count_csv(
            output_dir / f"{field}_counts.csv", snapshot[f"{field}_counts"]
        )
    outputs["capacity_status"] = write_capacity_csv(
        output_dir / "capacity_by_status.csv",
        "status",
        snapshot["known_capacity_by_status_mw"],
    )
    basis_rows = [
        {
            "capacity_basis": basis,
            "project_count": count,
            "known_capacity_mw": snapshot["known_capacity_by_basis_mw"].get(basis, 0),
        }
        for basis, count in snapshot["capacity_basis_counts"].items()
    ]
    outputs["capacity_load_basis"] = write_csv(
        output_dir / "capacity_by_load_basis.csv",
        ["capacity_basis", "project_count", "known_capacity_mw"],
        basis_rows,
    )
    outputs["capacity_state"] = write_capacity_csv(
        output_dir / "capacity_by_state.csv",
        "state",
        snapshot["known_capacity_by_state_mw"],
    )
    outputs["capacity_region"] = write_capacity_csv(
        output_dir / "capacity_by_region.csv",
        "region",
        snapshot["known_capacity_by_region_mw"],
    )
    outputs["capacity_rez"] = write_capacity_csv(
        output_dir / "capacity_by_rez.csv",
        "rez",
        snapshot["known_capacity_by_rez_mw"],
    )
    outputs["capacity_aemo_rez"] = write_capacity_csv(
        output_dir / "capacity_by_aemo_rez.csv",
        "aemo_rez",
        snapshot["known_capacity_by_aemo_rez_mw"],
    )
    outputs["capacity_status_state"] = write_capacity_csv(
        output_dir / "capacity_by_status_state.csv",
        "status_state",
        snapshot["known_capacity_by_status_state_mw"],
    )
    outputs["capacity_status_region"] = write_capacity_csv(
        output_dir / "capacity_by_status_region.csv",
        "status_region",
        snapshot["known_capacity_by_status_region_mw"],
    )

    quality = snapshot["data_quality"]
    quality_rows = [
        {"measure": "missing_capacity", "count": quality["missing_capacity"]},
        {"measure": "invalid_capacity", "count": quality["invalid_capacity"]},
        {"measure": "projects_with_known_capacity", "count": quality["projects_with_known_capacity"]},
        {"measure": "invalid_status", "count": quality["invalid_status"]},
    ]
    for field, count in quality["missing_location"].items():
        quality_rows.append({"measure": f"missing_{field}", "count": count})
    for field, count in quality["invalid_location"].items():
        quality_rows.append({"measure": f"invalid_{field}", "count": count})
    outputs["data_quality"] = write_csv(
        output_dir / "data_quality.csv",
        ["measure", "count"],
        quality_rows,
    )

    trend_rows = []
    for trend in report["trends"]:
        trend_rows.append({
            "before": trend["before"],
            "after": trend["after"],
            "additions": trend["totals"]["additions"],
            "observed_disappearances": trend["totals"]["observed_disappearances"],
            "status_transitions": trend["totals"]["status_transitions"],
            "projects_with_field_changes": trend["totals"]["projects_with_field_changes"],
            "unidentified_before": trend["totals"]["unidentified_before"],
            "unidentified_after": trend["totals"]["unidentified_after"],
        })
    outputs["trends"] = write_csv(
        output_dir / "trend_counts.csv",
        [
            "before", "after", "additions", "observed_disappearances",
            "status_transitions", "projects_with_field_changes",
            "unidentified_before", "unidentified_after",
        ],
        trend_rows,
    )

    change_rows = []
    for trend in report["trends"]:
        for measure, key in (
            ("status", "capacity_delta_by_status_mw"),
            ("state", "capacity_delta_by_state_mw"),
            ("rez_classification", "capacity_delta_by_rez_classification_mw"),
        ):
            for row in trend["pipeline_changes"][key]:
                change_rows.append({
                    "before": trend["before"],
                    "after": trend["after"],
                    "measure": measure,
                    **row,
                })
    outputs["pipeline_changes"] = write_csv(
        output_dir / "pipeline_changes.csv",
        ["before", "after", "measure", "group", "before_mw", "after_mw", "change_mw"],
        change_rows,
    )

    movement_rows = []
    for trend in report["trends"]:
        comparison = trend["comparison"]
        for transition in comparison["status_transitions"]:
            movement_rows.append({
                "before": trend["before"],
                "after": trend["after"],
                "identity": transition.get("identity"),
                "name": transition.get("name"),
                "old_status": transition.get("old_status"),
                "new_status": transition.get("new_status"),
                "confirmed_cancellation": transition.get("confirmed_cancellation"),
                "capacity_mw": parse_mw(transition.get("capacity")),
            })
    outputs["movements"] = write_csv(
        output_dir / "status_movements.csv",
        ["before", "after", "identity", "name", "old_status", "new_status",
         "confirmed_cancellation", "capacity_mw"],
        movement_rows,
    )

    event_rows = []
    for trend in report["trends"]:
        for project in trend["comparison"]["additions"]:
            event_rows.append({
                "before": trend["before"], "after": trend["after"],
                "event": "addition", "identity": project.get("identity"),
                "name": project.get("name"),
                "status": project.get("status"),
                "capacity_mw": parse_mw(project.get("capacity")),
                "state": project.get("location") if isinstance(project.get("location"), str) else "",
            })
        for project in trend["comparison"]["observed_disappearances"]:
            event_rows.append({
                "before": trend["before"], "after": trend["after"],
                "event": "observed_disappearance", "identity": project.get("identity"),
                "name": project.get("name"),
                "status": project.get("status"),
                "capacity_mw": parse_mw(project.get("capacity")),
                "state": project.get("location") if isinstance(project.get("location"), str) else "",
            })
    outputs["events"] = write_csv(
        output_dir / "entries_disappearances.csv",
        ["before", "after", "event", "identity", "name", "status", "capacity_mw", "state"],
        event_rows,
    )

    changed_location_status_rows = []
    location_status_fields = set(STATUS_FIELDS) | set(LOCATION_FIELDS)
    for trend in report["trends"]:
        for project_change in trend["comparison"]["field_changes"]:
            project = project_change["project"]
            for change in project_change["changes"]:
                field = change["field"]
                top_level_field = field.split(".", 1)[0]
                if top_level_field not in location_status_fields:
                    continue
                changed_location_status_rows.append({
                    "before": trend["before"],
                    "after": trend["after"],
                    "identity": project.get("identity"),
                    "name": project.get("name"),
                    "field": field,
                    "old": json.dumps(change["old"], ensure_ascii=False)
                    if change["old"] is not None else "",
                    "new": json.dumps(change["new"], ensure_ascii=False)
                    if change["new"] is not None else "",
                })
    outputs["location_status_changes"] = write_csv(
        output_dir / "location_status_changes.csv",
        ["before", "after", "identity", "name", "field", "old", "new"],
        changed_location_status_rows,
    )
    outputs["manual_override_source_updates"] = write_csv(
        output_dir / "manual_override_source_updates.csv",
        [
            "project_id",
            "project_name",
            "field",
            "manual_value",
            "renewmap_field",
            "renewmap_value",
            "values_match",
            "recommended_action",
        ],
        report.get("manual_override_source_updates", []),
    )
    run_archive = archive_root / run_id
    archived_files = archive_report_files(outputs.values(), run_archive)
    manifest["runs"].append({
        "run_id": run_id,
        "generated": generated,
        "snapshots": [snapshot["source"] for snapshot in report["snapshots"]],
        "archive_dir": str(Path("archive") / run_id),
        "files": archived_files,
        "kind": "report run",
    })
    manifest["latest_run_id"] = run_id
    write_run_manifest(manifest_path, manifest)
    outputs["run_manifest"] = manifest_path
    return outputs


def build_report(
    paths: list[Path],
    data_centres_only: bool = True,
    overrides_path: Path = OVERRIDES_FILE,
) -> dict:
    overrides = load_overrides(overrides_path)
    snapshots = []
    loaded = []
    off_grid_snapshots = []
    off_grid_loaded = []
    raw_loaded = []
    for path in paths:
        payload = load_snapshot(path, data_centres_only)
        raw_loaded.append(payload)
        loaded.append(filter_report_scope(payload, "nem"))
        off_grid_loaded.append(filter_report_scope(payload, "off_grid"))
        overridden_payload = apply_overrides(payload, overrides)
        snapshots.append(
            snapshot_report(filter_report_scope(overridden_payload, "nem"), str(path))
        )
        off_grid_snapshots.append(
            snapshot_report(
                filter_report_scope(overridden_payload, "off_grid"),
                str(path),
            )
        )

    trends = []
    off_grid_trends = []
    for index in range(1, len(loaded)):
        before_path = Path(paths[index - 1])
        after_path = Path(paths[index])
        comparison = compare_projects(
            loaded[index - 1],
            loaded[index],
            str(before_path),
            str(after_path),
        )
        trends.append({
            "before": str(before_path),
            "after": str(after_path),
            "totals": comparison["totals"],
            "pipeline_changes": pipeline_changes(
                snapshots[index - 1], snapshots[index], comparison
            ),
            "comparison": comparison,
        })
        off_grid_comparison = compare_projects(
            off_grid_loaded[index - 1],
            off_grid_loaded[index],
            str(before_path),
            str(after_path),
        )
        off_grid_trends.append({
            "before": str(before_path),
            "after": str(after_path),
            "totals": off_grid_comparison["totals"],
            "changes": off_grid_changes(
                off_grid_snapshots[index - 1],
                off_grid_snapshots[index],
                off_grid_comparison,
            ),
            "comparison": off_grid_comparison,
        })

    source_updates = (
        override_source_updates(raw_loaded[-1], overrides)
        if raw_loaded else []
    )
    return {
        "scope": (
            "NEM-connected data-centre projects (technology 'Data Centre')"
            if data_centres_only else
            "NEM-connected projects (all technologies)"
        ),
        "off_grid_scope": (
            "Off-grid data-centre projects (technology 'Data Centre') in NSW, VIC, "
            "QLD, SA, TAS, or ACT, reported separately from NEM"
            if data_centres_only else
            "Off-grid projects (all technologies) in NSW, VIC, QLD, SA, TAS, or ACT"
        ),
        "geographic_grouping": (
            "Separate counts and known capacity are reported by state, region "
            "(AEMO sub-region), Renewmap REZ, AEMO REZ, LGA (Renewmap council_area), and postcode "
            "(not supplied by Renewmap). Missing and invalid values remain separate "
            "buckets; location values are not geocoded or inferred. Manual overrides "
            "are applied to snapshot summaries."
        ),
        "network_scope": (
            "NEM-connected projects form the detailed main pipeline. Off-grid "
            "projects in NSW, VIC, QLD, SA, TAS, or ACT are summarized separately. "
            "Other networks and off-grid projects outside those jurisdictions are excluded."
        ),
        "capacity_grouping": (
            "Known capacity is the sum of numeric MW values from manual overrides or "
            "project_size_mw (or fallback capacity fields); missing, negative, non-numeric, and non-finite "
            "values are excluded and counted as missing or invalid."
        ),
        "manual_overrides": {
            "source": str(overrides_path),
            "rows": len(overrides),
            "source_updates": len(source_updates),
            "matched_latest": sum(
                1
                for project in raw_loaded[-1]["projects"]
                if isinstance(project, dict)
                and any(
                    project.get(field) is not None
                    and str(project[field]).strip() in overrides
                    for field in IDENTIFIER_FIELDS
                )
            ) if loaded else 0,
        },
        "manual_override_source_updates": source_updates,
        "snapshots": snapshots,
        "trends": trends,
        "off_grid_snapshots": off_grid_snapshots,
        "off_grid_trends": off_grid_trends,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Summarise pipeline and location trends from dated Renewmap snapshots."
    )
    parser.add_argument("snapshots", nargs="+", help="Two or more dated snapshot JSON files")
    parser.add_argument(
        "--output-dir",
        default=str(REPORT_DIR),
        help="Output directory (default: data/renewmap/reports)",
    )
    parser.add_argument(
        "--all-projects", action="store_true",
        help="Include every Renewmap project, not just technology 'Data Centre'",
    )
    parser.add_argument(
        "--overrides",
        default=str(OVERRIDES_FILE),
        help="CSV of project_id-keyed manual overrides",
    )
    args = parser.parse_args()

    paths = [Path(path) for path in args.snapshots]
    report = build_report(paths, not args.all_projects, Path(args.overrides))
    outputs = save_report(report, Path(args.output_dir))
    print(json.dumps({
        "snapshots": len(paths),
        "latest_project_count": report["snapshots"][-1]["project_count"],
        "latest_active_pipeline_capacity_mw": report["snapshots"][-1]["active_pipeline_capacity_mw"],
        "latest_off_grid_project_count": report["off_grid_snapshots"][-1]["project_count"],
        "latest_off_grid_active_pipeline_capacity_mw": (
            report["off_grid_snapshots"][-1]["active_pipeline_capacity_mw"]
        ),
        "trend_pairs": len(report["trends"]),
        "manual_override_source_updates": report["manual_overrides"]["source_updates"],
        "outputs": {name: str(path) for name, path in outputs.items()},
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
