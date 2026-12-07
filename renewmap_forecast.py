"""Separate scenario-based electricity-demand forecasts for Renewmap projects."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterable

from renewmap_compare import (
    CAPACITY_FIELDS,
    DATE_FIELDS,
    IDENTIFIER_FIELDS,
    NAME_FIELDS,
    STATUS_FIELDS,
    load_snapshot,
)
from manual_overrides import (
    OVERRIDES_FILE,
    PHASES_FILE,
    SEGMENT_VALUES,
    parse_override_date,
    apply_overrides,
    load_capacity_phases,
    load_overrides,
    project_capacity_basis,
)


ROOT = Path(__file__).resolve().parent
ASSUMPTIONS_FILE = ROOT / "data" / "assumptions.json"
FORECAST_DIR = ROOT / "outputs" / "forecast"
HOURS_PER_YEAR = 8760.0

# Minimal built-in scenarios used as a fixture by the tests and by the manual
# override review check (which only asks whether a status has a timing rule).
# They are NOT the model's assumptions and are deliberately not kept in step
# with them: the live values are in data/assumptions.json.
DEFAULT_ASSUMPTIONS = {
    "version": 1,
    "units": {
        "capacity": "MW",
        "annual_demand": "MWh/year",
        "peak_or_average_demand": "MW",
        "pue": "ratio; total facility demand / IT electrical demand",
        "utilization": "fraction of nameplate or average load",
        "probability": "fraction",
        "status_timing_years": "years after the as-of date (snapshot date by default); 'operating' = already running and fully ramped; null = excluded",
        "year": "Australian financial year ending 30 June (FY2026 = 1 July 2025 to 30 June 2026)",
    },
    "notes": (
        "Facility load = IT load x PUE (IT plus cooling and supporting systems). "
        "Registered IT-load capacity is converted to facility demand using PUE; "
        "registered facility-load capacity is already facility demand and is not "
        "uplifted again. Capacity with no recorded basis is treated as facility "
        "load and flagged for review. Renewmap has no commissioning date for data "
        "centres, so ramp start comes from, in order: an explicit commissioning "
        "date (manual override), else the later of the status_timing_years "
        "assumption and the DA-derived earliest date (DA approval date, or DA "
        "submission date + da_approval_years, plus build_years). DA dates only "
        "delay a project, never bring it forward. These are planning "
        "assumptions, not observed Renewmap facts."
    ),
    "scenarios": {
        "low": {
            "da_approval_years": 2.0,
            "build_years": 3,
            "utilization": 0.70,
            "pue": 1.50,
            "project_probability": 0.50,
            "ramp_up": [0.25, 0.50, 0.75, 1.00],
            "status_probability": {"Operating": 1.0, "Commissioning": 1.0, "Construction": 0.90},
            "status_timing_years": {"Operating": "operating", "Commissioning": 0, "Construction": 2, "Development": 5, "Abandoned": None, "Decommissioned": None},
        },
        "medium": {
            "da_approval_years": 1.5,
            "build_years": 2,
            "utilization": 0.75,
            "pue": 1.35,
            "project_probability": 0.75,
            "ramp_up": [0.50, 0.75, 1.00],
            "status_probability": {"Operating": 1.0, "Commissioning": 1.0, "Construction": 0.95},
            "status_timing_years": {"Operating": "operating", "Commissioning": 0, "Construction": 1, "Development": 3, "Abandoned": None, "Decommissioned": None},
        },
        "high": {
            "da_approval_years": 1.0,
            "build_years": 1,
            "utilization": 0.85,
            "pue": 1.25,
            "project_probability": 1.00,
            "ramp_up": [0.75, 1.00],
            "status_probability": {"Operating": 1.0, "Commissioning": 1.0, "Construction": 1.0},
            "status_timing_years": {"Operating": "operating", "Commissioning": 0, "Construction": 1, "Development": 2, "Abandoned": None, "Decommissioned": None},
        },
    },
}


def ensure_assumptions_file(path: Path = ASSUMPTIONS_FILE) -> Path:
    """Return the assumptions path, failing loudly if it is missing.

    A missing file used to be recreated from DEFAULT_ASSUMPTIONS, which would
    silently run the forecast on out-of-date fixture values.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"Assumptions file not found: {path}. Restore it from git "
            "(data/assumptions.json) or pass --assumptions."
        )
    return path


def load_assumptions(path: Path = ASSUMPTIONS_FILE) -> dict:
    path = ensure_assumptions_file(path)
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("scenarios"), dict):
        raise ValueError(f"{path} does not contain a scenarios object")
    return payload


def first_value(project: dict, field_names: Iterable[str]):
    for field_name in field_names:
        if field_name in project:
            return project[field_name]
    return None


def nested_field_value(project: dict, field_name: str):
    entries = project.get("fields")
    if not isinstance(entries, list):
        return None
    for entry in entries:
        if isinstance(entry, dict) and entry.get("field_key") == field_name:
            return entry.get("value")
    return None


def stable_identity(project: dict) -> str | None:
    for field_name in IDENTIFIER_FIELDS:
        value = project.get(field_name)
        if value is not None and str(value).strip():
            return f"{field_name}:{str(value).strip()}"
    return None


def parse_capacity(project: dict) -> tuple[float | None, str]:
    explicit_fields = ("it_load_mw", "it_capacity_mw", "data_centre_it_load_mw")
    for field_name in explicit_fields:
        if field_name not in project:
            continue
        value = project[field_name]
        number = numeric_mw(value)
        if number is not None:
            return number, "known_it_load"
        return None, "invalid"
    for field_name in ("it_load_kw", "it_capacity_kw"):
        if field_name not in project:
            continue
        number = numeric_kw(project[field_name])
        if number is not None:
            return number / 1000.0, "known_it_load"
        return None, "invalid"
    for field_name in ("capacity_kw", "megawatts_kw"):
        if field_name not in project:
            continue
        number = numeric_kw(project[field_name])
        if number is not None:
            return number / 1000.0, _capacity_state(project)
        return None, "invalid"

    for field_name in CAPACITY_FIELDS:
        if field_name not in project:
            continue
        value = project[field_name]
        if value is None:
            continue
        number = numeric_mw(value)
        if number is not None:
            return number, _capacity_state(project)
        return None, "invalid"
    return None, "missing"


def _capacity_state(project: dict) -> str:
    basis = project_capacity_basis(project)
    if basis in ("IT load", "IT load (inferred)"):
        return "known_it_load"
    if basis == "Facility load":
        return "known_facility"
    return "known_unclassified"


def numeric_mw(value) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        text = value.strip().replace(",", "")
        if text.lower().endswith("mw"):
            text = text[:-2].strip()
        try:
            number = float(text)
        except ValueError:
            return None
    else:
        return None
    if not math.isfinite(number) or number < 0:
        return None
    return number


def numeric_kw(value) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        text = value.strip().replace(",", "")
        if text.lower().endswith("kw"):
            text = text[:-2].strip()
        try:
            number = float(text)
        except ValueError:
            return None
    else:
        return None
    if not math.isfinite(number) or number < 0:
        return None
    return number


def parse_commissioning_date(project: dict) -> tuple[date | None, str]:
    for field_name in (
        "commissioning_date",
        "operation_date",
        "completion_date",
        "expected_commissioning_date",
        "expected_operation_date",
    ):
        if field_name not in project:
            continue
        value = project[field_name]
        if value is None:
            continue
        if isinstance(value, str):
            text = value.strip()
            if not text:
                continue
            try:
                parsed = date.fromisoformat(text[:10])
            except ValueError:
                return None, "invalid"
            return parsed, "known"
        if isinstance(value, dict):
            year = value.get("year")
            month = value.get("month", 1)
            if isinstance(year, int) and isinstance(month, int):
                try:
                    return date(year, month, 1), "known"
                except ValueError:
                    return None, "invalid"
    if isinstance(project.get("commissioning_year"), int):
        year = project["commissioning_year"]
        month = project.get("commissioning_month", 1)
        if isinstance(month, int):
            try:
                return date(year, month, 1), "known"
            except ValueError:
                return None, "invalid"
    return None, "missing"


def fraction(value, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number) or number < 0 or number > 1:
        raise ValueError(f"{name} must be a finite fraction from 0 to 1")
    return number


def validate_scenario(name: str, scenario: dict) -> dict:
    if not isinstance(scenario, dict):
        raise ValueError(f"scenario {name} must be an object")
    validated = {
        "utilization": fraction(scenario.get("utilization"), f"{name}.utilization"),
        "pue": float(scenario.get("pue")) if isinstance(scenario.get("pue"), (int, float)) and not isinstance(scenario.get("pue"), bool) else float("nan"),
        "project_probability": fraction(
            scenario.get("project_probability"), f"{name}.project_probability"
        ),
        "ramp_up": [],
        "ramp_up_by_segment": {},
        "ramp_up_new": None,
        "ramp_up_new_from": None,
        "ramp_up_future": None,  # list, or LinearRamp when ramp_up_future_years is given
        "ramp_up_future_from": None,
        "ramp_speed_schedule": [],
        "ramp_speed_capacity_before": None,
        "construction_shift_months": 0,
        "construction_shift_from": None,
        "utilization_new": None,
        "utilization_new_from": None,
        "pue_new": None,
        "pue_new_from": None,
    }
    pue_new, pue_new_from = scenario.get("pue_new"), scenario.get("pue_new_from")
    if (pue_new is None) != (pue_new_from is None):
        raise ValueError(f"{name}.pue_new and {name}.pue_new_from must be given together")
    if pue_new is not None:
        if (isinstance(pue_new, bool) or not isinstance(pue_new, (int, float))
                or not math.isfinite(pue_new) or pue_new < 1):
            raise ValueError(f"{name}.pue_new must be a finite number at least 1")
        validated["pue_new"] = float(pue_new)
        try:
            validated["pue_new_from"] = parse_override_date(str(pue_new_from))
        except ValueError as exc:
            raise ValueError(
                f"{name}.pue_new_from must be a YYYY-MM-DD or D/MM/YYYY date"
            ) from exc
    utilization_new = scenario.get("utilization_new")
    utilization_new_from = scenario.get("utilization_new_from")
    if (utilization_new is None) != (utilization_new_from is None):
        raise ValueError(
            f"{name}.utilization_new and {name}.utilization_new_from must be given together"
        )
    if utilization_new is not None:
        validated["utilization_new"] = fraction(utilization_new, f"{name}.utilization_new")
        try:
            validated["utilization_new_from"] = parse_override_date(str(utilization_new_from))
        except ValueError as exc:
            raise ValueError(
                f"{name}.utilization_new_from must be a YYYY-MM-DD or D/MM/YYYY date"
            ) from exc
    for key, default in (("da_approval_years", 1.5), ("build_years", 2)):
        value = scenario.get(key, default)
        if isinstance(value, bool) or not isinstance(value, (int, float))                 or not math.isfinite(value) or value < 0:
            raise ValueError(f"{name}.{key} must be a non-negative number")
        validated[key] = float(value)
    if not math.isfinite(validated["pue"]) or validated["pue"] < 1:
        raise ValueError(f"{name}.pue must be a finite number at least 1")
    spread = scenario.get("development_spread")
    if spread is not None:
        if (not isinstance(spread, list) or not spread
                or any(isinstance(w, bool) or not isinstance(w, (int, float))
                       or not math.isfinite(w) or w < 0 for w in spread)
                or sum(spread) <= 0):
            raise ValueError(
                f"{name}.development_spread must be a list of non-negative "
                "weights with a positive total")
    delays = scenario.get("maturity_delay_years")
    if delays is not None:
        if not isinstance(delays, dict) or any(
                isinstance(v, bool) or not isinstance(v, (int, float))
                or not math.isfinite(v) or v < 0 for v in delays.values()):
            raise ValueError(
                f"{name}.maturity_delay_years must map ratings to non-negative years")
    timing = scenario.get("status_timing_years")
    if timing is not None:
        if not isinstance(timing, dict):
            raise ValueError(f"{name}.status_timing_years must be an object")
        for status, value in timing.items():
            if value is None or value == "operating":
                continue
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value < 0):
                raise ValueError(
                    f"{name}.status_timing_years.{status} must be null, 'operating' "
                    "or a non-negative number of years (fractions allowed)")
    ramp_up = scenario.get("ramp_up")
    if not isinstance(ramp_up, list) or not ramp_up:
        raise ValueError(f"{name}.ramp_up must be a non-empty list")
    validated["ramp_up"] = [
        fraction(value, f"{name}.ramp_up[{index}]")
        for index, value in enumerate(ramp_up)
    ]
    by_segment = scenario.get("ramp_up_by_segment")
    if by_segment is not None:
        if not isinstance(by_segment, dict):
            raise ValueError(f"{name}.ramp_up_by_segment must be an object")
        for segment, ramp in by_segment.items():
            if segment not in SEGMENT_VALUES:
                raise ValueError(
                    f"{name}.ramp_up_by_segment has unknown segment {segment!r}; "
                    "use " + ", ".join(SEGMENT_VALUES)
                )
            if not isinstance(ramp, list) or not ramp:
                raise ValueError(
                    f"{name}.ramp_up_by_segment.{segment} must be a non-empty list"
                )
            validated["ramp_up_by_segment"][segment] = [
                fraction(value, f"{name}.ramp_up_by_segment.{segment}[{index}]")
                for index, value in enumerate(ramp)
            ]
    ramp_up_new = scenario.get("ramp_up_new")
    new_from = scenario.get("ramp_up_new_from")
    if (ramp_up_new is None) != (new_from is None):
        raise ValueError(
            f"{name}.ramp_up_new and {name}.ramp_up_new_from must be given together"
        )
    if ramp_up_new is not None:
        if not isinstance(ramp_up_new, list) or not ramp_up_new:
            raise ValueError(f"{name}.ramp_up_new must be a non-empty list")
        validated["ramp_up_new"] = [
            fraction(value, f"{name}.ramp_up_new[{index}]")
            for index, value in enumerate(ramp_up_new)
        ]
        try:
            validated["ramp_up_new_from"] = parse_override_date(str(new_from))
        except ValueError as exc:
            raise ValueError(
                f"{name}.ramp_up_new_from must be a YYYY-MM-DD or D/MM/YYYY date"
            ) from exc
    ramp_up_future = scenario.get("ramp_up_future")
    future_years = scenario.get("ramp_up_future_years")
    future_from = scenario.get("ramp_up_future_from")
    if ramp_up_future is not None and future_years is not None:
        raise ValueError(
            f"{name}: give ramp_up_future or ramp_up_future_years, not both"
        )
    if (ramp_up_future is None and future_years is None) != (future_from is None):
        raise ValueError(
            f"{name}.ramp_up_future (or ramp_up_future_years) and "
            f"{name}.ramp_up_future_from must be given together"
        )
    if future_years is not None:
        if (not isinstance(future_years, (int, float)) or isinstance(future_years, bool)
                or not math.isfinite(future_years) or future_years <= 0):
            raise ValueError(f"{name}.ramp_up_future_years must be a number above 0")
        validated["ramp_up_future"] = LinearRamp(float(future_years))
    elif ramp_up_future is not None:
        if not isinstance(ramp_up_future, list) or not ramp_up_future:
            raise ValueError(f"{name}.ramp_up_future must be a non-empty list")
        validated["ramp_up_future"] = [
            fraction(value, f"{name}.ramp_up_future[{index}]")
            for index, value in enumerate(ramp_up_future)
        ]
    if future_from is not None:
        try:
            validated["ramp_up_future_from"] = parse_override_date(str(future_from))
        except ValueError as exc:
            raise ValueError(
                f"{name}.ramp_up_future_from must be a YYYY-MM-DD or D/MM/YYYY date"
            ) from exc
    def date_value(value, key):
        try:
            return parse_override_date(str(value))
        except ValueError as exc:
            raise ValueError(f"{name}.{key} must be a YYYY-MM-DD or D/MM/YYYY date") from exc

    schedule = scenario.get("ramp_speed_schedule")
    speed_before = scenario.get("ramp_speed_capacity_before")
    if (schedule is None) != (speed_before is None):
        raise ValueError(
            f"{name}.ramp_speed_schedule and {name}.ramp_speed_capacity_before "
            "must be given together")
    if schedule is not None:
        if not isinstance(schedule, list) or not schedule:
            raise ValueError(f"{name}.ramp_speed_schedule must be a non-empty list")
        entries = []
        for index, entry in enumerate(schedule):
            if not isinstance(entry, (list, tuple)) or len(entry) != 2:
                raise ValueError(
                    f"{name}.ramp_speed_schedule[{index}] must be [date, speed]")
            start = date_value(entry[0], f"ramp_speed_schedule[{index}] date")
            speed = entry[1]
            if (isinstance(speed, bool) or not isinstance(speed, (int, float))
                    or not math.isfinite(speed) or speed <= 0):
                raise ValueError(
                    f"{name}.ramp_speed_schedule[{index}] speed must be a finite number above 0")
            if entries and start <= entries[-1][0]:
                raise ValueError(f"{name}.ramp_speed_schedule dates must increase")
            entries.append((start, float(speed)))
        validated["ramp_speed_schedule"] = entries
        validated["ramp_speed_capacity_before"] = date_value(
            speed_before, "ramp_speed_capacity_before")
    shift = scenario.get("construction_shift_months")
    shift_from = scenario.get("construction_shift_from")
    if (shift is None) != (shift_from is None):
        raise ValueError(
            f"{name}.construction_shift_months and {name}.construction_shift_from "
            "must be given together")
    if shift is not None:
        if isinstance(shift, bool) or not isinstance(shift, int):
            raise ValueError(f"{name}.construction_shift_months must be a whole number of months")
        validated["construction_shift_months"] = shift
        validated["construction_shift_from"] = date_value(shift_from, "construction_shift_from")
    validate_segment_map(scenario.get("segment_by_operator"))
    return validated


def validate_segment_map(mapping) -> None:
    """``segment_by_operator`` maps an operator name to one of SEGMENT_VALUES."""
    if mapping is None:
        return
    if not isinstance(mapping, dict):
        raise ValueError("segment_by_operator must be an object")
    for phrase, segment in mapping.items():
        if not str(phrase).strip() or segment not in SEGMENT_VALUES:
            raise ValueError(
                f"segment_by_operator {phrase!r} must map to one of: "
                + ", ".join(SEGMENT_VALUES)
            )


# Operator names can sit in the owner, the developer or only the project name.
SEGMENT_FIELDS = ("owner", "developer", *NAME_FIELDS)


def project_segment(project: dict, scenario: dict) -> tuple[str | None, str | None]:
    """Market segment: the analyst's choice, else matched from the operator name.

    Matching is by whole words, case-insensitive. Fields are tried in order
    (owner, developer, project name) and, within a field, phrases in the order
    given in ``segment_by_operator``; the first match wins. Projects that match
    nothing have no segment and use the scenario's plain ``ramp_up``.
    """
    manual = str(project.get("segment") or "").strip().casefold()
    if manual:
        return manual, "manual"
    mapping = scenario.get("segment_by_operator") or {}
    for field in SEGMENT_FIELDS:
        text = str(project.get(field) or "")
        if not text:
            continue
        for phrase, segment in mapping.items():
            if re.search(r"(?<!\w)" + re.escape(str(phrase)) + r"(?!\w)", text, re.IGNORECASE):
                return str(segment), "operator"
    return None, None


def project_maturity(project: dict, scenario: dict) -> tuple[str | None, str | None]:
    """Development maturity: the analyst rating, else mapped from DA status."""
    rating = str(project.get("maturity") or "").strip().casefold()
    if rating:
        return rating, "manual"
    da_status = str(project.get("da_status") or "").strip().casefold()
    for key, value in (scenario.get("da_status_maturity") or {}).items():
        if da_status and str(key).casefold() == da_status:
            return str(value).casefold(), "da_status"
    return None, None


def project_probability(project: dict, scenario: dict) -> tuple[float, str]:
    for field_name in ("probability", "inclusion_probability", "project_probability"):
        if field_name in project:
            value = project[field_name]
            try:
                return fraction(value, f"project.{field_name}"), "known"
            except ValueError:
                return 0.0, "invalid"

    # Planned (Development) capacity is weighted by how far the proposal has got.
    maturity_probability = scenario.get("maturity_probability")
    status = first_value(project, STATUS_FIELDS)
    if (
        isinstance(maturity_probability, dict)
        and str(status or "").strip().casefold() == "development"
    ):
        rating, source = project_maturity(project, scenario)
        if rating is not None:
            if rating not in maturity_probability:
                return 0.0, "invalid"
            try:
                return (
                    fraction(maturity_probability[rating], f"maturity_probability.{rating}"),
                    f"maturity_{source}",
                )
            except ValueError:
                return 0.0, "invalid"

    status_probability = scenario.get("status_probability")
    if isinstance(status_probability, dict):
        status = first_value(project, STATUS_FIELDS)
        if status is not None:
            for key, value in status_probability.items():
                if str(key).casefold() == str(status).strip().casefold():
                    try:
                        return fraction(value, f"status_probability.{key}"), "known"
                    except ValueError:
                        return 0.0, "invalid"
    return scenario["project_probability"], "scenario"


OPERATING_SINCE = date(1900, 1, 1)


def financial_year(value: date) -> int:
    """Australian financial year ending 30 June (1 July 2025 -> FY2026)."""
    return value.year + 1 if value.month >= 7 else value.year


def financial_year_start(year: int) -> date:
    return date(year - 1, 7, 1)


def snapshot_as_of(path: Path) -> date | None:
    """Date encoded in a snapshot file name such as 20261125T051346119885Z.json."""
    try:
        return datetime.strptime(Path(path).stem[:8], "%Y%m%d").date()
    except ValueError:
        return None


def status_timing(
    project: dict, scenario: dict, start_year: int, as_of: date | None = None
) -> tuple[date | None, str]:
    """Assumed commissioning date from project status; (None, reason) if not applicable.

    Timing is counted from ``as_of`` (normally the snapshot date), so a
    forecast window that starts in a past financial year does not move
    pipeline projects into the past. Without ``as_of`` it is counted from the
    start of the first forecast financial year.
    """
    anchor = (
        date(as_of.year, as_of.month, 1) if as_of is not None
        else financial_year_start(start_year)
    )
    table = scenario.get("status_timing_years")
    status = first_value(project, STATUS_FIELDS)
    if not isinstance(table, dict) or status is None:
        return None, "missing"
    for key, value in table.items():
        if str(key).casefold() != str(status).strip().casefold():
            continue
        if value is None:
            return None, "excluded_status"
        if value == "operating":
            return OPERATING_SINCE, "known"
        if (isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(value) and value >= 0):
            # Fractions of a year are allowed; _add_years rounds to whole months.
            return _add_years(anchor, value), "known"
        return None, "invalid"
    return None, "missing"


def _iso_date(value) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _add_years(start: date, years: float) -> date:
    months = round(years * 12)
    index = start.year * 12 + (start.month - 1) + months
    return date(index // 12, index % 12 + 1, 1)


def da_earliest_commissioning(project: dict, scenario: dict) -> date | None:
    """Earliest feasible ramp start implied by DA dates; None if no DA date."""
    approval = _iso_date(nested_field_value(project, "da_approval_prj"))         or _iso_date(project.get("da_approval_prj"))
    if approval is None:
        submission = _iso_date(nested_field_value(project, "da_submission_prj"))             or _iso_date(project.get("da_submission_prj"))
        if submission is None:
            return None
        approval = _add_years(submission, float(scenario.get("da_approval_years", 1.5)))
    return _add_years(approval, float(scenario.get("build_years", 2)))


def forecast_months(start_year: int, end_year: int) -> list[date]:
    """First day of each month from July before ``start_year`` to June ``end_year``."""
    first = month_index(financial_year_start(start_year))
    last = month_index(date(end_year, 6, 1))
    return [date(i // 12, i % 12 + 1, 1) for i in range(first, last + 1)]


def month_index(value: date) -> int:
    return value.year * 12 + value.month - 1


def month_hours(month: date) -> float:
    following = date(month.year + (month.month == 12), month.month % 12 + 1, 1)
    return (following - date(month.year, month.month, 1)).days * 24.0


class LinearRamp:
    """Straight-line ramp: 0% at the start date, 100% exactly ``years`` later.

    The share rises evenly month by month, so after k of N years it is k / N
    (25% / 50% / 75% / 100% at the end of years 1-4 of a 4-year ramp). Unlike
    the list ramps below, whose entries are operating-year averages.
    """

    def __init__(self, years: float):
        self.years = years

    def share(self, years: float) -> float:
        return 0.0 if years < 0 else min(1.0, years / self.years)


def ramp_share(ramp_up: "list[float] | LinearRamp", years: float) -> float:
    """Share of mature load ``years`` after the ramp starts.

    A ``LinearRamp`` is a straight line (see that class). For a list:

    ``ramp_up[i]`` is the average share over operating year i + 1, as in an
    annual model (Oxford Economics applies its ramps by year). Monthly, the
    share runs linearly through the middle of each operating year, starting
    from half the first value at the start date, and holds the last value
    after the last midpoint. For a linear ramp of N years (1/N, 2/N, ... 1)
    this is the straight line (t + 0.5) / N: operating years 1 to N - 1
    average exactly their listed share, mature load is reached N - 0.5 years
    in, and year N averages 1 - 1/(8N) because the share caps there.
    """
    if isinstance(ramp_up, LinearRamp):
        return ramp_up.share(years)
    if years < 0:
        return 0.0
    if years >= len(ramp_up) - 0.5:
        return ramp_up[-1]
    if years < 0.5:
        return ramp_up[0] * (0.5 + years)
    index = int(years - 0.5)
    before, after = ramp_up[index], ramp_up[index + 1]
    return before + (after - before) * (years - 0.5 - index)


def commissioning_availability_fraction(commissioning: date, year: int) -> float:
    """Share of financial year ``year`` remaining from the commissioning month."""
    if financial_year(commissioning) != year:
        return 1.0
    months_elapsed = (commissioning.month - 7) % 12
    return (12 - months_elapsed) / 12.0


PHASE_STATUS_AS_PROJECT_STATUS = {
    "built": "Operating",
    "under construction": "Construction",
    "planned": "Development",
}
PHASE_TOLERANCE_MW = 1e-6


def capacity_tranches(
    project: dict,
    scenario: dict,
    capacity: float | None,
    commissioning: date | None,
    probability: float,
    start_year: int,
    as_of: date | None,
    assumed_development_timing: bool = False,
    da_floor: date | None = None,
) -> tuple[list[dict], list[str]]:
    """Split a project's capacity into independently ramping tranches.

    Without ``capacity_phases`` the whole capacity is one tranche. With
    phases, each phase is a tranche: dated phases ramp from their own date,
    undated ones are timed like Construction (under construction) or
    Development (planned). Recorded capacity not covered by phases becomes a
    planned ``remainder`` tranche. ``da_floor`` (unphased Development only)
    is the DA-derived earliest date, applied after the maturity delay.
    """
    phases = project.get("capacity_phases") or []
    if not phases:
        if capacity is None or commissioning is None:
            return [], []
        return [{
            "phase": None, "capacity_mw": capacity, "commissioning": commissioning,
            "probability": probability, "status": None, "source": None,
            "spread": assumed_development_timing, "da_floor": da_floor,
        }], []

    issues = []
    entries = [dict(phase) for phase in phases]
    phased_mw = sum(phase["capacity_mw"] for phase in entries)
    if capacity is None:
        issues.append("capacity_from_phases")
    elif phased_mw > capacity + PHASE_TOLERANCE_MW:
        issues.append("phases_exceed_capacity")
    elif capacity - phased_mw > PHASE_TOLERANCE_MW:
        entries.append({
            "phase": "remainder", "capacity_mw": capacity - phased_mw,
            "first_operation_date": None, "status": "planned",
            "source": "recorded capacity not covered by phases",
        })

    tranches = []
    for phase in entries:
        stand_in = {
            "project_status": PHASE_STATUS_AS_PROJECT_STATUS[phase["status"]],
            "maturity": phase.get("maturity") or project.get("maturity"),
            "da_status": project.get("da_status"),
        }
        tranche_commissioning = phase.get("first_operation_date")
        spread = tranche_commissioning is None and phase["status"] == "planned"
        if tranche_commissioning is None:
            tranche_commissioning, _ = status_timing(stand_in, scenario, start_year, as_of)
        if tranche_commissioning is None:
            issues.append("untimed_phase")
            continue
        # A built phase counts as operating even when the project's recorded
        # status lags (e.g. Renewmap still lists it as Construction).
        tranche_probability, _ = project_probability(stand_in, scenario)
        tranches.append({
            "phase": phase["phase"], "capacity_mw": phase["capacity_mw"],
            "commissioning": tranche_commissioning, "probability": tranche_probability,
            "status": phase["status"], "source": phase.get("source"),
            "spread": spread, "maturity": phase.get("maturity"),
            "dated": phase.get("first_operation_date") is not None,
        })
    return tranches, issues


def spread_development_tranches(
    tranches: list[dict], project: dict, scenario: dict
) -> list[dict]:
    """Spread undated Development capacity over later years.

    A tranche timed by the Development status assumption is delayed by
    ``maturity_delay_years`` for the project's maturity rating, then split
    across consecutive years by the ``development_spread`` weights (the first
    weight lands on the delayed date, the next a year later, and so on).
    Without those settings, tranches are returned unchanged.

    A DA-derived earliest date (``da_floor``) is applied after the delay as a
    floor, not added to it: the maturity delay and the DA approval time both
    stand for the wait for approval, so adding them would count it twice.
    The phase's own maturity, where given, replaces the project's.
    """
    weights = scenario.get("development_spread") or [1.0]
    delays = scenario.get("maturity_delay_years") or {}
    project_rating, _ = project_maturity(project, scenario)
    total = sum(weights)
    spread = []
    for tranche in tranches:
        if not tranche.get("spread"):
            spread.append(tranche)
            continue
        rating = tranche.get("maturity") or project_rating
        delay = delays.get(rating, 0) if rating else 0
        start = _add_years(tranche["commissioning"], delay)
        floor = tranche.get("da_floor")
        tranche = {**tranche, "da_bound": floor is not None and floor > start}
        if tranche["da_bound"]:
            start = floor
        for offset, weight in enumerate(weights):
            if weight <= 0:
                continue
            spread.append({
                **tranche,
                "capacity_mw": tranche["capacity_mw"] * weight / total,
                "commissioning": _add_years(start, offset),
            })
    return spread


def shift_construction_tranches(
    tranches: list[dict], validated: dict, as_of: date | None = None
) -> list[dict]:
    """Move dated under-construction phases by ``construction_shift_months``.

    Only phases dated on or after ``construction_shift_from`` move (capacity
    already loading is left alone), and none moves earlier than that date.
    Stands in for Oxford's scenario allocation of projects and network-supplied
    start dates: later in a weak market, earlier in a strong one.

    A shift cannot put a start in the past: where the snapshot date ``as_of`` is
    later than ``construction_shift_from``, the earliest allowed start is the
    month of ``as_of`` (the same anchor as status timing, so a Commissioning
    project also starts that month). A phase already dated before that month is
    left where it is, never pushed later by an earlier shift.
    """
    months = validated["construction_shift_months"]
    shift_from = validated["construction_shift_from"]
    if not months or shift_from is None:
        return tranches
    floor = shift_from
    if as_of is not None:
        floor = max(floor, date(as_of.year, as_of.month, 1))
    shifted = []
    for tranche in tranches:
        start = tranche["commissioning"]
        if (tranche.get("status") == "under construction" and tranche.get("dated")
                and start >= shift_from):
            index = start.year * 12 + start.month - 1 + months
            moved = date(index // 12, index % 12 + 1, 1)
            # min(start, floor): the floor stops an earlier shift, it never delays.
            tranche = {**tranche, "commissioning": max(moved, min(start, floor)),
                       "construction_shift_months": months}
        shifted.append(tranche)
    return shifted


def calculate_project_forecast(
    project: dict,
    scenario_name: str,
    scenario: dict,
    start_year: int,
    end_year: int,
    as_of: date | None = None,
) -> dict:
    """Forecast one project for financial years start_year..end_year."""
    validated = validate_scenario(scenario_name, scenario)
    capacity, capacity_state = parse_capacity(project)
    commissioning, date_state = parse_commissioning_date(project)
    date_source = "renewmap" if commissioning else None
    is_development = (
        str(first_value(project, STATUS_FIELDS) or "").strip().casefold() == "development"
    )
    development_da_floor = None
    if commissioning is None:
        commissioning, fallback_state = status_timing(
            project, scenario, start_year, as_of
        )
        if commissioning is not None:
            date_source = "status_assumption"
            if commissioning != OPERATING_SINCE:
                da_floor = da_earliest_commissioning(project, scenario)
                if is_development:
                    # Applied after the maturity delay (see spread_development_tranches).
                    development_da_floor = da_floor
                elif da_floor is not None and da_floor > commissioning:
                    commissioning = da_floor
                    date_source = "da_inferred"
        elif fallback_state != "missing":
            date_state = fallback_state
    probability, probability_state = project_probability(project, scenario)
    segment, segment_source = project_segment(project, scenario)
    segment_ramp = validated["ramp_up_by_segment"].get(segment)

    def tranche_ramp(commissioning: date) -> list[float]:
        """Segment ramp if listed, else the future ramp (capacity from
        ``ramp_up_future_from``), else the newer ramp (from ``ramp_up_new_from``),
        else the plain ramp (older capacity, and undated Operating projects)."""
        if segment_ramp is not None:
            return segment_ramp
        future_from = validated["ramp_up_future_from"]
        if future_from is not None and commissioning >= future_from:
            return validated["ramp_up_future"]
        new_from = validated["ramp_up_new_from"]
        if new_from is not None and commissioning >= new_from:
            return validated["ramp_up_new"]
        return validated["ramp_up"]

    annual = []
    monthly = []
    issues = []
    if capacity is None:
        issues.append(f"{capacity_state}_capacity")
    elif project_capacity_basis(project) == "IT load (inferred)":
        issues.append("inferred_capacity_basis")
    elif project_capacity_basis(project) == "Unclassified":
        issues.append("unclassified_capacity_basis")  # modelled as facility load
    if commissioning is None:
        issues.append(
            "excluded_status" if date_state == "excluded_status"
            else f"{date_state}_commissioning_date"
        )
    if probability_state == "invalid":
        issues.append("invalid_project_probability")

    phased = bool(project.get("capacity_phases"))
    if phased and capacity is None:
        # Phases supply the capacity; the load basis still comes from the project.
        capacity_state = _capacity_state(project)
        issues = [issue for issue in issues if not issue.endswith("_capacity")]
    assumed_development_timing = (
        date_source in ("status_assumption", "da_inferred") and is_development
    )
    tranches, phase_issues = capacity_tranches(
        project, scenario, capacity, commissioning, probability, start_year, as_of,
        assumed_development_timing, development_da_floor,
    )
    tranches = spread_development_tranches(tranches, project, scenario)
    tranches = shift_construction_tranches(tranches, validated, as_of)
    if any(tranche.get("da_bound") for tranche in tranches):
        date_source = "da_inferred"
    issues.extend(phase_issues)
    if phased and tranches:
        issues = [issue for issue in issues if not issue.endswith("_commissioning_date")]
        commissioning = min(tranche["commissioning"] for tranche in tranches)
        if capacity is None:
            capacity = sum(tranche["capacity_mw"] for tranche in tranches)
        date_source = "capacity_phases"
    if tranches and commissioning != OPERATING_SINCE:
        # Reported date is the earliest tranche (after any Development spread).
        commissioning = min(tranche["commissioning"] for tranche in tranches)

    if tranches:
        capacity_type = {
            "known_it_load": "it_load_mw",
            "known_facility": "facility_load_mw",
            "known_unclassified": "unclassified_renewmap_capacity_mw",
        }[capacity_state]
        # Facility load already includes PUE overhead; only IT load is uplifted.
        facility_factor = validated["pue"] if capacity_type == "it_load_mw" else 1.0
        tranche_mw = sum(tranche["capacity_mw"] for tranche in tranches) or 1.0

        months = forecast_months(start_year, end_year)
        first_index = month_index(months[0])
        # Fill pace of capacity first loaded before ``ramp_speed_capacity_before``:
        # each schedule entry's speed applies from its date to the next entry's
        # date (the last applies from then on), over the part of that window after
        # the tranche started. Elapsed months = (month - start)
        # + sum of (speed - 1) x months spent in each window.
        speed_before = validated["ramp_speed_capacity_before"]
        schedule = validated["ramp_speed_schedule"]
        windows = [
            (month_index(start) - first_index,
             month_index(schedule[i + 1][0]) - first_index if i + 1 < len(schedule) else math.inf,
             speed)
            for i, (start, speed) in enumerate(schedule) if speed != 1.0
        ]
        prepared = []
        for tranche in tranches:
            util_from = validated["utilization_new_from"]
            utilisation = (
                validated["utilization_new"]
                if util_from is not None and tranche["commissioning"] >= util_from
                else validated["utilization"]
            )
            factor = facility_factor
            pue_from = validated["pue_new_from"]
            if (capacity_type == "it_load_mw" and pue_from is not None
                    and tranche["commissioning"] >= pue_from):
                factor = validated["pue_new"]
            prepared.append((
                tranche["capacity_mw"],
                tranche["capacity_mw"] * factor * utilisation * tranche["probability"],
                month_index(tranche["commissioning"]) - first_index,
                tranche_ramp(tranche["commissioning"]),
                bool(windows) and tranche["commissioning"] < speed_before,
            ))
        year_mwh = year_hours = year_ramp = year_operating = 0.0
        year_months = 0
        for offset, month in enumerate(months):
            demand_mw = weighted_ramp = operating_mw = 0.0
            for capacity_mw, full_mw, start_offset, ramp_up, sped in prepared:
                elapsed = offset - start_offset
                if elapsed < 0:
                    continue
                if sped:
                    for low, high, speed in windows:
                        overlap = min(offset, high) - max(start_offset, low)
                        if overlap > 0:
                            elapsed += (speed - 1.0) * overlap
                ramp = ramp_share(ramp_up, (elapsed + 0.5) / 12.0)
                demand_mw += full_mw * ramp
                weighted_ramp += capacity_mw * ramp
                operating_mw += capacity_mw
            hours = month_hours(month)
            mwh = demand_mw * hours
            monthly.append({
                "month": month.strftime("%Y-%m"),
                "average_demand_mw": round(demand_mw, 6),
                "demand_mwh": round(mwh, 6),
                "ramp_up_fraction": round(weighted_ramp / tranche_mw, 6),
            })
            year_mwh += mwh
            year_hours += hours
            year_ramp += weighted_ramp / tranche_mw
            year_operating += operating_mw / tranche_mw
            year_months += 1
            if month.month == 6:  # last month of the financial year
                annual.append({
                    "year": month.year,
                    "average_demand_mw": round(year_mwh / year_hours, 6),
                    "annual_demand_mwh": round(year_mwh, 6),
                    # Capacity-weighted across tranches, averaged over the months.
                    "ramp_up_fraction": round(year_ramp / year_months, 6),
                    "commissioning_availability_fraction": round(
                        year_operating / year_months, 6
                    ),
                })
                year_mwh = year_hours = year_ramp = year_operating = 0.0
                year_months = 0

    status = first_value(project, STATUS_FIELDS)
    name = first_value(project, NAME_FIELDS)
    identity = stable_identity(project)
    return {
        "scenario": scenario_name,
        "identity": identity,
        "name": name,
        "status": status,
        "da_status": first_value(project, ("da_status",)),
        "da_submission_date": nested_field_value(project, "da_submission_prj"),
        "da_approval_date": nested_field_value(project, "da_approval_prj"),
        "capacity_mw": capacity,
        "capacity_basis": project_capacity_basis(project),
        "capacity_type": (
            "inferred_it_load"
            if project_capacity_basis(project) == "IT load (inferred)"
            else "explicit_it_load"
            if capacity_state == "known_it_load"
            else "facility_load"
            if capacity_state == "known_facility"
            else "unclassified_renewmap_capacity"
            if capacity_state == "known_unclassified"
            else None
        ),
        "commissioning_date": commissioning.isoformat() if commissioning else None,
        "commissioning_date_source": date_source,
        "project_probability": probability,
        "project_probability_source": probability_state,
        "maturity": project_maturity(project, scenario)[0],
        "segment": segment,
        "segment_source": segment_source,
        "issues": issues,
        "phases": [
            {
                "phase": tranche["phase"],
                "capacity_mw": round(tranche["capacity_mw"], 6),
                "commissioning_date": tranche["commissioning"].isoformat(),
                "status": tranche["status"],
                "probability": tranche["probability"],
                "source": tranche["source"],
            }
            for tranche in tranches
            if tranche["phase"] is not None
        ],
        "installed": [
            {
                "capacity_mw": tranche["capacity_mw"],
                "commissioning_date": tranche["commissioning"].isoformat(),
                "probability": tranche["probability"],
            }
            for tranche in tranches
        ],
        "annual": annual,
        "monthly": monthly,
        "region": project_region(project),
    }


REGIONS = ("NSW", "VIC", "QLD", "SA", "TAS")
REGION_OF_STATE = {"ACT": "NSW"}


def project_region(project: dict) -> str:
    """NEM region from the project's state (ACT is in NSW); '' if unknown."""
    state = str(project.get("state") or "").strip().upper()
    return REGION_OF_STATE.get(state, state)


def is_non_nem(project: dict) -> bool:
    """True when the project is recorded on a network other than the NEM.

    Demand forecasting covers NEM-connected projects only. Projects with no
    network recorded are kept so the gap stays visible.
    """
    network = project.get("network")
    if not isinstance(network, str) or not network.strip():
        return False
    return network.strip().casefold() != "nem"


def build_forecast(
    payload: dict,
    assumptions: dict,
    start_year: int,
    end_year: int,
    overrides_path: Path = OVERRIDES_FILE,
    as_of: date | None = None,
    phases_path: Path = PHASES_FILE,
) -> dict:
    if not isinstance(payload, dict) or not isinstance(payload.get("projects"), list):
        raise ValueError("payload does not contain a projects list")
    if end_year < start_year:
        raise ValueError("end_year must be on or after start_year")
    if not isinstance(assumptions.get("scenarios"), dict):
        raise ValueError("assumptions do not contain a scenarios object")
    for scenario_name, scenario in assumptions["scenarios"].items():
        validate_scenario(scenario_name, scenario)
    validate_segment_map(assumptions.get("segment_by_operator"))

    payload = apply_overrides(payload, load_overrides(overrides_path))
    capacity_phases = load_capacity_phases(phases_path)
    matched_phase_ids = set()
    attached = []
    for project in payload["projects"]:
        identity = stable_identity(project) if isinstance(project, dict) else None
        project_id = identity.split(":", 1)[1] if identity else None
        if project_id in capacity_phases:
            matched_phase_ids.add(project_id)
            project = {**project, "capacity_phases": capacity_phases[project_id]}
        attached.append(project)
    payload = {**payload, "projects": attached}
    unmatched_phase_ids = sorted(set(capacity_phases) - matched_phase_ids)
    excluded_non_nem = [
        {"identity": stable_identity(project),
         "name": first_value(project, NAME_FIELDS),
         "network": project.get("network")}
        for project in payload["projects"]
        if isinstance(project, dict) and is_non_nem(project)
    ]
    payload = {
        **payload,
        "projects": [
            project for project in payload["projects"]
            if not (isinstance(project, dict) and is_non_nem(project))
        ],
    }
    projects = []
    annual_totals = {
        scenario_name: {
            str(year): {"average_demand_mw": 0.0, "annual_demand_mwh": 0.0}
            for year in range(start_year, end_year + 1)
        }
        for scenario_name in assumptions["scenarios"]
    }
    installed = {
        scenario_name: {
            str(year): {"it_load_mw": 0.0, "facility_load_mw": 0.0}
            for year in range(start_year, end_year + 1)
        }
        for scenario_name in assumptions["scenarios"]
    }
    month_keys = [m.strftime("%Y-%m") for m in forecast_months(start_year, end_year)]
    monthly_totals = {
        scenario_name: {area: {} for area in ("NEM", *REGIONS, "Other")}
        for scenario_name in assumptions["scenarios"]
    }
    project_monthly = []
    for project in payload["projects"]:
        if not isinstance(project, dict):
            continue
        for scenario_name, raw_scenario in assumptions["scenarios"].items():
            scenario = dict(raw_scenario)
            for shared in ("status_probability", "da_status_maturity",
                           "segment_by_operator"):
                if shared in assumptions and shared not in scenario:
                    scenario[shared] = assumptions[shared]
            result = calculate_project_forecast(
                project, scenario_name, scenario, start_year, end_year, as_of
            )
            key = (
                "it_load_mw"
                if result["capacity_type"] in ("explicit_it_load", "inferred_it_load")
                else "facility_load_mw"
            )
            for tranche in result.pop("installed"):
                operating_from = date.fromisoformat(tranche["commissioning_date"])
                for year in range(start_year, end_year + 1):
                    if operating_from <= date(year, 6, 30):
                        installed[scenario_name][str(year)][key] += (
                            tranche["capacity_mw"] * tranche["probability"]
                        )
            monthly = result.pop("monthly")
            region = result["region"] if result["region"] in REGIONS else "Other"
            for month_result in monthly:
                for area in ("NEM", region):
                    cell = monthly_totals[scenario_name][area].setdefault(
                        month_result["month"], [0.0, 0.0]
                    )
                    cell[0] += month_result["average_demand_mw"]
                    cell[1] += month_result["demand_mwh"]
            if monthly:
                project_monthly.append({
                    "scenario": scenario_name, "identity": result["identity"],
                    "name": result["name"], "region": result["region"],
                    "months": monthly,
                })
            projects.append(result)
            for year_result in result["annual"]:
                year = str(year_result["year"])
                annual_totals[scenario_name][year]["average_demand_mw"] += (
                    year_result["average_demand_mw"]
                )
                annual_totals[scenario_name][year]["annual_demand_mwh"] += (
                    year_result["annual_demand_mwh"]
                )

    installed_capacity = {}
    for scenario_name, years in installed.items():
        pue = float(assumptions["scenarios"][scenario_name]["pue"])
        installed_capacity[scenario_name] = {
            year: {
                "it_load_mw": round(values["it_load_mw"], 6),
                "facility_load_mw": round(values["facility_load_mw"], 6),
                "it_equivalent_mw": round(
                    values["it_load_mw"] + values["facility_load_mw"] / pue, 6
                ),
                "facility_equivalent_mw": round(
                    values["it_load_mw"] * pue + values["facility_load_mw"], 6
                ),
            }
            for year, values in years.items()
        }

    rounded_totals = {}
    for scenario_name, years in annual_totals.items():
        rounded_totals[scenario_name] = {
            year: {
                "average_demand_mw": round(values["average_demand_mw"], 6),
                "annual_demand_mwh": round(values["annual_demand_mwh"], 6),
            }
            for year, values in years.items()
        }
    rounded_monthly = {
        scenario_name: {
            area: {
                month: {
                    "average_demand_mw": round(values.get(month, [0.0, 0.0])[0], 6),
                    "demand_mwh": round(values.get(month, [0.0, 0.0])[1], 6),
                }
                for month in month_keys
            }
            for area, values in areas.items()
        }
        for scenario_name, areas in monthly_totals.items()
    }
    return {
        "model": "Renewmap scenario electricity demand",
        "assumption_units": assumptions.get("units", {}),
        "assumption_notes": assumptions.get("notes"),
        "year_basis": "Australian financial year ending 30 June",
        "month_basis": (
            "Calendar months (YYYY-MM). Demand is calculated monthly; financial-year "
            "values are the sum of their months, and MWh use actual hours per month"
        ),
        "monthly_totals": rounded_monthly,
        "project_monthly": project_monthly,
        "start_year": start_year,
        "end_year": end_year,
        "as_of": as_of.isoformat() if as_of else None,
        "projects": projects,
        "annual_totals": rounded_totals,
        "installed_capacity": installed_capacity,
        "unmatched_capacity_phase_projects": unmatched_phase_ids,
        "excluded_non_nem_projects": excluded_non_nem,
        "non_project_rows": sum(
            1 for project in payload["projects"] if not isinstance(project, dict)
        ),
    }


def write_csv(path: Path, fieldnames: list[str], rows: Iterable[dict]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


def save_forecast(
    forecast: dict, output_dir: Path, project_months: bool = False
) -> dict[str, Path]:
    """Write the forecast. Per-project monthly demand is large, so it goes to
    ``project_month_forecast.csv`` only when ``project_months`` is set and is
    never written to forecast.json."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    forecast["generated"] = generated

    summary_path = output_dir / "forecast.json"
    tmp = summary_path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(
            {k: v for k, v in forecast.items() if k != "project_monthly"},
            indent=2, ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    tmp.replace(summary_path)

    monthly_rows = []
    for scenario_name, areas in forecast.get("monthly_totals", {}).items():
        for area, months in areas.items():
            for month, values in months.items():
                year, number = int(month[:4]), int(month[5:7])
                monthly_rows.append({
                    "scenario": scenario_name, "region": area, "month": month,
                    "financial_year": year + 1 if number >= 7 else year,
                    "average_demand_mw": values["average_demand_mw"],
                    "demand_mwh": values["demand_mwh"],
                })
    monthly_csv = write_csv(
        output_dir / "monthly_totals.csv",
        ["scenario", "region", "month", "financial_year", "average_demand_mw", "demand_mwh"],
        monthly_rows,
    )
    extra = {"monthly_totals": monthly_csv}
    if project_months:
        extra["project_month"] = write_csv(
            output_dir / "project_month_forecast.csv",
            ["scenario", "identity", "name", "region", "month",
             "average_demand_mw", "demand_mwh", "ramp_up_fraction"],
            (
                {"scenario": p["scenario"], "identity": p["identity"] or "",
                 "name": p["name"] or "", "region": p["region"], **m}
                for p in forecast.get("project_monthly", [])
                for m in p["months"]
            ),
        )

    project_rows = []
    for project in forecast["projects"]:
        for annual in project["annual"]:
            project_rows.append({
                "scenario": project["scenario"],
                "identity": project["identity"] or "",
                "name": project["name"] or "",
                "status": project["status"] or "",
                "da_status": project["da_status"] or "",
                "da_submission_date": project["da_submission_date"] or "",
                "da_approval_date": project["da_approval_date"] or "",
                "year": annual["year"],
                "capacity_mw": project["capacity_mw"] if project["capacity_mw"] is not None else "",
                "capacity_basis": project["capacity_basis"],
                "capacity_type": project["capacity_type"] or "",
                "commissioning_date": project["commissioning_date"] or "",
                "commissioning_date_source": project["commissioning_date_source"] or "",
                "project_probability": project["project_probability"],
                "maturity": project.get("maturity") or "",
                "segment": project.get("segment") or "",
                "average_demand_mw": annual["average_demand_mw"],
                "annual_demand_mwh": annual["annual_demand_mwh"],
                "ramp_up_fraction": annual["ramp_up_fraction"],
                "issues": "|".join(project["issues"]),
            })
    project_csv = write_csv(
        output_dir / "project_year_forecast.csv",
        [
            "scenario", "identity", "name", "status", "year", "capacity_mw",
            "da_status", "da_submission_date", "da_approval_date",
            "capacity_basis", "capacity_type", "commissioning_date",
            "commissioning_date_source", "project_probability", "maturity",
            "segment", "average_demand_mw", "annual_demand_mwh", "ramp_up_fraction",
            "issues",
        ],
        project_rows,
    )

    total_rows = []
    for scenario_name, years in forecast["annual_totals"].items():
        for year, values in years.items():
            total_rows.append({
                "scenario": scenario_name,
                "year": year,
                "average_demand_mw": values["average_demand_mw"],
                "annual_demand_mwh": values["annual_demand_mwh"],
            })
    totals_csv = write_csv(
        output_dir / "annual_totals.csv",
        ["scenario", "year", "average_demand_mw", "annual_demand_mwh"],
        total_rows,
    )
    installed_rows = [
        {"scenario": scenario_name, "year": year, **values}
        for scenario_name, years in forecast.get("installed_capacity", {}).items()
        for year, values in years.items()
    ]
    installed_csv = write_csv(
        output_dir / "installed_capacity.csv",
        ["scenario", "year", "it_load_mw", "facility_load_mw",
         "it_equivalent_mw", "facility_equivalent_mw"],
        installed_rows,
    )
    return {
        "summary": summary_path,
        "project_year": project_csv,
        "totals": totals_csv,
        "installed_capacity": installed_csv,
        **extra,
    }


calculate_project = calculate_project_forecast


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Calculate low, medium, and high demand scenarios for Renewmap projects."
    )
    parser.add_argument("snapshot", help="Renewmap snapshot JSON file")
    parser.add_argument(
        "--start-year", type=int, required=True,
        help="First financial year (ending 30 June), e.g. 2026 = FY2025-26",
    )
    parser.add_argument("--end-year", type=int, required=True, help="Last financial year")
    parser.add_argument(
        "--as-of", type=date.fromisoformat,
        help="Date status-based timing is counted from (YYYY-MM-DD; "
        "default: snapshot file date, else today)",
    )
    parser.add_argument(
        "--all-projects", action="store_true",
        help="Include every Renewmap project, not just technology 'Data Centre'",
    )
    parser.add_argument(
        "--assumptions",
        default=str(ASSUMPTIONS_FILE),
        help="Editable scenario assumptions JSON",
    )
    parser.add_argument(
        "--overrides",
        default=str(OVERRIDES_FILE),
        help="CSV of project_id-keyed manual overrides",
    )
    parser.add_argument(
        "--phases",
        default=str(PHASES_FILE),
        help="CSV of project build phases (default: data/capacity_phases.csv)",
    )
    parser.add_argument(
        "--output-dir",
        default=str(FORECAST_DIR),
        help="Output directory (default: outputs/forecast)",
    )
    parser.add_argument(
        "--project-months", action="store_true",
        help="Also write project_month_forecast.csv (monthly demand per project; large)",
    )
    args = parser.parse_args()

    payload = load_snapshot(Path(args.snapshot), not args.all_projects)
    assumptions = load_assumptions(Path(args.assumptions))
    as_of = args.as_of or snapshot_as_of(Path(args.snapshot)) or date.today()
    forecast = build_forecast(
        payload, assumptions, args.start_year, args.end_year, Path(args.overrides), as_of,
        Path(args.phases),
    )
    outputs = save_forecast(forecast, Path(args.output_dir), args.project_months)
    print(json.dumps({
        "snapshot": args.snapshot,
        "start_year": args.start_year,
        "end_year": args.end_year,
        "as_of": as_of.isoformat(),
        "project_scenario_rows": len(forecast["projects"]),
        "outputs": {name: str(path) for name, path in outputs.items()},
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
