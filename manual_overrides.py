"""Load and apply analyst-maintained project overrides."""

from __future__ import annotations

import csv
import math
from pathlib import Path

from renewmap_compare import IDENTIFIER_FIELDS


ROOT = Path(__file__).resolve().parent
OVERRIDES_FILE = ROOT / "data" / "manual_overrides.csv"
OVERRIDE_FIELDS = {
    "capacity_mw": "project_size_mw",
    "rez": "rez",
    "aemo_rez": "aemo_rez",
    "aemo_sub_region": "region",
    "state": "state",
    "council_area": "council_area",
    "network": "network",
    "commissioning_date": "commissioning_date",
}
CSV_FIELDS = ["project_id", *OVERRIDE_FIELDS, "notes"]


def load_overrides(path: Path = OVERRIDES_FILE) -> dict[str, dict]:
    """Read non-empty cells as overrides; blank cells leave source values intact."""
    path = Path(path)
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path} is missing the CSV header")
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError(f"{path} contains duplicate column names")
        unknown = set(reader.fieldnames) - set(CSV_FIELDS)
        missing = {"project_id"} - set(reader.fieldnames)
        if unknown or missing:
            details = []
            if missing:
                details.append(f"missing required columns: {', '.join(sorted(missing))}")
            if unknown:
                details.append(f"unknown columns: {', '.join(sorted(unknown))}")
            raise ValueError(f"{path}: {'; '.join(details)}")

        overrides = {}
        seen_project_ids = set()
        for line_number, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(f"{path}:{line_number} has more values than the CSV header")
            project_id = (row.get("project_id") or "").strip()
            values = {
                field: (row.get(field) or "").strip()
                for field in OVERRIDE_FIELDS
            }
            if not project_id:
                if any(values.values()):
                    raise ValueError(f"{path}:{line_number} has override values but no project_id")
                continue
            if project_id in seen_project_ids:
                raise ValueError(f"{path}:{line_number} duplicates project_id {project_id!r}")
            seen_project_ids.add(project_id)

            project_overrides = {}
            for field, value in values.items():
                if not value:
                    continue
                if field == "capacity_mw":
                    normalized = value.strip()
                    if normalized.lower().endswith("mw"):
                        normalized = normalized[:-2].strip()
                    try:
                        number = float(normalized.replace(",", ""))
                    except ValueError as exc:
                        raise ValueError(
                            f"{path}:{line_number} has invalid capacity_mw {value!r}"
                        ) from exc
                    if not math.isfinite(number) or number < 0:
                        raise ValueError(
                            f"{path}:{line_number} capacity_mw must be finite and non-negative"
                        )
                    project_overrides[OVERRIDE_FIELDS[field]] = number
                else:
                    project_overrides[OVERRIDE_FIELDS[field]] = value
            if project_overrides:
                overrides[project_id] = project_overrides
    return overrides


def apply_overrides(payload: dict, overrides: dict[str, dict]) -> dict:
    """Return a shallow payload copy with matching project records overridden."""
    if not isinstance(payload, dict) or not isinstance(payload.get("projects"), list):
        raise ValueError("payload does not contain a projects list")
    projects = []
    for project in payload["projects"]:
        if not isinstance(project, dict):
            projects.append(project)
            continue
        project_id = next(
            (
                str(project[field]).strip()
                for field in IDENTIFIER_FIELDS
                if project.get(field) is not None and str(project[field]).strip()
            ),
            None,
        )
        if project_id in overrides:
            projects.append({**project, **overrides[project_id]})
        else:
            projects.append(project)
    return {**payload, "projects": projects}
