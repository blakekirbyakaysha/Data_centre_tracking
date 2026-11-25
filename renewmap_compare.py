"""Compare two raw Renewmap snapshot payloads."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent
SNAPSHOT_DIR = ROOT / "data" / "renewmap" / "snapshots"
COMPARISON_DIR = ROOT / "data" / "renewmap" / "comparisons"

IDENTIFIER_FIELDS = (
    "id",
    "project_id",
    "renewmap_id",
    "uuid",
    "_id",
)
STATUS_FIELDS = (
    "status",
    "lifecycle_status",
    "project_status",
    "phase",
    "stage",
)
CAPACITY_FIELDS = (
    "project_size_mw",
    "capacity_mw",
    "capacityMW",
    "capacity",
    "megawatts",
    "mw",
)
DATE_FIELDS = (
    "start_date",
    "announced_date",
    "commissioning_date",
    "operation_date",
    "completion_date",
)
LOCATION_FIELDS = (
    "state",
    "region",
    "location",
    "lga",
    "council_area",
    "network",
    "rez",
    "postcode",
    "latitude",
    "longitude",
    "point",
)
# Dated milestones that live in the nested per-project "fields" list.
NESTED_DATE_KEYS = (
    "aemo_announced_prj",
    "da_submission_prj",
    "da_approval_prj",
    "da_last_modified_prj",
    "epbc_referral_received_prj",
)
NAME_FIELDS = ("project_name", "name", "title")
DATA_CENTRE_TECHNOLOGY = "data centre"

CANCELLATION_TERMS = (
    "cancel",
    "withdraw",
    "abandon",
)


def is_data_centre(project) -> bool:
    """Renewmap covers all energy projects; data centres have technology 'Data Centre'."""
    if not isinstance(project, dict):
        return False
    technology = project.get("technology")
    return isinstance(technology, str) and technology.strip().casefold() == DATA_CENTRE_TECHNOLOGY


def filter_data_centres(payload: dict) -> dict:
    return {**payload, "projects": [p for p in payload["projects"] if is_data_centre(p)]}


def load_snapshot(path: Path, data_centres_only: bool = True) -> dict:
    """Load a raw snapshot; by default keep only data-centre projects."""
    path = Path(path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("projects"), list):
        raise ValueError(f"{path} does not contain a projects list")
    return filter_data_centres(payload) if data_centres_only else payload


def nested_field(project: dict, field_key: str):
    """Value of an entry in the project's nested 'fields' list, or None."""
    entries = project.get("fields")
    if isinstance(entries, list):
        for entry in entries:
            if isinstance(entry, dict) and entry.get("field_key") == field_key:
                return entry.get("value")
    return None


def first_value(project: dict, field_names: Iterable[str]):
    for field_name in field_names:
        value = project.get(field_name)
        if value is not None and not (
            isinstance(value, str) and not value.strip()
        ):
            return value
    return None


def stable_identity(project: dict) -> tuple[str | None, str | None, str | None]:
    for field_name in IDENTIFIER_FIELDS:
        value = project.get(field_name)
        if value is not None and str(value).strip():
            return f"{field_name}:{str(value).strip()}", field_name, str(value).strip()
    return None, None, None


def normalize_status(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def status_key(value) -> str | None:
    status = normalize_status(value)
    return status.casefold().replace("-", " ").replace("_", " ") if status else None


def flatten(project: dict, prefix: str = "") -> dict:
    flattened = {}
    for key in sorted(project):
        value = project[key]
        field = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            flattened.update(flatten(value, field))
        elif key == "fields" and isinstance(value, list) and all(
            isinstance(item, dict) and "field_key" in item for item in value
        ):
            for item in value:
                flattened[f"{field}.{item['field_key']}"] = json.dumps(
                    item.get("value"), sort_keys=True, ensure_ascii=False
                )
        elif isinstance(value, list):
            flattened[field] = json.dumps(value, sort_keys=True, ensure_ascii=False)
        else:
            flattened[field] = value
    return flattened


def field_value(project: dict, field_names: tuple[str, ...]):
    value = first_value(project, field_names)
    if isinstance(value, dict):
        return {
            key: value[key]
            for key in sorted(value)
            if key in LOCATION_FIELDS or key.lower() in LOCATION_FIELDS
        }
    return value


def project_summary(project: dict) -> dict:
    identity, identity_field, identity_value = stable_identity(project)
    return {
        "identity": identity,
        "identity_field": identity_field,
        "identity_value": identity_value,
        "name": first_value(project, NAME_FIELDS),
        "status": normalize_status(first_value(project, STATUS_FIELDS)),
        "capacity": field_value(project, CAPACITY_FIELDS),
        "dates": {
            **{field: project[field] for field in DATE_FIELDS if field in project},
            **{key: nested_field(project, key) for key in NESTED_DATE_KEYS
               if nested_field(project, key) is not None},
        },
        "location": field_value(project, LOCATION_FIELDS),
    }


def changed_fields(before: dict, after: dict) -> list[dict]:
    old = flatten(before)
    new = flatten(after)
    changes = []
    for field in sorted(set(old) | set(new)):
        old_value = old.get(field)
        new_value = new.get(field)
        if field not in old:
            old_value = None
        if field not in new:
            new_value = None
        if old_value != new_value:
            changes.append({"field": field, "old": old_value, "new": new_value})
    return changes


def compare_projects(before_payload: dict, after_payload: dict,
                     before_name: str, after_name: str) -> dict:
    before_projects = before_payload["projects"]
    after_projects = after_payload["projects"]

    before_reliable = {}
    after_reliable = {}
    before_ambiguous = []
    after_ambiguous = []
    before_unidentified = []
    after_unidentified = []

    for project in before_projects:
        if not isinstance(project, dict):
            continue
        identity, _, _ = stable_identity(project)
        if identity is None:
            before_unidentified.append(project_summary(project))
        elif identity in before_reliable:
            before_ambiguous.append(identity)
        else:
            before_reliable[identity] = project

    for project in after_projects:
        if not isinstance(project, dict):
            continue
        identity, _, _ = stable_identity(project)
        if identity is None:
            after_unidentified.append(project_summary(project))
        elif identity in after_reliable:
            after_ambiguous.append(identity)
        else:
            after_reliable[identity] = project

    ambiguous = sorted(set(before_ambiguous) | set(after_ambiguous))
    for identity in ambiguous:
        before_reliable.pop(identity, None)
        after_reliable.pop(identity, None)

    additions = []
    removals = []
    status_transitions = []
    field_changes = []

    for identity in sorted(set(after_reliable) - set(before_reliable)):
        additions.append(project_summary(after_reliable[identity]))

    for identity in sorted(set(before_reliable) - set(after_reliable)):
        removals.append(project_summary(before_reliable[identity]))

    for identity in sorted(set(before_reliable) & set(after_reliable)):
        before = before_reliable[identity]
        after = after_reliable[identity]
        old_status = normalize_status(first_value(before, STATUS_FIELDS))
        new_status = normalize_status(first_value(after, STATUS_FIELDS))
        if old_status != new_status:
            old_key = status_key(old_status)
            new_key = status_key(new_status)
            confirmed_cancellation = bool(
                new_key and any(term in new_key for term in CANCELLATION_TERMS)
            )
            status_transitions.append({
                **project_summary(after),
                "old_status": old_status,
                "new_status": new_status,
                "confirmed_cancellation": confirmed_cancellation,
            })
        differences = changed_fields(before, after)
        if differences:
            field_changes.append({
                "project": project_summary(after),
                "changes": differences,
            })

    return {
        "comparison": {
            "before": before_name,
            "after": after_name,
        },
        "identity": {
            "rule": "First matching non-empty stable identifier in: "
                    + ", ".join(IDENTIFIER_FIELDS),
            "missing_or_ambiguous_not_matched": True,
        },
        "totals": {
            "before_projects": len(before_projects),
            "after_projects": len(after_projects),
            "additions": len(additions),
            "observed_disappearances": len(removals),
            "status_transitions": len(status_transitions),
            "projects_with_field_changes": len(field_changes),
            "unidentified_before": len(before_unidentified),
            "unidentified_after": len(after_unidentified),
            "ambiguous_identifier_values": len(ambiguous),
        },
        "additions": additions,
        "observed_disappearances": removals,
        "confirmed_cancellations": [
            item for item in status_transitions if item["confirmed_cancellation"]
        ],
        "status_transitions": status_transitions,
        "field_changes": field_changes,
        "unidentified_before": before_unidentified,
        "unidentified_after": after_unidentified,
        "ambiguous_identifier_values": ambiguous,
        "interpretation": (
            "A project absent from the later snapshot is an observed disappearance "
            "only. Cancellation is inferred only from an observed status transition "
            "into an explicit cancellation-like status."
        ),
    }


def save_comparison(comparison: dict, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(comparison, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    tmp.replace(path)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare two dated Renewmap snapshot JSON files."
    )
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument(
        "--all-projects", action="store_true",
        help="Include every Renewmap project, not just technology 'Data Centre'",
    )
    parser.add_argument(
        "--output",
        help="Output JSON path (default: data/renewmap/comparisons/<before>-<after>.json)",
    )
    args = parser.parse_args()

    before_path = Path(args.before)
    after_path = Path(args.after)
    comparison = compare_projects(
        load_snapshot(before_path, not args.all_projects),
        load_snapshot(after_path, not args.all_projects),
        str(before_path),
        str(after_path),
    )
    if args.output:
        output_path = Path(args.output)
    else:
        before_name = before_path.stem
        after_name = after_path.stem
        output_path = COMPARISON_DIR / f"{before_name}_to_{after_name}.json"
    save_comparison(comparison, output_path)
    print(json.dumps(comparison["totals"], indent=2))
    print(f"Saved comparison: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
