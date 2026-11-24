"""Separate scenario-based electricity-demand forecasts for Renewmap projects."""

from __future__ import annotations

import argparse
import csv
import json
import math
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
from manual_overrides import OVERRIDES_FILE, apply_overrides, load_overrides


ROOT = Path(__file__).resolve().parent
ASSUMPTIONS_FILE = ROOT / "data" / "renewmap" / "scenarios" / "assumptions.json"
FORECAST_DIR = ROOT / "data" / "renewmap" / "scenarios"
HOURS_PER_YEAR = 8760.0

DEFAULT_ASSUMPTIONS = {
    "version": 1,
    "units": {
        "capacity": "MW",
        "annual_demand": "MWh/year",
        "peak_or_average_demand": "MW",
        "pue": "ratio; total facility demand / IT electrical demand",
        "utilization": "fraction of nameplate or average load",
        "probability": "fraction",
        "status_timing_years": "years after the forecast start year (commissioned 1 July); 'operating' = already running and fully ramped; null = excluded",
    },
    "notes": (
        "Renewmap capacity is treated as facility/grid capacity unless an "
        "explicit IT-load field is present. Renewmap has no commissioning date "
        "for data centres, so timing comes from status_timing_years. These are "
        "planning assumptions, not observed Renewmap facts."
    ),
    "scenarios": {
        "low": {
            "it_load_fraction": 0.40,
            "utilization": 0.70,
            "pue": 1.50,
            "project_probability": 0.50,
            "ramp_up": [0.25, 0.50, 0.75, 1.00],
            "status_probability": {"Operating": 1.0, "Commissioning": 1.0, "Construction": 0.90},
            "status_timing_years": {"Operating": "operating", "Commissioning": 0, "Construction": 2, "Development": 5, "Abandoned": None, "Decommissioned": None},
        },
        "medium": {
            "it_load_fraction": 0.60,
            "utilization": 0.75,
            "pue": 1.35,
            "project_probability": 0.75,
            "ramp_up": [0.50, 0.75, 1.00],
            "status_probability": {"Operating": 1.0, "Commissioning": 1.0, "Construction": 0.95},
            "status_timing_years": {"Operating": "operating", "Commissioning": 0, "Construction": 1, "Development": 3, "Abandoned": None, "Decommissioned": None},
        },
        "high": {
            "it_load_fraction": 0.80,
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
    path = Path(path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(DEFAULT_ASSUMPTIONS, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        tmp.replace(path)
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
            return number / 1000.0, "known_facility"
        return None, "invalid"

    for field_name in CAPACITY_FIELDS:
        if field_name not in project:
            continue
        value = project[field_name]
        if value is None:
            continue
        number = numeric_mw(value)
        if number is not None:
            return number, "known_facility"
        return None, "invalid"
    return None, "missing"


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
        "it_load_fraction": fraction(scenario.get("it_load_fraction"), f"{name}.it_load_fraction"),
        "utilization": fraction(scenario.get("utilization"), f"{name}.utilization"),
        "pue": float(scenario.get("pue")) if isinstance(scenario.get("pue"), (int, float)) and not isinstance(scenario.get("pue"), bool) else float("nan"),
        "project_probability": fraction(
            scenario.get("project_probability"), f"{name}.project_probability"
        ),
        "ramp_up": [],
    }
    if not math.isfinite(validated["pue"]) or validated["pue"] < 1:
        raise ValueError(f"{name}.pue must be a finite number at least 1")
    ramp_up = scenario.get("ramp_up")
    if not isinstance(ramp_up, list) or not ramp_up:
        raise ValueError(f"{name}.ramp_up must be a non-empty list")
    validated["ramp_up"] = [
        fraction(value, f"{name}.ramp_up[{index}]")
        for index, value in enumerate(ramp_up)
    ]
    return validated


def project_probability(project: dict, scenario: dict) -> tuple[float, str]:
    for field_name in ("probability", "inclusion_probability", "project_probability"):
        if field_name in project:
            value = project[field_name]
            try:
                return fraction(value, f"project.{field_name}"), "known"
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


def status_timing(project: dict, scenario: dict, start_year: int) -> tuple[date | None, str]:
    """Assumed commissioning date from project status; (None, reason) if not applicable."""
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
        if isinstance(value, int) and not isinstance(value, bool):
            return date(start_year + value, 7, 1), "known"
        return None, "invalid"
    return None, "missing"


def commissioning_availability_fraction(commissioning: date, year: int) -> float:
    if commissioning.year != year:
        return 1.0
    return (13 - commissioning.month) / 12.0


def calculate_project_forecast(
    project: dict,
    scenario_name: str,
    scenario: dict,
    start_year: int,
    end_year: int,
) -> dict:
    validated = validate_scenario(scenario_name, scenario)
    capacity, capacity_state = parse_capacity(project)
    commissioning, date_state = parse_commissioning_date(project)
    date_source = "renewmap" if commissioning else None
    if commissioning is None:
        commissioning, fallback_state = status_timing(project, scenario, start_year)
        if commissioning is not None:
            date_source = "status_assumption"
        elif fallback_state != "missing":
            date_state = fallback_state
    probability, probability_state = project_probability(project, scenario)

    annual = []
    issues = []
    if capacity is None:
        issues.append(f"{capacity_state}_capacity")
    if commissioning is None:
        issues.append(
            "excluded_status" if date_state == "excluded_status"
            else f"{date_state}_commissioning_date"
        )
    if probability_state == "invalid":
        issues.append("invalid_project_probability")

    if capacity is not None and commissioning is not None:
        capacity_type = (
            "it_load_mw"
            if parse_capacity(project)[1] == "known_it_load"
            else "renewmap_capacity_mw"
        )
        it_load_mw = (
            capacity
            if capacity_type == "it_load_mw"
            else capacity * validated["it_load_fraction"]
        )
        facility_mw = it_load_mw * validated["pue"]

        for year in range(start_year, end_year + 1):
            if year < commissioning.year:
                year_mwh = 0.0
                ramp_fraction = 0.0
                availability_fraction = 0.0
                demand_mw = 0.0
            else:
                ramp_index = year - commissioning.year
                ramp_fraction = (
                    validated["ramp_up"][ramp_index]
                    if ramp_index < len(validated["ramp_up"])
                    else validated["ramp_up"][-1]
                )
                availability_fraction = commissioning_availability_fraction(
                    commissioning, year
                )
                demand_mw = (
                    facility_mw
                    * validated["utilization"]
                    * probability
                    * ramp_fraction
                    * availability_fraction
                )
                year_mwh = demand_mw * HOURS_PER_YEAR

            annual.append({
                "year": year,
                "average_demand_mw": round(demand_mw, 6),
                "annual_demand_mwh": round(year_mwh, 6),
                "ramp_up_fraction": round(ramp_fraction, 6),
                "commissioning_availability_fraction": round(
                    availability_fraction, 6
                ),
            })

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
        "capacity_type": (
            "explicit_it_load"
            if parse_capacity(project)[1] == "known_it_load"
            else "renewmap_facility_capacity"
            if capacity is not None
            else None
        ),
        "commissioning_date": commissioning.isoformat() if commissioning else None,
        "commissioning_date_source": date_source,
        "project_probability": probability,
        "project_probability_source": probability_state,
        "issues": issues,
        "annual": annual,
    }


def build_forecast(
    payload: dict,
    assumptions: dict,
    start_year: int,
    end_year: int,
    overrides_path: Path = OVERRIDES_FILE,
) -> dict:
    if not isinstance(payload, dict) or not isinstance(payload.get("projects"), list):
        raise ValueError("payload does not contain a projects list")
    if end_year < start_year:
        raise ValueError("end_year must be on or after start_year")
    if not isinstance(assumptions.get("scenarios"), dict):
        raise ValueError("assumptions do not contain a scenarios object")
    for scenario_name, scenario in assumptions["scenarios"].items():
        validate_scenario(scenario_name, scenario)

    payload = apply_overrides(payload, load_overrides(overrides_path))
    projects = []
    annual_totals = {
        scenario_name: {
            str(year): {"average_demand_mw": 0.0, "annual_demand_mwh": 0.0}
            for year in range(start_year, end_year + 1)
        }
        for scenario_name in assumptions["scenarios"]
    }
    for project in payload["projects"]:
        if not isinstance(project, dict):
            continue
        for scenario_name, raw_scenario in assumptions["scenarios"].items():
            scenario = dict(raw_scenario)
            if "status_probability" in assumptions and "status_probability" not in scenario:
                scenario["status_probability"] = assumptions["status_probability"]
            result = calculate_project_forecast(
                project, scenario_name, scenario, start_year, end_year
            )
            projects.append(result)
            for year_result in result["annual"]:
                year = str(year_result["year"])
                annual_totals[scenario_name][year]["average_demand_mw"] += (
                    year_result["average_demand_mw"]
                )
                annual_totals[scenario_name][year]["annual_demand_mwh"] += (
                    year_result["annual_demand_mwh"]
                )

    rounded_totals = {}
    for scenario_name, years in annual_totals.items():
        rounded_totals[scenario_name] = {
            year: {
                "average_demand_mw": round(values["average_demand_mw"], 6),
                "annual_demand_mwh": round(values["annual_demand_mwh"], 6),
            }
            for year, values in years.items()
        }
    return {
        "model": "Renewmap scenario electricity demand",
        "assumption_units": assumptions.get("units", {}),
        "assumption_notes": assumptions.get("notes"),
        "start_year": start_year,
        "end_year": end_year,
        "projects": projects,
        "annual_totals": rounded_totals,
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


def save_forecast(forecast: dict, output_dir: Path) -> dict[str, Path]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    forecast["generated"] = generated

    summary_path = output_dir / "forecast.json"
    tmp = summary_path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(forecast, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    tmp.replace(summary_path)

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
                "capacity_type": project["capacity_type"] or "",
                "commissioning_date": project["commissioning_date"] or "",
                "commissioning_date_source": project["commissioning_date_source"] or "",
                "project_probability": project["project_probability"],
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
            "capacity_type", "commissioning_date", "commissioning_date_source", "project_probability",
            "average_demand_mw", "annual_demand_mwh", "ramp_up_fraction",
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
    return {"summary": summary_path, "project_year": project_csv, "totals": totals_csv}


calculate_project = calculate_project_forecast


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Calculate low, medium, and high demand scenarios for Renewmap projects."
    )
    parser.add_argument("snapshot", help="Renewmap snapshot JSON file")
    parser.add_argument("--start-year", type=int, required=True)
    parser.add_argument("--end-year", type=int, required=True)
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
        "--output-dir",
        default=str(FORECAST_DIR),
        help="Output directory (default: data/renewmap/scenarios)",
    )
    args = parser.parse_args()

    payload = load_snapshot(Path(args.snapshot), not args.all_projects)
    assumptions = load_assumptions(Path(args.assumptions))
    forecast = build_forecast(
        payload, assumptions, args.start_year, args.end_year, Path(args.overrides)
    )
    outputs = save_forecast(forecast, Path(args.output_dir))
    print(json.dumps({
        "snapshot": args.snapshot,
        "start_year": args.start_year,
        "end_year": args.end_year,
        "project_scenario_rows": len(forecast["projects"]),
        "outputs": {name: str(path) for name, path in outputs.items()},
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
