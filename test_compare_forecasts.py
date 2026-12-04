import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

import compare_forecasts as cf


def write_forecast(d: Path, generated: str, medium_2027: float = 100.0) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / "forecast.json").write_text(json.dumps({"generated": generated, "as_of": "2026-12-02"}), encoding="utf-8")
    rows = [(s, y, 1.0, 1e6 * (medium_2027 if (s, y) == ("medium", 2027) else 5)) for s in cf.SCENARIOS
            for y in (2026, 2027)]
    pd.DataFrame(rows, columns=["scenario", "year", "average_demand_mw", "annual_demand_mwh"]).to_csv(
        d / "annual_totals.csv", index=False)
    pd.DataFrame([("medium", "NEM", "2026-07", 2027, 1.0, 1.0)], columns=[
        "scenario", "region", "month", "financial_year", "average_demand_mw", "demand_mwh"]).to_csv(
        d / "monthly_totals.csv", index=False)
    pd.DataFrame([("medium", 2027, 1, 1, 1, 1)], columns=[
        "scenario", "year", "it_load_mw", "facility_load_mw", "it_equivalent_mw", "facility_equivalent_mw"]).to_csv(
        d / "installed_capacity.csv", index=False)
    pd.DataFrame([("medium", "id:a", "Site A", "Construction", 2027, 1e6 * medium_2027, "x"),
                  ("medium", "id:b", "Site B", "Operating", 2027, 0.0, "x")],
                 columns=cf.PROJECT_COLS + ["issues"]).to_csv(d / "project_year_forecast.csv", index=False)


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.history = self.root / "history"
        (self.root / "data").mkdir()
        (self.root / "data" / "assumptions.json").write_text("{}\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_identical_forecast_is_not_archived_twice(self):
        fc = self.root / "fc"
        write_forecast(fc, "2026-12-03T01:00:00Z")
        first = cf.archive(fc, self.history, self.root)
        write_forecast(fc, "2026-12-04T01:00:00Z")  # rerun, same numbers
        second = cf.archive(fc, self.history, self.root)
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(cf.load_versions(self.history)), 1)
        # zero-demand project rows are dropped from the compact file
        self.assertEqual(len(cf.load_version(first)["projects"]), 1)

    def test_previous_prefers_an_earlier_day(self):
        versions = [
            {"id": "20261201T000000Z", "local_date": "2026-12-01", "content_hash": "a"},
            {"id": "20261204T000000Z", "local_date": "2026-12-04", "content_hash": "b"},
            {"id": "20261204T030000Z", "local_date": "2026-12-04", "content_hash": "c"},
        ]
        self.assertEqual(cf.choose_previous(versions, versions[2])["id"], "20261201T000000Z")
        self.assertEqual(cf.choose_previous(versions[1:], versions[2])["id"], "20261204T000000Z")
        self.assertIsNone(cf.choose_previous(versions[:1], versions[0]))
        self.assertEqual(cf.choose_previous(versions, versions[2], "20261204T00")["id"], "20261204T000000Z")

    def test_comparison_reports_project_and_total_change(self):
        fc = self.root / "fc"
        write_forecast(fc, "2026-12-03T01:00:00Z", medium_2027=100)
        prev = cf.archive(fc, self.history, self.root)
        write_forecast(fc, "2026-12-04T01:00:00Z", medium_2027=101.5)
        latest = cf.archive(fc, self.history, self.root)
        p, l = cf.load_version(prev), cf.load_version(latest)
        nem = cf.paired(p["annual"], l["annual"], ["scenario", "year"]).set_index(["scenario", "year"])
        self.assertAlmostEqual(nem.loc[("medium", 2027), "change"], 1.5)
        self.assertAlmostEqual(nem.loc[("low", 2027), "change"], 0.0)
        movers = cf.project_movers(p["projects"], l["projects"])
        self.assertEqual(list(movers["name"]), ["Site A"])
        self.assertAlmostEqual(movers.iloc[0]["fy27_29_change_twh"], 1.5)


if __name__ == "__main__":
    unittest.main()
