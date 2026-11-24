"""Produce analyst-friendly pipeline and location summaries from Renewmap snapshots."""

from __future__ import annotations

import argparse
import csv
import json
import math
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
)


ROOT = Path(__file__).resolve().parent
REPORT_DIR = ROOT / "data" / "renewmap" / "reports"
MISSING = "<missing>"
INVALID = "<invalid>"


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
    known_capacity_by_state = defaultdict(float)
    known_capacity_by_region = defaultdict(float)
    known_capacity_by_rez = defaultdict(float)
    known_capacity_by_aemo_rez = defaultdict(float)
    status_state_capacity = defaultdict(float)
    status_region_capacity = defaultdict(float)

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
            increment(status_state_capacity, f"{status}\0{location_value(project, 'state')}", capacity)
            increment(status_region_capacity, f"{status}\0{location_value(project, 'region')}", capacity)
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

    return {
        "source": source,
        "project_count": project_count,
        "status_counts": dict(sorted(status_counts.items())),
        "da_status_counts": dict(sorted(da_status_counts.items())),
        "network_counts": dict(sorted(network_counts.items())),
        "development_da_status_counts": dict(sorted(development_da_status_counts.items())),
        "state_counts": dict(sorted(state_counts.items())),
        "region_counts": dict(sorted(region_counts.items())),
        "rez_counts": dict(sorted(rez_counts.items())),
        "aemo_rez_counts": dict(sorted(aemo_rez_counts.items())),
        "lga_counts": dict(sorted(lga_counts.items())),
        "postcode_counts": dict(sorted(postcode_counts.items())),
        "known_capacity_mw": round(known_capacity, 6),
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

    generated = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    report["generated"] = generated

    summary_path = output_dir / "summary.json"
    summary_tmp = summary_path.with_suffix(".tmp")
    summary_tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    summary_tmp.replace(summary_path)

    snapshot = report["snapshots"][-1]
    outputs = {"summary": summary_path}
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
            })
    outputs["movements"] = write_csv(
        output_dir / "status_movements.csv",
        ["before", "after", "identity", "name", "old_status", "new_status", "confirmed_cancellation"],
        movement_rows,
    )

    event_rows = []
    for trend in report["trends"]:
        for project in trend["comparison"]["additions"]:
            event_rows.append({
                "before": trend["before"], "after": trend["after"],
                "event": "addition", "identity": project.get("identity"),
                "name": project.get("name"),
            })
        for project in trend["comparison"]["observed_disappearances"]:
            event_rows.append({
                "before": trend["before"], "after": trend["after"],
                "event": "observed_disappearance", "identity": project.get("identity"),
                "name": project.get("name"),
            })
    outputs["events"] = write_csv(
        output_dir / "entries_disappearances.csv",
        ["before", "after", "event", "identity", "name"],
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
    return outputs


def build_report(
    paths: list[Path],
    data_centres_only: bool = True,
    overrides_path: Path = OVERRIDES_FILE,
) -> dict:
    overrides = load_overrides(overrides_path)
    snapshots = []
    loaded = []
    for path in paths:
        payload = load_snapshot(path, data_centres_only)
        loaded.append(payload)
        snapshots.append(
            snapshot_report(apply_overrides(payload, overrides), str(path))
        )

    trends = []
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
            "comparison": comparison,
        })

    source_updates = (
        override_source_updates(loaded[-1], overrides)
        if loaded else []
    )
    return {
        "scope": (
            "Data-centre projects only (technology 'Data Centre')"
            if data_centres_only else "All Renewmap projects"
        ),
        "geographic_grouping": (
            "Separate counts and known capacity are reported by state, region "
            "(AEMO sub-region), Renewmap REZ, AEMO REZ, LGA (Renewmap council_area), and postcode "
            "(not supplied by Renewmap). Missing and invalid values remain separate "
            "buckets; location values are not geocoded or inferred. Manual overrides "
            "are applied to snapshot summaries."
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
                for project in loaded[-1]["projects"]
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
        "latest_known_capacity_mw": report["snapshots"][-1]["known_capacity_mw"],
        "trend_pairs": len(report["trends"]),
        "manual_override_source_updates": report["manual_overrides"]["source_updates"],
        "outputs": {name: str(path) for name, path in outputs.items()},
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
