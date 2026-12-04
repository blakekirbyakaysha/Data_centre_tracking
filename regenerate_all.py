#!/usr/bin/env python3
"""Run the tests and regenerate every model output, in the right order.

Steps: unit tests -> forecast (FY25-FY36, with --project-months) -> archive the forecast
version and chart it against the previous one (compare_forecasts.py) -> regional charts vs ESOO
-> driver analysis -> assumptions workbook -> AEMO QED fit -> near-term review list.

The snapshot defaults to the latest file in data/renewmap/snapshots/. Tests failing or the
forecast failing stops the run (everything after depends on them); a later step failing
(usually a workbook open in Excel) is reported at the end and the remaining steps still run.

Usage:  python regenerate_all.py [--snapshot PATH] [--skip-tests] [--no-review]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SNAPSHOT_DIR = ROOT / "data" / "renewmap" / "snapshots"
FORECAST_DIR = "outputs/forecast_fy25_fy36"


def latest_snapshot() -> Path:
    snapshots = sorted(SNAPSHOT_DIR.glob("*.json"))
    if not snapshots:
        raise SystemExit(f"No snapshots in {SNAPSHOT_DIR}; run python sources.py first.")
    return snapshots[-1]


def steps(snapshot: str, skip_tests: bool, review: bool) -> list[tuple[str, list[str], bool]]:
    """(label, command, critical). A critical failure stops the run."""
    py = sys.executable
    out = [] if skip_tests else [("tests", [py, "-m", "unittest", "-q"], True)]
    out += [
        ("forecast", [py, "renewmap_forecast.py", snapshot, "--start-year", "2025", "--end-year", "2036",
                      "--output-dir", FORECAST_DIR, "--project-months"], True),
        ("forecast history + comparison", [py, "compare_forecasts.py", "--snapshot", snapshot], False),
        ("charts", [py, "build_scenario_charts.py", snapshot, FORECAST_DIR, "--output-dir", "outputs"], False),
        ("drivers", [py, "build_driver_analysis.py", snapshot], False),
        ("assumptions workbook", [py, "export_assumptions_workbook.py"], False),
        ("QED fit", [py, "check_qed.py"], False),
    ]
    if review:
        out.append(("near-term review", [py, "build_near_term_review.py", "--snapshot", snapshot], False))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--snapshot", type=Path, default=None, help="default: latest in data/renewmap/snapshots")
    ap.add_argument("--skip-tests", action="store_true")
    ap.add_argument("--no-review", action="store_true", help="skip build_near_term_review.py")
    args = ap.parse_args(argv)

    snapshot = args.snapshot or latest_snapshot()
    try:
        snapshot_arg = str(snapshot.resolve().relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        snapshot_arg = str(snapshot)
    print(f"Snapshot: {snapshot_arg}", flush=True)

    failed = []
    for label, cmd, critical in steps(snapshot_arg, args.skip_tests, not args.no_review):
        print(f"\n=== {label} ===", flush=True)
        if subprocess.run(cmd, cwd=ROOT).returncode != 0:
            failed.append(label)
            if critical:
                print(f"\n{label} failed; stopping (later steps depend on it).")
                return 1
    if failed:
        print(f"\nFailed: {', '.join(failed)}. A workbook open in Excel is the usual cause: "
              "close it (never kill Excel) and rerun that step.")
        return 1
    print("\nAll steps completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
