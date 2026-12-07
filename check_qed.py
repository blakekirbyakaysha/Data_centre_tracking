"""Compare modelled NSW + VIC data centre load with AEMO's metered quarterly actuals.

AEMO Quarterly Energy Dynamics (QED) reports average data centre load (MW) for NSW
and VIC each quarter. 2026 values are as published; 2025 values are back-calculated
from QED's rounded year-on-year growth. QED gives no QLD, SA or TAS figures.
Sources: https://www.aemo.com.au/-/media/files/major-publications/qed/2026/qed-q1-2026.pdf
(and qed-q2-2026.pdf, qed-q3-2026.pdf).

Usage: python check_qed.py [monthly_totals.csv]
(default outputs/forecast_fy25_fy36/monthly_totals.csv)
"""
from __future__ import annotations

import csv
import sys
from collections import defaultdict
from pathlib import Path

# (label, months, NSW actual MW, VIC actual MW)
QED_ACTUALS = [
    ("Q1 2025", ("2025-01", "2025-02", "2025-03"), 398 / 1.18, 96.0),
    ("Q2 2025", ("2025-04", "2025-05", "2025-06"), 451 / 1.35, 104.0),
    ("Q3 2025", ("2025-07", "2025-08", "2025-09"), 484 / 1.40, 136.0),
    ("Q1 2026", ("2026-01", "2026-02", "2026-03"), 398.0, 187.0),
    ("Q2 2026", ("2026-04", "2026-05", "2026-06"), 451.0, 204.0),
    ("Q3 2026", ("2026-07", "2026-08", "2026-09"), 484.0, 225.0),
]
SCENARIOS = ("low", "medium", "high")


def load_monthly(path: Path) -> dict[tuple[str, str, str], float]:
    mw: dict[tuple[str, str, str], float] = defaultdict(float)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            mw[(row["scenario"], row["region"], row["month"])] = float(row["average_demand_mw"])
    return mw


def compare(mw: dict) -> list[dict]:
    rows = []
    for label, months, nsw, vic in QED_ACTUALS:
        row = {"quarter": label, "actual": nsw + vic}
        for scenario in SCENARIOS:
            row[scenario] = sum(mw[(scenario, region, m)] for m in months
                                for region in ("NSW", "VIC")) / len(months)
        rows.append(row)
    return rows


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else Path("outputs/forecast_fy25_fy36/monthly_totals.csv")
    rows = compare(load_monthly(path))
    print("NSW + VIC average MW: AEMO QED actual vs model (error)")
    print(f"{'Quarter':8} {'Actual':>7} " + " ".join(f"{s:>15}" for s in SCENARIOS))
    for row in rows:
        cells = " ".join(f"{row[s]:7.0f} ({row[s] - row['actual']:+4.0f})" for s in SCENARIOS)
        print(f"{row['quarter']:8} {row['actual']:7.0f} {cells}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
