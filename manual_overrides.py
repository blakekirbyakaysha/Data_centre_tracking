"""Load and apply analyst-maintained project overrides."""

from __future__ import annotations

import csv
import json
import math
from datetime import date
from pathlib import Path

from renewmap_compare import IDENTIFIER_FIELDS


def parse_override_date(value: str) -> date:
    """Parse an ISO date (optionally with time) or a day-first D/MM/YYYY date.

    Excel in Australian locale re-saves ISO dates as D/MM/YYYY, so both are
    accepted. Slash dates are always read day-first.
    """
    text = value.strip()
    if "/" in text:
        parts = text.split("/")
        if len(parts) != 3 or not all(part.isdigit() for part in parts) or len(parts[2]) != 4:
            raise ValueError(f"invalid D/MM/YYYY date {value!r}")
        day, month, year = (int(part) for part in parts)
        return date(year, month, day)
    return date.fromisoformat(text[:10])


ROOT = Path(__file__).resolve().parent
OVERRIDES_FILE = ROOT / "data" / "manual_overrides.csv"
OVERRIDE_FIELDS = {
    "capacity_mw": "project_size_mw",
    "capacity_basis": "capacity_basis",
    "rez": "rez",
    "aemo_rez": "aemo_rez",
    "aemo_sub_region": "region",
    "state": "state",
    "council_area": "council_area",
    "network": "network",
    "commissioning_date": "commissioning_date",
    "da_submission_date": "da_submission_prj",
    "da_approval_date": "da_approval_prj",
    "maturity": "maturity",
    "segment": "segment",
}
CONTEXT_FIELDS = [
    "project_name",
    "project_status",
    "da_status",
    "existing_da_submission",
    "existing_da_approval",
    "existing_commissioning_date",
]
# Analyst evidence kept alongside the overrides; recorded, never applied to a project.
METADATA_FIELDS = ("basis_confidence", "basis_evidence")
CSV_FIELDS = ["project_id", *CONTEXT_FIELDS, *OVERRIDE_FIELDS, "notes", *METADATA_FIELDS]
SOURCE_VALUE_FIELDS = {
    "capacity_mw": (
        "project_size_mw",
        "capacity_mw",
        "capacityMW",
        "capacity",
        "megawatts",
        "mw",
    ),
    "capacity_basis": (),
    "rez": ("rez",),
    "aemo_rez": ("aemo_rez", "aemo_rez_2026_prj", "aemo_rez_2024_prj"),
    "aemo_sub_region": ("region", "aemo_sub_region_prj"),
    "state": ("state",),
    "council_area": ("council_area",),
    "network": ("network",),
    "commissioning_date": (
        "commissioning_date",
        "operation_date",
        "completion_date",
        "expected_commissioning_date",
        "expected_operation_date",
    ),
    "da_submission_date": ("da_submission_prj",),
    "da_approval_date": ("da_approval_prj",),
    "maturity": ("maturity",),
    "segment": (),
}
# Development-maturity ratings; each maps to a scenario probability
# (``maturity_probability`` in the assumptions file).
MATURITY_VALUES = ("advanced", "progressing", "early", "stalled")
# Market segments; each can carry its own ramp-up (``ramp_up_by_segment`` in the
# assumptions file). Oxford Economics labels: Hyperscaler, Co-locator and
# Edge/Telco/Enterprise/Other.
SEGMENT_VALUES = ("hyperscale", "colocation", "enterprise")
CAPACITY_BASIS_VALUES = {
    "it load": "IT load",
    "facility load": "Facility load",
}


def normalize_capacity_basis(value) -> str | None:
    """Return a canonical load-basis label, or None when it is unrecognised."""
    normalized = _text(value).casefold().replace("_", " ").replace("-", " ")
    return CAPACITY_BASIS_VALUES.get(" ".join(normalized.split()))


# Segment rule for capacity with no recorded basis: in the analyst-classified
# projects, operating sites under this size are almost all quoted as IT load.
INFERRED_IT_LOAD_LABEL = "IT load (inferred)"
INFERRED_IT_LOAD_MAX_MW = 20.0


def _reported_capacity_mw(project: dict) -> float | None:
    for field in ("project_size_mw", "capacity_mw", "capacityMW", "capacity",
                  "megawatts", "mw"):
        value = project.get(field)
        if value is None or isinstance(value, bool):
            continue
        try:
            number = float(str(value).strip().replace(",", "").removesuffix("MW").strip())
        except ValueError:
            continue
        if math.isfinite(number) and number >= 0:
            return number
    return None


def project_capacity_basis(project: dict) -> str:
    """Classify the reported MW basis; infer it only for small operating sites."""
    registered_basis = normalize_capacity_basis(project.get("capacity_basis"))
    if registered_basis:
        return registered_basis
    for field in ("it_load_mw", "it_capacity_mw", "data_centre_it_load_mw",
                  "it_load_kw", "it_capacity_kw"):
        if field in project and project[field] is not None:
            return "IT load"
    status = _text(project.get("project_status") or project.get("status"))
    capacity = _reported_capacity_mw(project)
    if (status.casefold() == "operating" and capacity is not None
            and capacity < INFERRED_IT_LOAD_MAX_MW):
        return INFERRED_IT_LOAD_LABEL
    return "Unclassified"


def nested_field(project: dict, field_key: str):
    entries = project.get("fields")
    if isinstance(entries, list):
        for entry in entries:
            if isinstance(entry, dict) and entry.get("field_key") == field_key:
                return entry.get("value")
    return None


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        values = [str(item).strip() for item in value if item is not None and str(item).strip()]
        return "; ".join(values)
    if isinstance(value, dict):
        return ""
    text = str(value).strip()
    return text if text else ""


def _missing_capacity(project: dict) -> bool:
    for field in ("it_load_mw", "it_capacity_mw", "data_centre_it_load_mw",
                  "it_load_kw", "it_capacity_kw", "capacity_kw", "megawatts_kw",
                  "project_size_mw", "capacity_mw", "capacityMW", "capacity",
                  "megawatts", "mw"):
        if field not in project:
            continue
        value = project[field]
        if value is None or isinstance(value, bool):
            continue
        try:
            if isinstance(value, str):
                text = value.strip().replace(",", "")
                if text.lower().endswith("mw"):
                    text = text[:-2].strip()
                elif text.lower().endswith("kw"):
                    text = text[:-2].strip()
                    number = float(text) / 1000.0
                    if math.isfinite(number) and number >= 0:
                        return False
                    continue
                number = float(text)
            elif isinstance(value, (int, float)):
                number = float(value)
            else:
                continue
        except ValueError:
            continue
        if math.isfinite(number) and number >= 0:
            return False
    return True


def _missing_forecast_timing(project: dict) -> bool:
    from renewmap_forecast import (
        DEFAULT_ASSUMPTIONS,
        parse_commissioning_date,
        status_timing,
        first_value,
        STATUS_FIELDS,
    )

    commissioning, _ = parse_commissioning_date(project)
    if commissioning is not None:
        return False
    status = first_value(project, STATUS_FIELDS)
    if _text(status).casefold() == "operating":
        return True
    _, fallback_state = status_timing(
        project,
        DEFAULT_ASSUMPTIONS["scenarios"]["medium"],
        2026,
    )
    return fallback_state in ("missing", "invalid")


def needs_manual_override(project: dict) -> bool:
    """Whether a project should be listed for analyst review."""
    if not isinstance(project, dict):
        return False

    network = _text(project.get("network"))
    if network and network.casefold() != "nem":
        return False  # demand forecasting covers NEM-connected projects only

    if _missing_capacity(project):
        return True
    if project_capacity_basis(project) == "Unclassified":
        return True
    if _missing_forecast_timing(project):
        return True

    if _text(project.get("da_status")).casefold() == "approved":
        if not _text(nested_field(project, "da_approval_prj")):
            return True

    from renewmap_report import INVALID, MISSING, location_value, status_value

    if status_value(project) in (MISSING, INVALID):
        return True
    if not _text(project.get("da_status")) or not _text(project.get("network")):
        return True
    for field in ("state", "region", "lga"):
        if location_value(project, field) in (MISSING, INVALID):
            return True

    return False


def prepopulated_rows(payload: dict) -> list[dict[str, str]]:
    """Build review rows for data-centre projects with missing critical values."""
    if not isinstance(payload, dict) or not isinstance(payload.get("projects"), list):
        raise ValueError("payload does not contain a projects list")

    rows = []
    for project in payload["projects"]:
        if not isinstance(project, dict):
            continue
        technology = _text(project.get("technology"))
        if technology.casefold() != "data centre":
            continue

        project_id = next(
            (
                _text(project[field])
                for field in IDENTIFIER_FIELDS
                if _text(project.get(field))
            ),
            "",
        )
        if not project_id or not needs_manual_override(project):
            continue

        rows.append({
            "project_id": project_id,
            "project_name": _text(project.get("project_name")),
            "project_status": _text(project.get("project_status")),
            "da_status": _text(project.get("da_status")),
            "existing_da_submission": _text(nested_field(project, "da_submission_prj")),
            "existing_da_approval": _text(nested_field(project, "da_approval_prj")),
            "existing_commissioning_date": _existing_commissioning_date(project),
            "capacity_mw": "",
            "capacity_basis": "",
            "rez": "",
            "aemo_rez": "",
            "aemo_sub_region": "",
            "state": "",
            "council_area": "",
            "network": "",
            "commissioning_date": "",
            "da_submission_date": "",
            "da_approval_date": "",
            "maturity": "",
            "segment": "",
            "notes": "",
        })
    return sorted(rows, key=lambda row: (row["project_name"].casefold(), row["project_id"]))


def _existing_commissioning_date(project: dict) -> str:
    from renewmap_forecast import parse_commissioning_date

    commissioning, _ = parse_commissioning_date(project)
    return commissioning.isoformat() if commissioning else ""


def write_prepopulated_overrides(
    payload: dict,
    path: Path = OVERRIDES_FILE,
) -> Path:
    """Write review rows while retaining existing analyst-entered values."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    generated = {
        row["project_id"]: row
        for row in prepopulated_rows(payload)
    }
    if path.exists():
        load_overrides(path)
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            for existing in csv.DictReader(handle):
                project_id = (existing.get("project_id") or "").strip()
                if not project_id:
                    continue
                retained = {
                    field: (existing.get(field) or "").strip()
                    for field in (*OVERRIDE_FIELDS, "notes", *METADATA_FIELDS)
                }
                if not any(retained.values()):
                    continue
                row = generated.setdefault(project_id, {
                    field: (existing.get(field) or "").strip()
                    for field in CSV_FIELDS
                })
                for field, value in retained.items():
                    if value:
                        row[field] = value
    rows = sorted(
        generated.values(),
        key=lambda row: (row["project_name"].casefold(), row["project_id"]),
    )
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)
    return path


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
                elif field in ("da_submission_date", "da_approval_date", "commissioning_date"):
                    try:
                        parsed = parse_override_date(value)
                    except ValueError as exc:
                        raise ValueError(
                            f"{path}:{line_number} {field} must be a YYYY-MM-DD "
                            "or D/MM/YYYY date"
                        ) from exc
                    project_overrides[OVERRIDE_FIELDS[field]] = parsed.isoformat()
                elif field == "capacity_basis":
                    normalized = normalize_capacity_basis(value)
                    if normalized is None:
                        choices = ", ".join(CAPACITY_BASIS_VALUES.values())
                        raise ValueError(
                            f"{path}:{line_number} capacity_basis must be one of: {choices}"
                        )
                    project_overrides[OVERRIDE_FIELDS[field]] = normalized
                elif field == "maturity":
                    normalized = value.casefold()
                    if normalized not in MATURITY_VALUES:
                        raise ValueError(
                            f"{path}:{line_number} maturity must be one of: "
                            + ", ".join(MATURITY_VALUES)
                        )
                    project_overrides[OVERRIDE_FIELDS[field]] = normalized
                elif field == "segment":
                    normalized = value.casefold()
                    if normalized not in SEGMENT_VALUES:
                        raise ValueError(
                            f"{path}:{line_number} segment must be one of: "
                            + ", ".join(SEGMENT_VALUES)
                        )
                    project_overrides[OVERRIDE_FIELDS[field]] = normalized
                else:
                    project_overrides[OVERRIDE_FIELDS[field]] = value
            if project_overrides:
                overrides[project_id] = project_overrides
    return overrides


def _normalized_comparison_value(field: str, value):
    text = _text(value)
    if not text:
        return None
    if field == "capacity_mw":
        normalized = text
        if normalized.lower().endswith("mw"):
            normalized = normalized[:-2].strip()
        try:
            number = float(normalized.replace(",", ""))
        except ValueError:
            return None
        return number if math.isfinite(number) and number >= 0 else None
    if field in ("commissioning_date", "da_submission_date", "da_approval_date"):
        try:
            return parse_override_date(text).isoformat()
        except ValueError:
            return None
    return text.casefold()


def _source_value(project: dict, override_field: str):
    for source_field in SOURCE_VALUE_FIELDS[override_field]:
        value = project.get(source_field)
        if value is None:
            value = nested_field(project, source_field)
        if override_field == "commissioning_date" and isinstance(value, dict):
            year = value.get("year")
            month = value.get("month", 1)
            if (
                isinstance(year, int)
                and not isinstance(year, bool)
                and isinstance(month, int)
                and not isinstance(month, bool)
            ):
                try:
                    value = date(year, month, 1).isoformat()
                except ValueError:
                    pass
        if _normalized_comparison_value(override_field, value) is not None:
            return value, (
                f"fields.{source_field}"
                if nested_field(project, source_field) is not None
                and project.get(source_field) is None
                else source_field
            )
    if override_field == "commissioning_date":
        year = project.get("commissioning_year")
        month = project.get("commissioning_month", 1)
        if isinstance(year, int) and not isinstance(year, bool) and isinstance(month, int):
            try:
                return date(year, month, 1).isoformat(), "commissioning_year"
            except ValueError:
                pass
    return None, None


def override_source_updates(payload: dict, overrides: dict[str, dict]) -> list[dict]:
    """Find non-empty manual overrides whose raw Renewmap source is now populated."""
    if not isinstance(payload, dict) or not isinstance(payload.get("projects"), list):
        raise ValueError("payload does not contain a projects list")

    updates = []
    for project in payload["projects"]:
        if not isinstance(project, dict):
            continue
        project_id = next(
            (
                _text(project.get(field))
                for field in IDENTIFIER_FIELDS
                if _text(project.get(field))
            ),
            "",
        )
        project_overrides = overrides.get(project_id)
        if not project_overrides:
            continue

        for override_field in OVERRIDE_FIELDS:
            target_field = OVERRIDE_FIELDS[override_field]
            if target_field not in project_overrides:
                continue
            source_value, source_field = _source_value(project, override_field)
            source_normalized = _normalized_comparison_value(
                override_field, source_value
            )
            if source_normalized is None:
                continue
            manual_value = project_overrides[target_field]
            manual_normalized = _normalized_comparison_value(
                override_field, manual_value
            )
            updates.append({
                "project_id": project_id,
                "project_name": _text(project.get("project_name") or project.get("name")),
                "field": override_field,
                "manual_value": _text(manual_value),
                "renewmap_field": source_field,
                "renewmap_value": _text(source_value),
                "values_match": manual_normalized == source_normalized,
                "recommended_action": (
                    "clear_override"
                    if manual_normalized == source_normalized
                    else "review_difference"
                ),
            })
    return sorted(
        updates,
        key=lambda row: (
            row["project_name"].casefold(),
            row["project_id"],
            row["field"],
        ),
    )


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
            values = overrides[project_id]
            updated = {**project}
            fields = list(project.get("fields", [])) if isinstance(project.get("fields"), list) else []
            for field, value in values.items():
                if field in ("da_submission_prj", "da_approval_prj"):
                    updated[field] = value
                    replaced = False
                    nested_fields = []
                    for entry in fields:
                        if isinstance(entry, dict) and entry.get("field_key") == field:
                            nested_fields.append({**entry, "value": value})
                            replaced = True
                        else:
                            nested_fields.append(entry)
                    if not replaced:
                        nested_fields.append({"field_key": field, "field_name": field, "value": value})
                    fields = nested_fields
                else:
                    updated[field] = value
            if fields:
                updated["fields"] = fields
            projects.append(updated)
        else:
            projects.append(project)
    return {**payload, "projects": projects}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Prepopulate or validate the manual override CSV"
    )
    parser.add_argument(
        "payload",
        nargs="?",
        default=ROOT / "data" / "renewmap_projects.json",
        help="Renewmap JSON payload used to identify projects needing review",
    )
    parser.add_argument(
        "--output",
        default=OVERRIDES_FILE,
        help="Output override CSV path",
    )
    args = parser.parse_args()
    payload_path = Path(args.payload)
    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    written = write_prepopulated_overrides(payload, Path(args.output))
    rows = prepopulated_rows(payload)
    print(f"Wrote {len(rows)} project rows to {written}")


PHASES_FILE = ROOT / "data" / "capacity_phases.csv"
PHASE_COLUMNS = [
    "project_id",
    "project_name",
    "phase",
    "capacity_mw",
    "first_operation_date",
    "status",
    "confidence",
    "source",
    "notes",
]
PHASE_STATUSES = ("built", "under construction", "planned")


def load_capacity_phases(path: Path = PHASES_FILE) -> dict[str, list[dict]]:
    """Load project build phases keyed by project_id.

    Each row is one phase of a project's recorded capacity, in the same load
    basis (IT or facility) as the project. ``first_operation_date`` accepts
    YYYY-MM-DD or D/MM/YYYY. ``status`` is built, under construction or
    planned; when blank it is built if a date is given, otherwise planned.
    Built phases need a date. Optional ``maturity`` (planned phases only)
    replaces the project's maturity rating for that phase, e.g. an expansion
    not yet lodged on a campus whose main DA is approved. A missing file
    means no phases.
    """
    path = Path(path)
    if not path.exists():
        return {}
    phases: dict[str, list[dict]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = {"project_id", "capacity_mw"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: missing columns: {', '.join(sorted(missing))}")
        for line_number, row in enumerate(reader, start=2):
            values = {key: (value or "").strip() for key, value in row.items() if key}
            project_id = values.get("project_id", "")
            if not project_id:
                if any(values.values()):
                    raise ValueError(f"{path}:{line_number} has phase values but no project_id")
                continue
            text = values.get("capacity_mw", "")
            if text.lower().endswith("mw"):
                text = text[:-2].strip()
            try:
                capacity = float(text.replace(",", ""))
            except ValueError as exc:
                raise ValueError(f"{path}:{line_number} has invalid capacity_mw {values.get('capacity_mw')!r}") from exc
            if not math.isfinite(capacity) or capacity < 0:
                raise ValueError(f"{path}:{line_number} capacity_mw must be finite and non-negative")
            first_operation = None
            if values.get("first_operation_date"):
                try:
                    first_operation = parse_override_date(values["first_operation_date"])
                except ValueError as exc:
                    raise ValueError(
                        f"{path}:{line_number} first_operation_date must be a "
                        "YYYY-MM-DD or D/MM/YYYY date"
                    ) from exc
            status = values.get("status", "").casefold()
            if not status:
                status = "built" if first_operation else "planned"
            if status not in PHASE_STATUSES:
                raise ValueError(
                    f"{path}:{line_number} status must be one of: {', '.join(PHASE_STATUSES)}"
                )
            if status == "built" and first_operation is None:
                raise ValueError(f"{path}:{line_number} built phase needs a first_operation_date")
            maturity = values.get("maturity", "").casefold() or None
            if maturity is not None and maturity not in MATURITY_VALUES:
                raise ValueError(
                    f"{path}:{line_number} maturity must be one of: {', '.join(MATURITY_VALUES)}"
                )
            if maturity is not None and status != "planned":
                raise ValueError(f"{path}:{line_number} maturity applies to planned phases only")
            phases.setdefault(project_id, []).append({
                "maturity": maturity,
                "phase": values.get("phase") or str(len(phases.get(project_id, [])) + 1),
                "capacity_mw": capacity,
                "first_operation_date": first_operation,
                "status": status,
                "confidence": values.get("confidence", ""),
                "source": values.get("source", ""),
            })
    return phases
