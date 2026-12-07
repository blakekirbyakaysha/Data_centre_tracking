import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sources
import renewmap_compare
import renewmap_report
import renewmap_forecast


class FakeResponse:
    def __init__(self, payload=None, error=None, text=None):
        self.payload = payload
        self.error = error
        self.text = text

    def raise_for_status(self):
        if self.error:
            raise self.error

    def json(self):
        return self.payload


class RenewmapSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.latest = self.root / "renewmap_projects.json"
        self.snapshots = self.root / "renewmap" / "snapshots"
        self.log = self.root / "renewmap" / "renewmap_run_log.jsonl"
        exporter = patch("convert.export_data_centres")
        exporter.start()
        self.addCleanup(exporter.stop)

    def tearDown(self):
        self.temp.cleanup()

    def fetch(self, payload=None, error=None, text=None):
        response = FakeResponse(payload=payload, error=error, text=text)
        return lambda *args, **kwargs: response

    def test_snapshot_preserves_response_text(self):
        payload = {"projects": [{"id": "P1"}]}
        response_text = '{"projects":[{"id":"P1"}]}'

        sources.refresh_renewmap(
            path=self.latest,
            snapshots_dir=self.snapshots,
            run_log=self.log,
            get=self.fetch(payload, text=response_text),
            key="test-key",
        )

        snapshot = next(self.snapshots.glob("*.json"))
        self.assertEqual(response_text, snapshot.read_text(encoding="utf-8"))

    def test_repeated_successes_create_distinct_snapshots(self):
        payload = {"projects": [{"id": "P1"}, {"id": "P2"}]}
        sources.refresh_renewmap(
            path=self.latest,
            snapshots_dir=self.snapshots,
            run_log=self.log,
            get=self.fetch(payload),
            key="test-key",
        )
        sources.refresh_renewmap(
            path=self.latest,
            snapshots_dir=self.snapshots,
            run_log=self.log,
            get=self.fetch(payload),
            key="test-key",
        )

        snapshots = list(self.snapshots.glob("*.json"))
        self.assertEqual(2, len(snapshots))
        for snapshot in snapshots:
            self.assertEqual(payload, json.loads(snapshot.read_text(encoding="utf-8")))
        self.assertEqual(2, len(self.log.read_text(encoding="utf-8").splitlines()))

    def test_failure_does_not_replace_saved_data_or_create_snapshot(self):
        payload = {"projects": [{"id": "P1"}]}
        sources.refresh_renewmap(
            path=self.latest,
            snapshots_dir=self.snapshots,
            run_log=self.log,
            get=self.fetch(payload),
            key="test-key",
        )
        original = self.latest.read_bytes()
        original_snapshots = list(self.snapshots.glob("*.json"))

        entry = sources.refresh_renewmap(
            path=self.latest,
            snapshots_dir=self.snapshots,
            run_log=self.log,
            get=self.fetch(error=RuntimeError("API unavailable")),
            key="test-key",
        )

        self.assertIn("error", entry)
        self.assertEqual(original, self.latest.read_bytes())
        self.assertEqual(original_snapshots, list(self.snapshots.glob("*.json")))
        log_entries = [
            json.loads(line)
            for line in self.log.read_text(encoding="utf-8").splitlines()
        ]
        self.assertTrue(log_entries[0]["success"])
        self.assertFalse(log_entries[-1]["success"])


class RenewmapComparisonTests(unittest.TestCase):
    def test_addition_removal_status_transition_and_field_change(self):
        before = {"projects": [
            {
                "id": "P1",
                "name": "Alpha",
                "status": "Planned",
                "capacity_mw": 100,
                "state": "NSW",
            },
            {
                "id": "P2",
                "name": "Removed project",
                "status": "Construction",
                "capacity_mw": 50,
            },
            {
                "name": "No stable identifier",
                "status": "Planned",
            },
        ]}
        after = {"projects": [
            {
                "id": "P1",
                "name": "Alpha",
                "status": "Construction",
                "capacity_mw": 125,
                "state": "NSW",
            },
            {
                "id": "P3",
                "name": "Added project",
                "status": "Planned",
                "capacity_mw": 75,
            },
        ]}

        result = renewmap_compare.compare_projects(
            before, after, "before.json", "after.json"
        )

        self.assertEqual(1, result["totals"]["additions"])
        self.assertEqual(1, result["totals"]["observed_disappearances"])
        self.assertEqual(1, result["totals"]["status_transitions"])
        self.assertEqual(1, result["totals"]["unidentified_before"])
        self.assertEqual(0, result["totals"]["unidentified_after"])
        self.assertFalse(result["confirmed_cancellations"])

        alpha_changes = next(
            item for item in result["field_changes"]
            if item["project"]["identity"] == "id:P1"
        )
        changed_names = {item["field"] for item in alpha_changes["changes"]}
        self.assertIn("status", changed_names)
        self.assertIn("capacity_mw", changed_names)

    def test_removal_is_not_inferred_as_cancellation(self):
        before = {"projects": [
            {"id": "P1", "name": "Gone", "status": "Construction"},
        ]}
        after = {"projects": []}

        result = renewmap_compare.compare_projects(
            before, after, "before.json", "after.json"
        )

        self.assertEqual(1, result["totals"]["observed_disappearances"])
        self.assertEqual([], result["confirmed_cancellations"])
        self.assertEqual([], result["status_transitions"])

    def test_explicit_cancellation_status_is_confirmed(self):
        before = {"projects": [
            {"project_id": "P1", "status": "Construction"},
        ]}
        after = {"projects": [
            {"project_id": "P1", "status": "Cancelled"},
        ]}

        result = renewmap_compare.compare_projects(
            before, after, "before.json", "after.json"
        )

        self.assertEqual(1, len(result["confirmed_cancellations"]))
        self.assertTrue(
            result["status_transitions"][0]["confirmed_cancellation"]
        )

    def test_duplicate_stable_identifier_is_ambiguous(self):
        before = {"projects": [
            {"renewmap_id": "DUP", "name": "One"},
            {"renewmap_id": "DUP", "name": "Two"},
        ]}
        after = {"projects": []}

        result = renewmap_compare.compare_projects(
            before, after, "before.json", "after.json"
        )

        self.assertEqual(1, result["totals"]["ambiguous_identifier_values"])
        self.assertEqual(["renewmap_id:DUP"], result["ambiguous_identifier_values"])
        self.assertEqual(0, result["totals"]["observed_disappearances"])


class RenewmapReportTests(unittest.TestCase):
    def test_counts_capacity_location_quality_and_trends(self):
        before = {
            "projects": [
                {"id": "P1", "status": "Planned", "capacity_mw": 100,
                 "state": "NSW", "region": "Sydney", "network": "NEM"},
                {"id": "P2", "status": "Construction", "capacity_mw": "50 MW",
                 "state": "VIC", "region": "Melbourne", "network": "NEM"},
                {"id": "P3", "status": None, "capacity_mw": "unknown",
                 "location": {"state": "QLD"}, "network": "NEM"},
            ]
        }
        after = {
            "projects": [
                {"id": "P1", "status": "Construction", "capacity_mw": 125,
                 "state": "NSW", "region": "Sydney", "network": "NEM"},
                {"id": "P4", "status": "Planned", "capacity_mw": -10,
                 "state": "SA", "region": "Adelaide", "network": "NEM"},
            ]
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            before_path = root / "before.json"
            after_path = root / "after.json"
            before_path.write_text(json.dumps(before), encoding="utf-8")
            after_path.write_text(json.dumps(after), encoding="utf-8")

            report = renewmap_report.build_report([before_path, after_path], data_centres_only=False)
            snapshot = report["snapshots"][-1]

            self.assertEqual(2, snapshot["project_count"])
            self.assertEqual(125.0, snapshot["known_capacity_mw"])
            self.assertEqual({"NSW": 125.0}, snapshot["known_capacity_by_state_mw"])
            self.assertEqual(1, snapshot["data_quality"]["invalid_capacity"])
            self.assertEqual(1, report["trends"][0]["totals"]["additions"])
            self.assertEqual(2, report["trends"][0]["totals"]["observed_disappearances"])
            self.assertEqual(1, report["trends"][0]["totals"]["status_transitions"])

    def test_monthly_report_scopes_pipeline_and_summarizes_changes(self):
        before = {"projects": [
            {"id": "P1", "name": "North project", "status": None,
             "project_status": "Development",
             "project_size_mw": 100, "state": "NSW", "network": "NEM",
             "da_status": "Assessment", "rez": "North REZ"},
            {"id": "P2", "name": "Off-grid project", "status": None,
             "project_status": "Development",
             "project_size_mw": 50, "state": "VIC", "network": "Off-Grid"},
            {"id": "P7", "name": "NEM build", "status": None,
             "project_status": "Development",
             "project_size_mw": 50, "state": "VIC", "network": "NEM"},
            {"id": "P3", "project_status": "Operating", "project_size_mw": 900,
             "state": "WA", "network": "Off-Grid"},
            {"id": "P4", "project_status": "Operating", "project_size_mw": 800,
             "state": "NSW", "network": "SWIS"},
            {"id": "P6", "project_status": "Abandoned", "project_size_mw": 900,
             "state": "NSW", "network": "NEM"},
        ]}
        after = {"projects": [
            {"id": "P1", "name": "North project", "status": None,
             "project_status": "Development",
             "project_size_mw": 110, "state": "NSW", "network": "NEM",
             "da_status": "Approved", "rez": "North REZ"},
            {"id": "P2", "name": "Off-grid project", "status": None,
             "project_status": "Construction",
             "project_size_mw": 50, "state": "VIC", "network": "Off-Grid"},
            {"id": "P7", "name": "NEM build", "status": None,
             "project_status": "Construction",
             "project_size_mw": 50, "state": "VIC", "network": "NEM"},
            {"id": "P5", "name": "New project", "project_status": "Development",
             "project_size_mw": 25, "state": "NSW", "network": "NEM"},
            {"id": "P6", "project_status": "Abandoned", "project_size_mw": 900,
             "state": "NSW", "network": "NEM"},
        ]}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            before_path = root / "before.json"
            after_path = root / "after.json"
            overrides_path = root / "overrides.csv"
            before_path.write_text(json.dumps(before), encoding="utf-8")
            after_path.write_text(json.dumps(after), encoding="utf-8")
            overrides_path.write_text("project_id\n", encoding="utf-8")

            report = renewmap_report.build_report(
                [before_path, after_path],
                data_centres_only=False,
                overrides_path=overrides_path,
            )
            latest = report["snapshots"][-1]
            off_grid_latest = report["off_grid_snapshots"][-1]
            changes = report["trends"][0]["pipeline_changes"]
            off_grid_changes = report["off_grid_trends"][0]["changes"]

            self.assertEqual(4, latest["project_count"])
            self.assertEqual(1085.0, latest["known_capacity_mw"])
            self.assertEqual(3, latest["active_project_count"])
            self.assertEqual(185.0, latest["active_pipeline_capacity_mw"])
            self.assertEqual(1, off_grid_latest["project_count"])
            self.assertEqual(50.0, off_grid_latest["active_pipeline_capacity_mw"])
            self.assertEqual(
                110.0,
                latest["known_capacity_by_development_da_status_mw"]["Approved"],
            )
            self.assertEqual(
                135.0,
                latest["state_pipeline_capacity_mw"]["Active pipeline total\0NSW"],
            )
            state_deltas = {
                (row["stage"], row["state"]): row
                for row in changes["state_pipeline"]
            }
            self.assertEqual(
                110.0,
                state_deltas[("Development — DA approved", "NSW")]["capacity_change_mw"],
            )
            self.assertEqual(
                50.0,
                state_deltas[("Construction", "VIC")]["capacity_change_mw"],
            )
            self.assertEqual(
                35.0,
                state_deltas[("Active pipeline total", "NSW")]["capacity_change_mw"],
            )
            rez_totals = latest["state_rez_capacity_mw"]
            self.assertEqual(110.0, rez_totals["REZ\0NSW"])
            self.assertEqual(75.0, sum(
                value for key, value in rez_totals.items()
                if key.startswith("No REZ recorded\0")
            ))
            state_rez_deltas = {
                (row["classification"], row["state"]): row
                for row in changes["state_rez"]
            }
            self.assertEqual(
                10.0,
                state_rez_deltas[("REZ", "NSW")]["capacity_change_mw"],
            )
            self.assertEqual(
                25.0,
                state_rez_deltas[("No REZ recorded", "NSW")]["capacity_change_mw"],
            )
            self.assertEqual(
                185.0,
                sum(
                    latest["state_rez_capacity_mw"].get(
                        f"Active pipeline total\0{state}", 0
                    )
                    for state in renewmap_report.STATE_PIPELINE_STATES
                ),
            )
            self.assertEqual(
                35.0,
                next(row["change_mw"] for row in changes["capacity_delta_by_state_mw"]
                     if row["group"] == "NSW"),
            )
            self.assertEqual(
                1,
                next(row["project_count"] for row in changes["status_movements"]
                     if row["movement"] == "Development -> Construction"),
            )
            self.assertEqual(
                "Development -> Construction",
                off_grid_changes["status_transitions"][0]["old_status"]
                + " -> "
                + off_grid_changes["status_transitions"][0]["new_status"],
            )
            self.assertEqual(110.0, changes["da_approvals"][0]["capacity_mw"])
            self.assertEqual("No REZ recorded", next(
                row["group"] for row in changes["capacity_delta_by_rez_classification_mw"]
                if row["group"] == "No REZ recorded"
            ))

            outputs = renewmap_report.save_report(report, root / "reports")
            markdown = outputs["monthly_update"].read_text(encoding="utf-8")
            self.assertIn("Current pipeline", markdown)
            self.assertIn("Off-grid pipeline (separate from NEM)", markdown)
            self.assertIn("Other and terminal statuses", markdown)
            self.assertIn("State pipeline capacity (MW)", markdown)
            self.assertIn("State pipeline capacity change (MW)", markdown)
            self.assertIn("Active pipeline by state and REZ classification (MW)", markdown)
            self.assertIn("REZ classification by state change (MW)", markdown)
            self.assertIn("Development — DA approved", markdown)
            self.assertIn("New DA approvals recorded:** 1 projects, 0.110 GW", markdown)
            self.assertTrue(outputs["pipeline_summary"].exists())
            self.assertTrue(outputs["pipeline_changes"].exists())
            self.assertTrue(outputs["off_grid_summary"].exists())
            self.assertTrue(outputs["off_grid_changes"].exists())
            with outputs["state_pipeline"].open(encoding="utf-8", newline="") as handle:
                self.assertEqual(70, len(list(csv.DictReader(handle))))
            with outputs["state_pipeline_changes"].open(encoding="utf-8", newline="") as handle:
                self.assertEqual(70, len(list(csv.DictReader(handle))))
            with outputs["state_rez_pipeline"].open(encoding="utf-8", newline="") as handle:
                self.assertEqual(21, len(list(csv.DictReader(handle))))
            with outputs["state_rez_pipeline_changes"].open(encoding="utf-8", newline="") as handle:
                self.assertEqual(21, len(list(csv.DictReader(handle))))
            self.assertTrue(outputs["run_manifest"].exists())
            manifest = json.loads(outputs["run_manifest"].read_text(encoding="utf-8"))
            self.assertEqual(1, len(manifest["runs"]))
            first_archive = root / "reports" / manifest["runs"][0]["archive_dir"]
            self.assertTrue((first_archive / "monthly_update.md").exists())
            archived_update = (first_archive / "monthly_update.md").read_text(
                encoding="utf-8"
            )
            report["scope"] = "Updated scope for archive test"
            second_outputs = renewmap_report.save_report(report, root / "reports")
            second_manifest = json.loads(
                second_outputs["run_manifest"].read_text(encoding="utf-8")
            )
            self.assertEqual(2, len(second_manifest["runs"]))
            self.assertIn("Updated scope for archive test", second_outputs[
                "monthly_update"
            ].read_text(encoding="utf-8"))
            self.assertEqual(
                archived_update,
                (first_archive / "monthly_update.md").read_text(encoding="utf-8"),
            )

    def test_missing_location_and_capacity_are_separate_buckets(self):
        payload = {"projects": [
            {"id": "P1", "phase": "Proposed", "capacity": "not available"},
            {"id": "P2", "phase": "Operating", "capacity": 25},
        ]}

        snapshot = renewmap_report.snapshot_report(payload, "sample.json")

        self.assertEqual(25.0, snapshot["known_capacity_mw"])
        self.assertEqual({"<missing>": 2}, snapshot["state_counts"])
        self.assertEqual(1, snapshot["data_quality"]["invalid_capacity"])
        self.assertEqual(2, snapshot["data_quality"]["missing_location"]["state"])

    def test_da_status_network_and_development_assessment(self):
        payload = {"projects": [
            {
                "id": "P1", "technology": "Data Centre",
                "project_status": "Development", "da_status": "Approved",
                "network": "NEM", "project_size_mw": 100,
            },
            {
                "id": "P2", "technology": "Data Centre",
                "project_status": "Development", "da_status": "Assessment",
                "network": "NEM", "project_size_mw": 100,
            },
            {
                "id": "P3", "technology": "Data Centre",
                "project_status": "Operating", "da_status": "Approved",
                "network": "Off-Grid", "project_size_mw": 100,
            },
        ]}

        snapshot = renewmap_report.snapshot_report(payload, "sample.json")

        self.assertEqual({"NEM": 2, "Off-Grid": 1}, snapshot["network_counts"])
        self.assertEqual(
            {"Approved": 2, "Assessment": 1},
            snapshot["da_status_counts"],
        )
        self.assertEqual(
            {"Approved": 1, "Assessment": 1},
            snapshot["development_da_status_counts"],
        )


class RenewmapForecastTests(unittest.TestCase):
    def test_manual_unit_conversion_and_commissioning_fraction(self):
        project = {
        "id": "P1",
        "name": "Example",
        "capacity_mw": 100,
        "capacity_basis": "Facility load",
        "commissioning_date": "2027-10-01",
        }
        scenario = {
        "utilization": 1.0,
        "pue": 2.0,
        "project_probability": 1.0,
        "ramp_up": [1.0],
        }

        result = renewmap_forecast.calculate_project_forecast(
        project, "manual", scenario, 2028, 2029
        )

        from datetime import date
        self.assertEqual(2028, result["annual"][0]["year"])
        # Facility load is not uplifted by PUE. Nothing before October. Ramp
        # [1.0] means the first operating year averages 1.0 at its midpoint: the
        # share starts at 0.5, rises to 1.0 six months in, then holds.
        monthly = {m["month"]: m["average_demand_mw"] for m in result["monthly"]}
        self.assertEqual(0.0, monthly["2027-09"])
        self.assertAlmostEqual(100.0 * (0.5 + 0.5 / 12), monthly["2027-10"], places=5)
        self.assertAlmostEqual(100.0 * (0.5 + 1.5 / 12), monthly["2027-11"], places=5)
        self.assertAlmostEqual(100.0, monthly["2028-04"])
        self.assertAlmostEqual(100.0 * 31 * 24 * (0.5 + 0.5 / 12), result["monthly"][3]["demand_mwh"], places=3)
        for row, fy in zip(result["annual"], (2028, 2029)):
            self.assertAlmostEqual(
                fy_mw(100.0, [1.0], date(2027, 10, 1), fy), row["average_demand_mw"], places=5)
        self.assertEqual([], result["issues"])

    def test_explicit_it_load_is_uplifted_by_pue(self):
        project = {
        "id": "P1",
        "it_load_mw": 40,
        "commissioning_year": 2020,  # fully ramped by FY2026
        "commissioning_month": 7,
        }
        scenario = {
        "utilization": 0.5,
        "pue": 1.5,
        "project_probability": 1.0,
        "ramp_up": [1.0],
        }

        result = renewmap_forecast.calculate_project_forecast(
        project, "manual", scenario, 2026, 2026
        )

        self.assertEqual("explicit_it_load", result["capacity_type"])
        self.assertAlmostEqual(30.0, result["annual"][0]["average_demand_mw"])

    def test_missing_capacity_and_commissioning_are_explicit(self):
        result = renewmap_forecast.calculate_project_forecast(
        {"id": "P1"},
        "manual",
        renewmap_forecast.DEFAULT_ASSUMPTIONS["scenarios"]["medium"],
        2026,
        2027,
        )

        self.assertIn("missing_capacity", result["issues"])
        self.assertIn("missing_commissioning_date", result["issues"])
        self.assertEqual([], result["annual"])

    def test_aggregate_totals_for_two_projects(self):
        payload = {
        "projects": [
            {
                "id": "P1",
                "it_load_mw": 10,
                "commissioning_date": "2020-07-01",
            },
            {
                "id": "P2",
                "it_load_mw": 10,
                "commissioning_date": "2020-07-01",
            },
        ]
        }
        assumptions = {
        "units": {},
        "scenarios": {
            "medium": {
                "utilization": 1.0,
                "pue": 1.0,
                "project_probability": 1.0,
                "ramp_up": [1.0],
            }
        },
        }

        forecast = renewmap_forecast.build_forecast(
        payload, assumptions, 2026, 2026
        )

        self.assertEqual(
        20.0,
        forecast["annual_totals"]["medium"]["2026"]["average_demand_mw"],
        )
        self.assertEqual(
        175200.0,
        forecast["annual_totals"]["medium"]["2026"]["annual_demand_mwh"],
        )


def fy_mw(mw, ramp, start, fy):
    """Independent check of the monthly engine: average MW in financial year
    ``fy`` of ``mw`` ramping on ``ramp`` from the month of ``start``. Each
    ramp entry is the share at the middle of that operating year (its average
    for a linear ramp); the share runs linearly between those points, from
    half the first entry at the start, and is read at mid-month. Months are
    weighted by their hours."""
    from datetime import date
    points = [(0.0, ramp[0] / 2)] + [(i + 0.5, r) for i, r in enumerate(ramp)]
    total = hours = 0.0
    for i in range(12):
        y, m = (fy - 1, 7 + i) if i < 6 else (fy, i - 5)
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        h = (nxt - date(y, m, 1)).days * 24
        k = (y * 12 + m) - (start.year * 12 + start.month)
        share = 0.0
        if k >= 0:
            t = (k + 0.5) / 12
            share = points[-1][1]
            for (t0, s0), (t1, s1) in zip(points, points[1:]):
                if t <= t1:
                    share = s0 + (s1 - s0) * (t - t0) / (t1 - t0)
                    break
        total += mw * share * h
        hours += h
    return total / hours


def real_shape(pid, tech, status, mw, state="NSW", sub_region="Sydney (SYD)"):
    return {
        "id": pid, "project_name": f"Project {pid}", "technology": tech,
        "project_type": "load", "project_status": status, "project_size_mw": mw,
        "state": state, "council_area": "Council",
        "fields": [{"field_key": "aemo_sub_region_prj", "value": [sub_region]}],
    }


class CapacityPhaseTests(unittest.TestCase):
    SCENARIO = {
        "utilization": 1.0, "pue": 1.0, "project_probability": 0.5,
        "ramp_up": [0.5, 1.0],
        "status_probability": {"Operating": 1.0, "Construction": 0.8},
        "status_timing_years": {"Operating": "operating", "Construction": 1,
                                "Development": 3},
    }

    def write_phases(self, text):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "capacity_phases.csv"
        path.write_text(text, encoding="utf-8")
        return path

    def test_loader_accepts_both_date_formats_and_defaults_status(self):
        from manual_overrides import load_capacity_phases
        from datetime import date
        phases = load_capacity_phases(self.write_phases(
            "project_id,phase,capacity_mw,first_operation_date,status\n"
            "A,1,40,1/07/2017,\n"
            "A,2,30,2024-07-01,built\n"
            "A,3,10,,under construction\n"))
        self.assertEqual(
            [date(2017, 7, 1), date(2024, 7, 1), None],
            [phase["first_operation_date"] for phase in phases["A"]])
        self.assertEqual(["built", "built", "under construction"],
                         [phase["status"] for phase in phases["A"]])

    def test_built_phase_requires_date(self):
        from manual_overrides import load_capacity_phases
        with self.assertRaisesRegex(ValueError, "needs a first_operation_date"):
            load_capacity_phases(self.write_phases(
                "project_id,capacity_mw,status\nA,10,built\n"))

    def test_phases_ramp_separately_with_planned_remainder(self):
        from datetime import date
        project = real_shape("A", "Data Centre", "Operating", "100")
        project["capacity_basis"] = "Facility load"
        project["capacity_phases"] = [
            {"phase": "1", "capacity_mw": 40.0, "status": "built",
             "first_operation_date": date(2017, 7, 1)},
            {"phase": "2", "capacity_mw": 20.0, "status": "built",
             "first_operation_date": date(2025, 7, 1)},
        ]
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", self.SCENARIO, 2026, 2030, as_of=date(2026, 11, 1))
        demand = {row["year"]: row["average_demand_mw"] for row in result["annual"]}
        ramp = self.SCENARIO["ramp_up"]
        built = {fy: fy_mw(40, ramp, date(2017, 7, 1), fy) + fy_mw(20, ramp, date(2025, 7, 1), fy)
                 for fy in (2026, 2030)}
        # FY2026: 40 MW mature + 20 MW in its first ramp year (averaging 0.5);
        # remainder not built.
        self.assertAlmostEqual(40 + 20 * 0.5, built[2026], places=1)
        self.assertAlmostEqual(built[2026], demand[2026], places=5)
        # Remainder (40 MW) is planned: Development timing 3 years from Nov 2026
        # (Nov 2029), scenario probability 0.5.
        self.assertAlmostEqual(
            built[2030] + 0.5 * fy_mw(40, ramp, date(2029, 11, 1), 2030), demand[2030], places=5)
        self.assertEqual("2017-07-01", result["commissioning_date"])
        self.assertEqual("capacity_phases", result["commissioning_date_source"])
        self.assertEqual(["1", "2", "remainder"], [p["phase"] for p in result["phases"]])

    def test_phases_exceeding_capacity_are_flagged(self):
        from datetime import date
        project = real_shape("A", "Data Centre", "Operating", "10")
        project["capacity_basis"] = "IT load"
        project["capacity_phases"] = [
            {"phase": "1", "capacity_mw": 12.0, "status": "built",
             "first_operation_date": date(2017, 7, 1)}]
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", self.SCENARIO, 2026, 2026)
        self.assertIn("phases_exceed_capacity", result["issues"])
        self.assertAlmostEqual(12.0, result["annual"][0]["average_demand_mw"])

    def test_build_forecast_attaches_phases_and_reports_installed_capacity(self):
        project = real_shape("A", "Data Centre", "Operating", "100")
        project["capacity_basis"] = "IT load"
        project["network"] = "NEM"
        phases = self.write_phases(
            "project_id,phase,capacity_mw,first_operation_date\n"
            "A,1,60,1/07/2017\n"
            "MISSING,1,5,1/07/2017\n")
        overrides = phases.with_name("overrides.csv")
        overrides.write_text("project_id\n", encoding="utf-8")
        assumptions = {"scenarios": {"manual": {**self.SCENARIO, "pue": 1.5}}}
        from datetime import date
        forecast = renewmap_forecast.build_forecast(
            {"projects": [project]}, assumptions, 2026, 2027, overrides,
            date(2026, 11, 1), phases)
        self.assertEqual(["MISSING"], forecast["unmatched_capacity_phase_projects"])
        installed = forecast["installed_capacity"]["manual"]["2026"]
        self.assertAlmostEqual(60.0, installed["it_load_mw"])
        self.assertAlmostEqual(90.0, installed["facility_equivalent_mw"])
        self.assertNotIn("installed", forecast["projects"][0])


class MaturityProbabilityTests(unittest.TestCase):
    SCENARIO = {
        "utilization": 1.0, "pue": 1.0, "project_probability": 0.75,
        "ramp_up": [1.0],
        "status_probability": {"Operating": 1.0, "Construction": 0.9},
        "status_timing_years": {"Operating": "operating", "Construction": 1,
                                "Development": 1},
        "maturity_probability": {"advanced": 0.75, "progressing": 0.5,
                                 "early": 0.25, "stalled": 0.0},
        "da_status_maturity": {"Approved": "advanced", "Not Submitted": "early"},
    }

    def probability(self, project):
        return renewmap_forecast.project_probability(project, self.SCENARIO)

    def test_development_maturity_from_da_status_then_manual_rating(self):
        project = {"project_status": "Development", "da_status": "Not Submitted"}
        self.assertEqual((0.25, "maturity_da_status"), self.probability(project))
        project["maturity"] = "stalled"
        self.assertEqual((0.0, "maturity_manual"), self.probability(project))

    def test_unmapped_development_falls_back_to_scenario_probability(self):
        project = {"project_status": "Development", "da_status": "Something else"}
        self.assertEqual((0.75, "scenario"), self.probability(project))

    def test_maturity_does_not_apply_beyond_development(self):
        project = {"project_status": "Construction", "da_status": "Not Submitted",
                   "maturity": "stalled"}
        self.assertEqual((0.9, "known"), self.probability(project))

    def test_unknown_rating_is_invalid(self):
        project = {"project_status": "Development", "maturity": "maybe"}
        self.assertEqual((0.0, "invalid"), self.probability(project))

    def test_planned_phases_use_project_maturity(self):
        from datetime import date
        project = real_shape("A", "Data Centre", "Construction", "100")
        project["capacity_basis"] = "Facility load"
        project["maturity"] = "early"
        project["capacity_phases"] = [
            {"phase": "1", "capacity_mw": 40.0, "status": "under construction",
             "first_operation_date": date(2026, 7, 1)}]
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", self.SCENARIO, 2027, 2030, as_of=date(2026, 7, 1))
        probabilities = {p["phase"]: p["probability"] for p in result["phases"]}
        self.assertEqual({"1": 0.9, "remainder": 0.25}, probabilities)

    def test_undated_development_capacity_is_delayed_and_spread(self):
        from datetime import date
        scenario = {**self.SCENARIO, "development_spread": [0.5, 0.5],
                    "maturity_delay_years": {"early": 1}}
        project = real_shape("A", "Data Centre", "Development", "100")
        project["capacity_basis"] = "Facility load"
        project["da_status"] = "Not Submitted"  # early: +1 year
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", scenario, 2027, 2031, as_of=date(2026, 7, 1))
        demand = {row["year"]: row["average_demand_mw"] for row in result["annual"]}
        # Development timing Jul 2027, +1 year delay: 50 MW from Jul 2028, 50 MW from Jul 2029.
        self.assertEqual("2028-07-01", result["commissioning_date"])
        self.assertAlmostEqual(0.0, demand[2028])
        first, second = date(2028, 7, 1), date(2029, 7, 1)
        self.assertAlmostEqual(0.25 * fy_mw(50, [1.0], first, 2029), demand[2029], places=5)
        self.assertAlmostEqual(
            0.25 * (fy_mw(50, [1.0], first, 2030) + fy_mw(50, [1.0], second, 2030)),
            demand[2030], places=5)

    def test_dated_and_non_development_capacity_is_not_spread(self):
        from datetime import date
        scenario = {**self.SCENARIO, "development_spread": [0.5, 0.5]}
        project = real_shape("A", "Data Centre", "Construction", "100")
        project["capacity_basis"] = "Facility load"
        project["capacity_phases"] = [
            {"phase": "1", "capacity_mw": 40.0, "status": "planned",
             "first_operation_date": date(2028, 7, 1)}]
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", scenario, 2027, 2031, as_of=date(2026, 7, 1))
        phases = [(p["phase"], p["capacity_mw"], p["commissioning_date"])
                  for p in result["phases"]]
        # Dated planned phase kept whole; undated remainder spread over two years.
        self.assertEqual([("1", 40.0, "2028-07-01"),
                          ("remainder", 30.0, "2027-07-01"),
                          ("remainder", 30.0, "2028-07-01")], phases)

    def test_override_loader_validates_maturity(self):
        from manual_overrides import load_overrides
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "overrides.csv"
        path.write_text("project_id,maturity\nP1,Early\n", encoding="utf-8")
        self.assertEqual({"P1": {"maturity": "early"}}, load_overrides(path))
        path.write_text("project_id,maturity\nP1,maybe\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "maturity must be one of"):
            load_overrides(path)


class SegmentRampTests(unittest.TestCase):
    SCENARIO = {
        "utilization": 1.0, "pue": 1.0, "project_probability": 1.0,
        "ramp_up": [1.0],
        "ramp_up_by_segment": {"hyperscale": [0.5, 1.0],
                               "colocation": [0.25, 0.5, 0.75, 1.0]},
        "segment_by_operator": {"aws": "hyperscale", "nextdc": "colocation",
                                "telstra": "enterprise"},
    }

    def forecast(self, name, scenario=None, **extra):
        project = {"id": "P1", "project_name": name, "capacity_mw": 100,
                   "capacity_basis": "Facility load",
                   "commissioning_date": "2025-07-01", **extra}
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", scenario or self.SCENARIO, 2026, 2029)
        return result, [round(row["average_demand_mw"], 3) for row in result["annual"]]

    @staticmethod
    def expected(ramp):
        """FY2026-FY2029 MW for 100 MW opening 1 Jul 2025 on ``ramp``."""
        from datetime import date
        return [round(fy_mw(100, ramp, date(2025, 7, 1), fy), 3) for fy in range(2026, 2030)]

    def test_operator_name_selects_the_segment_ramp(self):
        result, demand = self.forecast("AWS Syd52")
        self.assertEqual(("hyperscale", "operator"),
                         (result["segment"], result["segment_source"]))
        self.assertEqual(self.expected([0.5, 1.0]), demand)
        result, demand = self.forecast("NEXTDC M1")
        self.assertEqual("colocation", result["segment"])
        self.assertEqual(self.expected([0.25, 0.5, 0.75, 1.0]), demand)

    def test_unmatched_and_unconfigured_segments_use_the_plain_ramp(self):
        result, demand = self.forecast("Unknown Data Centre")
        self.assertEqual((None, None), (result["segment"], result["segment_source"]))
        self.assertEqual(self.expected([1.0]), demand)
        # Matched segment ("enterprise") with no ramp of its own: plain ramp_up.
        result, demand = self.forecast("Telstra Exchange")
        self.assertEqual("enterprise", result["segment"])
        self.assertEqual(self.expected([1.0]), demand)

    def test_scenario_without_segment_settings_is_unchanged(self):
        scenario = {k: v for k, v in self.SCENARIO.items()
                    if k not in ("ramp_up_by_segment", "segment_by_operator")}
        result, demand = self.forecast("AWS Syd52", scenario)
        self.assertIsNone(result["segment"])
        self.assertEqual(self.expected([1.0]), demand)

    def test_owner_is_matched_before_the_project_name(self):
        result, _ = self.forecast("AWS Syd52", owner="NEXTDC")
        self.assertEqual("colocation", result["segment"])

    def test_matching_is_by_whole_word_and_ignores_case(self):
        self.assertIsNone(self.forecast("Laws Data Centre")[0]["segment"])
        self.assertEqual("hyperscale", self.forecast("aws (syd7)")[0]["segment"])

    def test_manual_segment_beats_the_operator_match(self):
        result, demand = self.forecast("AWS Syd52", segment="colocation")
        self.assertEqual(("colocation", "manual"),
                         (result["segment"], result["segment_source"]))
        self.assertEqual(self.expected([0.25, 0.5, 0.75, 1.0]), demand)

    def test_every_phase_uses_the_segment_ramp(self):
        from datetime import date
        project = real_shape("A", "Data Centre", "Operating", "60")
        project["project_name"] = "AWS A"
        project["capacity_basis"] = "Facility load"
        project["capacity_phases"] = [
            {"phase": "1", "capacity_mw": 40.0, "status": "built",
             "first_operation_date": date(2025, 7, 1)},
            {"phase": "2", "capacity_mw": 20.0, "status": "built",
             "first_operation_date": date(2026, 7, 1)}]
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", self.SCENARIO, 2026, 2028)
        demand = [round(row["average_demand_mw"], 3) for row in result["annual"]]
        # Both phases ramp on the hyperscale ramp (0.5 then 1.0) from their own dates.
        hyper = [0.5, 1.0]
        self.assertEqual(
            [round(fy_mw(40, hyper, date(2025, 7, 1), fy) + fy_mw(20, hyper, date(2026, 7, 1), fy), 3)
             for fy in (2026, 2027, 2028)], demand)

    def test_scenario_validation_rejects_bad_segment_settings(self):
        def invalid(**changes):
            return renewmap_forecast.validate_scenario(
                "s", {**self.SCENARIO, **changes})
        with self.assertRaisesRegex(ValueError, "unknown segment"):
            invalid(ramp_up_by_segment={"retail": [1.0]})
        with self.assertRaisesRegex(ValueError, "non-empty list"):
            invalid(ramp_up_by_segment={"hyperscale": []})
        with self.assertRaisesRegex(ValueError, "fraction"):
            invalid(ramp_up_by_segment={"hyperscale": [0.5, 1.5]})
        with self.assertRaisesRegex(ValueError, "must be an object"):
            invalid(ramp_up_by_segment=[1.0])
        with self.assertRaisesRegex(ValueError, "segment_by_operator"):
            invalid(segment_by_operator={"aws": "cloud"})
        validated = invalid()
        self.assertEqual([0.5, 1.0], validated["ramp_up_by_segment"]["hyperscale"])

    def test_build_forecast_rejects_bad_shared_operator_map(self):
        with self.assertRaisesRegex(ValueError, "segment_by_operator"):
            renewmap_forecast.build_forecast(
                {"projects": []},
                {"scenarios": {"manual": self.SCENARIO},
                 "segment_by_operator": {"aws": "cloud"}},
                2026, 2027)

    def test_override_loader_validates_segment(self):
        from manual_overrides import load_overrides
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "overrides.csv"
        path.write_text("project_id,segment\nP1,Hyperscale\n", encoding="utf-8")
        self.assertEqual({"P1": {"segment": "hyperscale"}}, load_overrides(path))
        path.write_text("project_id,segment\nP1,retail\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "segment must be one of"):
            load_overrides(path)

    def test_build_forecast_applies_override_segment_and_writes_csv_column(self):
        from datetime import date
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        overrides = Path(temp.name) / "overrides.csv"
        overrides.write_text("project_id,segment\nA,Colocation\n", encoding="utf-8")
        phases = Path(temp.name) / "phases.csv"
        phases.write_text("project_id,capacity_mw\n", encoding="utf-8")
        project = real_shape("A", "Data Centre", "Operating", "100")
        project.update(capacity_basis="Facility load", network="NEM",
                       commissioning_date="2025-07-01")
        shared = {k: v for k, v in self.SCENARIO.items() if k != "segment_by_operator"}
        forecast = renewmap_forecast.build_forecast(
            {"projects": [project]},
            {"scenarios": {"manual": shared},
             "segment_by_operator": self.SCENARIO["segment_by_operator"]},
            2026, 2027, overrides, date(2026, 11, 1), phases)
        self.assertEqual("colocation", forecast["projects"][0]["segment"])
        self.assertAlmostEqual(
            fy_mw(100, [0.25, 0.5, 0.75, 1.0], date(2025, 7, 1), 2026),
            forecast["annual_totals"]["manual"]["2026"]["average_demand_mw"], places=5)
        out = Path(temp.name) / "out"
        renewmap_forecast.save_forecast(forecast, out)
        with (out / "project_year_forecast.csv").open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual({"colocation"}, {row["segment"] for row in rows})


class VintageRampTests(unittest.TestCase):
    """Capacity commissioned from ``ramp_up_new_from`` ramps on ``ramp_up_new``."""
    SCENARIO = {
        "utilization": 1.0, "pue": 1.0, "project_probability": 1.0,
        "ramp_up": [0.25, 0.5, 0.75, 1.0],
        "ramp_up_new": [0.5, 1.0],
        "ramp_up_new_from": "2022-07-01",
        "status_probability": {"Operating": 1.0, "Construction": 1.0},
        "status_timing_years": {"Operating": "operating", "Construction": 1},
    }

    def phased(self, *phases, scenario=None, years=(2023, 2025)):
        from datetime import date
        project = real_shape("A", "Data Centre", "Operating", "60")
        project["capacity_basis"] = "Facility load"
        project["capacity_phases"] = [
            {"phase": str(i), "capacity_mw": mw, "status": "built",
             "first_operation_date": date.fromisoformat(day)}
            for i, (mw, day) in enumerate(phases, start=1)]
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", scenario or self.SCENARIO, *years)
        return [round(row["average_demand_mw"], 3) for row in result["annual"]]

    OLD = [0.25, 0.5, 0.75, 1.0]
    NEW = [0.5, 1.0]

    @staticmethod
    def expected(years, *tranches):
        """FY MW for (mw, ramp, start date) tranches over ``years`` (inclusive)."""
        return [round(sum(fy_mw(mw, ramp, start, fy) for mw, ramp, start in tranches), 3)
                for fy in range(years[0], years[1] + 1)]

    def test_each_phase_uses_the_ramp_for_its_vintage(self):
        from datetime import date
        demand = self.phased((40.0, "2020-07-01"), (20.0, "2023-07-01"))
        # Older phase on the plain ramp, newer phase on the new ramp.
        self.assertEqual(self.expected((2023, 2025), (40, self.OLD, date(2020, 7, 1)),
                                       (20, self.NEW, date(2023, 7, 1))), demand)

    def test_cut_off_date_itself_counts_as_new(self):
        on_date = self.phased((40.0, "2022-07-01"), years=(2024, 2024))
        day_before = self.phased((40.0, "2022-06-30"), years=(2024, 2024))
        from datetime import date
        self.assertEqual(self.expected((2024, 2024), (40, self.NEW, date(2022, 7, 1))), on_date)
        self.assertEqual(self.expected((2024, 2024), (40, self.OLD, date(2022, 6, 1))), day_before)
        self.assertNotEqual(on_date, day_before)

    def test_undated_operating_project_keeps_the_plain_ramp(self):
        scenario = {**self.SCENARIO, "ramp_up_new": [0.1, 0.2]}
        project = real_shape("A", "Data Centre", "Operating", "100")
        project["capacity_basis"] = "Facility load"
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", scenario, 2026, 2027)
        # Already operating and fully ramped; the new ramp must not apply.
        self.assertEqual([100.0, 100.0],
                         [row["average_demand_mw"] for row in result["annual"]])

    def test_status_timed_projects_after_the_cut_off_use_the_new_ramp(self):
        from datetime import date
        project = real_shape("B", "Data Centre", "Construction", "100")
        project["capacity_basis"] = "Facility load"
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", self.SCENARIO, 2027, 2029, as_of=date(2026, 7, 1))
        # Construction timing 1 year: Jul 2027, FY2028, on the new ramp.
        self.assertEqual(self.expected((2027, 2029), (100, self.NEW, date(2027, 7, 1))),
                         [round(row["average_demand_mw"], 3) for row in result["annual"]])

    def test_segment_ramp_overrides_the_vintage_ramp(self):
        from datetime import date
        scenario = {**self.SCENARIO,
                    "ramp_up_by_segment": {"hyperscale": [0.2, 0.4, 1.0]},
                    "segment_by_operator": {"aws": "hyperscale"}}
        project = real_shape("A", "Data Centre", "Operating", "60")
        project.update(project_name="AWS A", capacity_basis="Facility load",
                       capacity_phases=[{"phase": "1", "capacity_mw": 50.0,
                                         "status": "built",
                                         "first_operation_date": date(2023, 7, 1)}])
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", scenario, 2024, 2026)
        self.assertEqual(self.expected((2024, 2026), (50, [0.2, 0.4, 1.0], date(2023, 7, 1))),
                         [round(row["average_demand_mw"], 3) for row in result["annual"]])

    def test_scenario_without_the_setting_is_unchanged(self):
        scenario = {k: v for k, v in self.SCENARIO.items()
                    if k not in ("ramp_up_new", "ramp_up_new_from")}
        from datetime import date
        # Plain ramp for a 2023 phase.
        self.assertEqual(self.expected((2024, 2025), (40, self.OLD, date(2023, 7, 1))),
                         self.phased((40.0, "2023-07-01"), scenario=scenario,
                                     years=(2024, 2025)))

    def test_date_may_be_day_first(self):
        validated = renewmap_forecast.validate_scenario(
            "s", {**self.SCENARIO, "ramp_up_new_from": "1/07/2022"})
        from datetime import date
        self.assertEqual(date(2022, 7, 1), validated["ramp_up_new_from"])

    def test_validation_rejects_bad_settings(self):
        def invalid(**changes):
            return renewmap_forecast.validate_scenario("s", {**self.SCENARIO, **changes})
        with self.assertRaisesRegex(ValueError, "given together"):
            invalid(ramp_up_new_from=None)
        scenario = {k: v for k, v in self.SCENARIO.items() if k != "ramp_up_new"}
        with self.assertRaisesRegex(ValueError, "given together"):
            renewmap_forecast.validate_scenario("s", scenario)
        with self.assertRaisesRegex(ValueError, "non-empty list"):
            invalid(ramp_up_new=[])
        with self.assertRaisesRegex(ValueError, "fraction"):
            invalid(ramp_up_new=[0.5, 1.5])
        with self.assertRaisesRegex(ValueError, "must be a YYYY-MM-DD"):
            invalid(ramp_up_new_from="July 2022")


class FutureRampAndSpeedTests(unittest.TestCase):
    """``ramp_up_future`` for capacity from its date; ``ramp_speed_schedule`` for
    the pace of capacity first loaded before ``ramp_speed_capacity_before``."""
    OLD = [0.25, 0.5, 0.75, 1.0]
    NEW = [0.5, 1.0]
    FUTURE = [0.2, 0.4, 0.6, 0.8, 1.0]
    SCENARIO = {
        "utilization": 1.0, "pue": 1.0, "project_probability": 1.0,
        "ramp_up": OLD,
        "ramp_up_new": NEW, "ramp_up_new_from": "2022-07-01",
        "ramp_up_future": FUTURE, "ramp_up_future_from": "2026-07-01",
        "status_probability": {"Operating": 1.0, "Construction": 1.0},
        "status_timing_years": {"Operating": "operating", "Construction": 1},
    }

    def monthly(self, start, scenario, years=(2026, 2029)):
        from datetime import date
        project = real_shape("A", "Data Centre", "Operating", "100")
        project["capacity_basis"] = "Facility load"
        project["capacity_phases"] = [{"phase": "1", "capacity_mw": 100.0, "status": "built",
                                       "first_operation_date": date.fromisoformat(start)}]
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", scenario, *years)
        return {row["month"]: row["average_demand_mw"] for row in result["monthly"]}

    def test_tier_follows_the_start_date(self):
        from datetime import date
        for start, ramp in (("2023-01-01", self.NEW), ("2027-01-01", self.FUTURE),
                            ("2026-07-01", self.FUTURE), ("2020-01-01", self.OLD)):
            months = self.monthly(start, self.SCENARIO, years=(2028, 2028))
            start_date = date.fromisoformat(start)
            elapsed = (2028 * 12 + 1) - (start_date.year * 12 + start_date.month)
            self.assertAlmostEqual(
                100 * renewmap_forecast.ramp_share(ramp, (elapsed + 0.5) / 12),
                months["2028-01"], places=5, msg=start)

    def speed(self, value):
        """One window from the pivot onwards, for capacity first loaded before it."""
        return {**self.SCENARIO, "ramp_speed_schedule": [["2026-07-01", value]],
                "ramp_speed_capacity_before": "2026-07-01"}

    def test_two_windows_add_their_extra_months(self):
        # Start Jan 2025 on a 4-year ramp; 2.0 from Oct 2025, 0.5 from Oct 2026.
        scenario = {**self.SCENARIO, "ramp_up_new": self.OLD,
                    "ramp_speed_schedule": [["2025-10-01", 2.0], ["2026-10-01", 0.5]],
                    "ramp_speed_capacity_before": "2026-07-01"}
        months = self.monthly("2025-01-01", scenario, years=(2026, 2027))
        # Apr 2027: 27 months since start; 12 in window 1 (+12), 6 in window 2 (-3).
        elapsed = 27 + 12 * 1.0 - 6 * 0.5
        self.assertAlmostEqual(
            100 * renewmap_forecast.ramp_share(self.OLD, (elapsed + 0.5) / 12),
            months["2027-04"], places=5)
        # Capacity first loaded after ramp_speed_capacity_before is not sped up.
        late = self.monthly("2026-08-01", scenario, years=(2027, 2027))
        self.assertEqual(self.monthly("2026-08-01", self.SCENARIO, years=(2027, 2027)), late)

    def test_speed_leaves_months_before_the_pivot_alone(self):
        base = self.monthly("2024-01-01", self.SCENARIO, years=(2025, 2026))
        fast = self.monthly("2024-01-01", self.speed(1.2), years=(2025, 2026))
        self.assertEqual(base, fast)

    def test_speed_scales_elapsed_time_after_the_pivot(self):
        # Jan 2026 is newer capacity; give it a 4-year ramp so it is still ramping.
        months = self.monthly("2026-01-01", {**self.speed(1.2), "ramp_up_new": self.OLD},
                              years=(2027, 2028))
        # Jul 2027: 6 months before the pivot, 12 after at 1.2 -> 6 + 14.4 = 20.4.
        elapsed = 6 + 1.2 * 12
        self.assertAlmostEqual(
            100 * renewmap_forecast.ramp_share(self.OLD, (elapsed + 0.5) / 12),
            months["2027-07"], places=5)
        slow = self.monthly("2026-01-01", {**self.speed(6 / 7), "ramp_up_new": self.OLD},
                            years=(2027, 2028))
        self.assertLess(slow["2027-07"], months["2027-07"])

    def test_speed_ignores_capacity_starting_after_the_pivot(self):
        base = self.monthly("2026-09-01", self.SCENARIO)
        self.assertEqual(base, self.monthly("2026-09-01", self.speed(1.2)))
        on_pivot = self.monthly("2026-07-01", self.SCENARIO)
        self.assertEqual(on_pivot, self.monthly("2026-07-01", self.speed(1.2)))

    def test_speed_never_exceeds_mature_load(self):
        months = self.monthly("2025-01-01", {**self.speed(3.0), "ramp_up_new": self.OLD},
                              years=(2026, 2036))
        self.assertLessEqual(max(months.values()), 100.0 + 1e-9)
        self.assertAlmostEqual(100.0, months["2036-06"], places=6)

    def test_speed_one_is_identical_to_no_speed(self):
        base = self.monthly("2024-03-01", self.SCENARIO, years=(2025, 2036))
        self.assertEqual(base, self.monthly("2024-03-01", self.speed(1.0), years=(2025, 2036)))

    def test_validation(self):
        def invalid(**changes):
            return renewmap_forecast.validate_scenario("s", {**self.SCENARIO, **changes})
        with self.assertRaisesRegex(ValueError, "given together"):
            invalid(ramp_up_future_from=None)
        with self.assertRaisesRegex(ValueError, "given together"):
            renewmap_forecast.validate_scenario(
                "s", {k: v for k, v in self.SCENARIO.items() if k != "ramp_up_future"})
        with self.assertRaisesRegex(ValueError, "non-empty list"):
            invalid(ramp_up_future=[])
        with self.assertRaisesRegex(ValueError, "must be a YYYY-MM-DD"):
            invalid(ramp_up_future_from="July 2026")
        with self.assertRaisesRegex(ValueError, "given together"):
            invalid(ramp_speed_schedule=[["2026-07-01", 1.2]])
        with self.assertRaisesRegex(ValueError, "given together"):
            invalid(ramp_speed_capacity_before="2026-07-01")
        for bad in (0, -1.0, True, float("inf"), "1.2"):
            with self.assertRaisesRegex(ValueError, "above 0", msg=repr(bad)):
                invalid(**self.speed(bad))
        with self.assertRaisesRegex(ValueError, "must be a YYYY-MM-DD"):
            invalid(ramp_speed_schedule=[["soon", 1.2]], ramp_speed_capacity_before="2026-07-01")
        with self.assertRaisesRegex(ValueError, r"\[date, speed\]"):
            invalid(ramp_speed_schedule=[[1.2]], ramp_speed_capacity_before="2026-07-01")
        with self.assertRaisesRegex(ValueError, "must increase"):
            invalid(ramp_speed_schedule=[["2026-07-01", 2], ["2026-01-01", 1]],
                    ramp_speed_capacity_before="2026-07-01")
        with self.assertRaisesRegex(ValueError, "non-empty list"):
            invalid(ramp_speed_schedule=[], ramp_speed_capacity_before="2026-07-01")
        validated = renewmap_forecast.validate_scenario("s", self.speed(1.2))
        from datetime import date
        self.assertEqual([(date(2026, 7, 1), 1.2)], validated["ramp_speed_schedule"])

    def test_straight_line_future_ramp(self):
        """ramp_up_future_years: 0% at the start, k / N after k of N years, 100% at N."""
        ramp = renewmap_forecast.LinearRamp(4)
        for years, share in ((-0.1, 0.0), (0.0, 0.0), (1.0, 0.25), (2.0, 0.5),
                             (3.0, 0.75), (4.0, 1.0), (9.0, 1.0)):
            self.assertAlmostEqual(share, renewmap_forecast.ramp_share(ramp, years), msg=years)
        scenario = {k: v for k, v in self.SCENARIO.items() if k != "ramp_up_future"}
        scenario["ramp_up_future_years"] = 4
        # Phase starts Jan 2027; Dec 2027 is month 11, mid-month 11.5 / 12 years in.
        months = self.monthly("2027-01-01", scenario, years=(2027, 2032))
        self.assertAlmostEqual(100 * (0.5 / 12) / 4, months["2027-01"], places=6)
        self.assertAlmostEqual(100 * (11.5 / 12) / 4, months["2027-12"], places=6)
        self.assertAlmostEqual(100 * (12.5 / 12) / 4, months["2028-01"], places=6)
        self.assertAlmostEqual(100.0, months["2031-01"], places=6)
        # Capacity before the future date still uses the newer ramp.
        before = self.monthly("2023-01-01", scenario, years=(2028, 2028))
        self.assertAlmostEqual(
            100 * renewmap_forecast.ramp_share(self.NEW, (60 + 0.5) / 12),
            before["2028-01"], places=5)

    def test_straight_line_ramp_validation(self):
        def scenario(**changes):
            base = {k: v for k, v in self.SCENARIO.items() if k != "ramp_up_future"}
            return {**base, "ramp_up_future_years": 6.5, **changes}
        validated = renewmap_forecast.validate_scenario("s", scenario())
        self.assertEqual(6.5, validated["ramp_up_future"].years)
        with self.assertRaisesRegex(ValueError, "not both"):
            renewmap_forecast.validate_scenario("s", scenario(ramp_up_future=[1.0]))
        with self.assertRaisesRegex(ValueError, "given together"):
            renewmap_forecast.validate_scenario("s", scenario(ramp_up_future_from=None))
        for bad in (0, -2, True, float("inf"), "6"):
            with self.assertRaisesRegex(ValueError, "above 0", msg=repr(bad)):
                renewmap_forecast.validate_scenario("s", scenario(ramp_up_future_years=bad))

    def test_scenario_without_the_new_keys_is_unchanged(self):
        scenario = {k: v for k, v in self.SCENARIO.items()
                    if k not in ("ramp_up_future", "ramp_up_future_from")}
        validated = renewmap_forecast.validate_scenario("s", scenario)
        self.assertIsNone(validated["ramp_up_future"])
        self.assertEqual([], validated["ramp_speed_schedule"])
        self.assertEqual(0, validated["construction_shift_months"])
        months = self.monthly("2027-01-01", scenario, years=(2028, 2028))
        # Jan 2028 is 12 months in, on the newer ramp.
        self.assertAlmostEqual(100 * renewmap_forecast.ramp_share(self.NEW, 12.5 / 12),
                               months["2028-01"], places=5)


class ConstructionShiftTests(unittest.TestCase):
    """``construction_shift_months`` moves dated under-construction phases."""
    SCENARIO = {
        "utilization": 1.0, "pue": 1.0, "project_probability": 1.0,
        "ramp_up": [0.5, 1.0],
        "status_probability": {"Operating": 1.0, "Construction": 1.0},
        "status_timing_years": {"Operating": "operating", "Construction": 1},
    }

    def first_month(self, phases, shift, frm="2026-10-01", as_of="2026-07-01"):
        from datetime import date
        as_of = date.fromisoformat(as_of) if as_of else None
        project = real_shape("A", "Data Centre", "Construction", "300")
        project["capacity_basis"] = "Facility load"
        project["capacity_phases"] = [
            {"phase": str(i), "capacity_mw": 100.0, "status": status,
             "first_operation_date": date.fromisoformat(day) if day else None}
            for i, (status, day) in enumerate(phases)]
        scenario = dict(self.SCENARIO)
        if shift is not None:
            scenario.update(construction_shift_months=shift, construction_shift_from=frm)
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", scenario, 2026, 2029, as_of=as_of)
        monthly = {row["month"]: row["average_demand_mw"] for row in result["monthly"]}
        first = next(month for month, mw in monthly.items() if mw > 0)
        return first, monthly

    def test_earlier_shift_cannot_start_before_the_snapshot_month(self):
        # Snapshot Dec 2026: six months earlier than Mar 2027 would be Sep 2026, and
        # construction_shift_from alone would allow Oct 2026 (already past). Floor: Dec.
        phase = [("under construction", "2027-03-01")]
        self.assertEqual("2026-12", self.first_month(phase, -6, as_of="2026-12-02")[0])
        # Enough room before the date: the shift applies in full.
        self.assertEqual("2027-01", self.first_month(
            [("under construction", "2027-07-01")], -6, as_of="2026-12-02")[0])

    def test_snapshot_floor_never_delays_a_phase(self):
        # Dated Nov 2026, before the Dec snapshot month but after construction_shift_from:
        # the earlier shift must leave it in Nov, not push it forward to Dec.
        phase = [("under construction", "2026-11-01")]
        self.assertEqual("2026-11", self.first_month(phase, -6, as_of="2026-12-02")[0])

    def test_snapshot_floor_leaves_later_shift_and_no_snapshot_alone(self):
        phase = [("under construction", "2027-03-01")]
        self.assertEqual("2028-03", self.first_month(phase, 12, as_of="2026-12-02")[0])
        # Without a snapshot date the floor is construction_shift_from, as before.
        self.assertEqual("2026-10", self.first_month(phase, -6, as_of=None)[0])

    def test_later_and_earlier(self):
        phase = [("under construction", "2027-03-01")]
        self.assertEqual("2027-03", self.first_month(phase, None)[0])
        self.assertEqual("2028-03", self.first_month(phase, 12)[0])
        # Six months earlier would be Sep 2026; floored at construction_shift_from.
        self.assertEqual("2026-10", self.first_month(phase, -6)[0])

    def test_only_dated_construction_after_the_date_moves(self):
        # A built phase and a phase dated before construction_shift_from stay put.
        phases = [("built", "2027-01-01"), ("under construction", "2026-08-01")]
        self.assertEqual(self.first_month(phases, None)[1], self.first_month(phases, 12)[1])

    def test_validation(self):
        def invalid(**changes):
            return renewmap_forecast.validate_scenario("s", {**self.SCENARIO, **changes})
        with self.assertRaisesRegex(ValueError, "given together"):
            invalid(construction_shift_months=6)
        with self.assertRaisesRegex(ValueError, "given together"):
            invalid(construction_shift_from="2026-10-01")
        for bad in (1.5, True, "6"):
            with self.assertRaisesRegex(ValueError, "whole number", msg=repr(bad)):
                invalid(construction_shift_months=bad, construction_shift_from="2026-10-01")
        with self.assertRaisesRegex(ValueError, "must be a YYYY-MM-DD"):
            invalid(construction_shift_months=6, construction_shift_from="later")


class FinancialYearTests(unittest.TestCase):
    def test_financial_year_boundaries(self):
        from datetime import date
        fy = renewmap_forecast.financial_year
        self.assertEqual(2026, fy(date(2025, 7, 1)))
        self.assertEqual(2026, fy(date(2026, 6, 30)))
        self.assertEqual(2027, fy(date(2026, 7, 1)))
        frac = renewmap_forecast.commissioning_availability_fraction
        self.assertEqual(1.0, frac(date(2025, 7, 1), 2026))
        self.assertAlmostEqual(1 / 12, frac(date(2026, 6, 1), 2026))
        self.assertAlmostEqual(8 / 12, frac(date(2026, 11, 1), 2027))
        self.assertEqual(1.0, frac(date(2025, 6, 1), 2026))

    def test_ramp_counts_financial_years(self):
        project = {"id": "P1", "capacity_mw": 100, "capacity_basis": "Facility load",
                   "commissioning_date": "2026-11-01"}
        scenario = {"utilization": 1.0, "pue": 1.0, "project_probability": 1.0,
                    "ramp_up": [0.5, 1.0]}
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", scenario, 2026, 2028)
        from datetime import date
        demand = [row["average_demand_mw"] for row in result["annual"]]
        # Opens Nov 2026 (FY2027): nothing in FY2026, then the ramp runs from
        # the opening month, not from a financial-year boundary.
        self.assertEqual(0.0, demand[0])
        for fy, value in zip((2027, 2028), demand[1:]):
            self.assertAlmostEqual(fy_mw(100, [0.5, 1.0], date(2026, 11, 1), fy), value, places=5)
        monthly = {m["month"]: m["average_demand_mw"] for m in result["monthly"]}
        # Opening month (t = 0.5/12): from 0.25 towards 0.5 at six months.
        self.assertAlmostEqual(100 * (0.25 + 0.5 * 0.5 / 12), monthly["2026-11"], places=5)
        # 12.5 months in: between 0.5 (6 months) and 1.0 (18 months).
        self.assertAlmostEqual(100 * (0.5 + 0.5 * (12.5 / 12 - 0.5)), monthly["2027-11"], places=5)
        self.assertAlmostEqual(100.0, monthly["2028-05"])

    def test_status_timing_counts_from_as_of_date(self):
        from datetime import date
        scenario = renewmap_forecast.DEFAULT_ASSUMPTIONS["scenarios"]["medium"]
        project = real_shape("B", "Data Centre", "Construction", "100")
        result = renewmap_forecast.calculate_project_forecast(
            project, "medium", scenario, 2026, 2030, as_of=date(2026, 11, 25))
        # Medium construction timing is 1 year after the as-of month.
        self.assertEqual("2027-11-01", result["commissioning_date"])
        self.assertEqual(0.0, result["annual"][1]["average_demand_mw"])  # FY2027

    def test_fractional_status_timing_is_used_not_dropped(self):
        import copy
        from datetime import date
        scenario = copy.deepcopy(renewmap_forecast.DEFAULT_ASSUMPTIONS["scenarios"]["medium"])
        scenario["status_timing_years"]["Construction"] = 0.5
        project = real_shape("B", "Data Centre", "Construction", "100")
        result = renewmap_forecast.calculate_project_forecast(
            project, "medium", scenario, 2026, 2030, as_of=date(2026, 11, 25))
        self.assertEqual("2027-05-01", result["commissioning_date"])
        self.assertGreater(result["annual"][2]["average_demand_mw"], 0.0)  # FY2028

    def test_invalid_status_timing_raises(self):
        import copy
        scenario = copy.deepcopy(renewmap_forecast.DEFAULT_ASSUMPTIONS["scenarios"]["medium"])
        for bad in (-1, "soon", True):
            scenario["status_timing_years"]["Construction"] = bad
            with self.assertRaises(ValueError):
                renewmap_forecast.validate_scenario("medium", scenario)

    def test_snapshot_file_name_gives_as_of_date(self):
        from datetime import date
        self.assertEqual(
            date(2026, 11, 25),
            renewmap_forecast.snapshot_as_of(Path("20261125T051346119885Z.json")))
        self.assertIsNone(renewmap_forecast.snapshot_as_of(Path("latest.json")))


class RealPayloadShapeTests(unittest.TestCase):
    def test_filter_keeps_only_data_centres(self):
        payload = {"projects": [
            real_shape("A", "Data Centre", "Operating", "10"),
            real_shape("B", "Solar PV", "Operating", "100"),
        ]}
        kept = renewmap_compare.filter_data_centres(payload)
        self.assertEqual(["A"], [p["id"] for p in kept["projects"]])

    def test_report_uses_real_field_names(self):
        payload = {"projects": [
            real_shape("A", "Data Centre", "Operating", "10"),
            real_shape("C", "Data Centre", "Abandoned", None, state="VIC"),
        ]}
        snap = renewmap_report.snapshot_report(payload, "s")
        self.assertEqual(10.0, snap["known_capacity_mw"])
        self.assertEqual(2, snap["region_counts"]["Sydney (SYD)"])
        self.assertEqual({"Council": 2}, snap["lga_counts"])
        self.assertEqual(1, snap["data_quality"]["missing_capacity"])

    def test_abandoned_is_cancellation_and_nested_field_change_is_traced(self):
        before = {"projects": [real_shape("A", "Data Centre", "Development", "10")]}
        after = {"projects": [real_shape("A", "Data Centre", "Abandoned", "10")]}
        after["projects"][0]["fields"].append({"field_key": "da_approval_prj", "value": "2025-01-01"})
        result = renewmap_compare.compare_projects(before, after, "b", "a")
        self.assertEqual(1, len(result["confirmed_cancellations"]))
        changed = {c["field"] for c in result["field_changes"][0]["changes"]}
        self.assertIn("fields.da_approval_prj", changed)

    def test_forecast_excludes_non_nem_projects(self):
        def project(pid, network):
            item = real_shape(pid, "Data Centre", "Operating", "10")
            item["network"] = network
            return item

        payload = {"projects": [
            project("N", "NEM"), project("W", "SWIS"),
            project("O", "Off-Grid"), project("U", None),
        ]}
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "overrides.csv"
            empty.write_text("project_id" + chr(10), encoding="utf-8")
            result = renewmap_forecast.build_forecast(
                payload, renewmap_forecast.DEFAULT_ASSUMPTIONS, 2026, 2027, empty)
        names = {p["identity"] for p in result["projects"]}
        self.assertEqual({"id:N", "id:U"}, names)
        self.assertEqual(
            {"id:W", "id:O"},
            {p["identity"] for p in result["excluded_non_nem_projects"]})

    def test_small_operating_unlabelled_capacity_is_inferred_it_load(self):
        from manual_overrides import project_capacity_basis
        small = real_shape("S", "Data Centre", "Operating", "5")
        large = real_shape("L", "Data Centre", "Operating", "50")
        dev = real_shape("D", "Data Centre", "Development", "5")
        self.assertEqual("IT load (inferred)", project_capacity_basis(small))
        self.assertEqual("Unclassified", project_capacity_basis(large))
        self.assertEqual("Unclassified", project_capacity_basis(dev))
        explicit = {**large, "capacity_basis": "Facility load"}
        self.assertEqual("Facility load", project_capacity_basis(explicit))
        scenario = renewmap_forecast.DEFAULT_ASSUMPTIONS["scenarios"]["medium"]
        result = renewmap_forecast.calculate_project_forecast(
            small, "medium", scenario, 2026, 2026)
        self.assertEqual("inferred_it_load", result["capacity_type"])
        self.assertIn("inferred_capacity_basis", result["issues"])
        # 5 MW IT * 1.35 PUE * 0.75 utilisation
        self.assertAlmostEqual(5 * 1.35 * 0.75, result["annual"][0]["average_demand_mw"])

    def test_da_dates_only_delay_ramp_start(self):
        scenario = renewmap_forecast.DEFAULT_ASSUMPTIONS["scenarios"]["medium"]

        def dev(**da):
            project = real_shape("A", "Data Centre", "Development", "100")
            for key, value in da.items():
                project["fields"].append({"field_key": key, "value": value})
            return renewmap_forecast.calculate_project_forecast(
                project, "medium", scenario, 2026, 2035)

        # Status assumption (start of FY2026 + 3y = 2028-07-01) is later than
        # approval 2025 + 2y build.
        early = dev(da_approval_prj="2025-01-01T00:00:00.000Z")
        self.assertEqual("2028-07-01", early["commissioning_date"])
        self.assertEqual("status_assumption", early["commissioning_date_source"])
        # Approval in 2028 + 2y build pushes the start to 2030-01-01.
        late = dev(da_approval_prj="2028-01-01T00:00:00.000Z")
        self.assertEqual("2030-01-01", late["commissioning_date"])
        self.assertEqual("da_inferred", late["commissioning_date_source"])
        # Submission only: +1.5y approval +2y build.
        sub = dev(da_submission_prj="2028-01-01T00:00:00.000Z")
        self.assertEqual("2031-07-01", sub["commissioning_date"])
        # An explicit commissioning date always wins.
        explicit = real_shape("A", "Data Centre", "Development", "100")
        explicit["commissioning_date"] = "2027-01-01"
        explicit["fields"].append({"field_key": "da_approval_prj", "value": "2030-01-01"})
        result = renewmap_forecast.calculate_project_forecast(
            explicit, "medium", scenario, 2026, 2035)
        self.assertEqual("2027-01-01", result["commissioning_date"])

    def test_status_timing_fallback_and_exclusion(self):
        scenario = renewmap_forecast.DEFAULT_ASSUMPTIONS["scenarios"]["medium"]
        op = renewmap_forecast.calculate_project_forecast(
            real_shape("A", "Data Centre", "Operating", "100"), "medium", scenario, 2026, 2026)
        # unclassified is modelled as facility load: 100 MW * 0.75 util
        self.assertAlmostEqual(75.0, op["annual"][0]["average_demand_mw"])
        self.assertEqual("status_assumption", op["commissioning_date_source"])
        dev = renewmap_forecast.calculate_project_forecast(
            real_shape("B", "Data Centre", "Development", "100"), "medium", scenario, 2026, 2030)
        self.assertEqual("2028-07-01", dev["commissioning_date"])
        self.assertEqual(0.0, dev["annual"][2]["average_demand_mw"])
        gone = renewmap_forecast.calculate_project_forecast(
            real_shape("C", "Data Centre", "Abandoned", "100"), "medium", scenario, 2026, 2030)
        self.assertIn("excluded_status", gone["issues"])
        self.assertEqual([], gone["annual"])


class ManualOverrideTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.overrides = self.root / "manual_overrides.csv"
        self.overrides.write_text(
            "project_id,capacity_mw,rez,aemo_rez,aemo_sub_region,state,council_area,"
            "network,commissioning_date,notes\n"
            "P1,25,Q1,Central West Orana,New South Wales (NNSW),NSW,Example LGA,"
            "NEM,2028-01-01,Analyst correction\n",
            encoding="utf-8",
        )

    def test_prepopulation_includes_missing_capacity_and_approved_da_without_approval(self):
        from manual_overrides import needs_manual_override, prepopulated_rows

        missing_capacity = {
            "id": "P1",
            "technology": "Data Centre",
            "project_name": "Missing capacity",
            "project_status": "Development",
            "da_status": "Not Submitted",
            "state": "NSW",
            "council_area": "Test",
            "network": "NEM",
            "rez": "Q1",
            "postcode": "2000",
            "aemo_rez": "Central West Orana",
            "commissioning_date": "2028-01-01",
        }
        approved_missing_approval = {
            "id": "P2",
            "technology": "Data Centre",
            "project_name": "Approved without datetime",
            "project_status": "Development",
            "da_status": "Approved",
            "project_size_mw": 10,
            "state": "NSW",
            "council_area": "Test",
            "network": "NEM",
            "rez": "Q1",
            "postcode": "2000",
            "aemo_rez": "Central West Orana",
            "commissioning_date": "2028-01-01",
            "fields": [],
        }

        self.assertTrue(needs_manual_override(missing_capacity))
        self.assertTrue(needs_manual_override(approved_missing_approval))
        rows = prepopulated_rows({"projects": [missing_capacity, approved_missing_approval]})
        self.assertEqual({"P1", "P2"}, {row["project_id"] for row in rows})

    def test_prepopulation_lists_capacity_with_unclassified_load_basis(self):
        from manual_overrides import prepopulated_rows

        project = {
            "id": "P1",
            "technology": "Data Centre",
            "project_name": "Unclassified capacity",
            "project_status": "Development",
            "da_status": "Assessment",
            "network": "NEM",
            "state": "NSW",
            "region": "Sydney",
            "council_area": "Example",
            "project_size_mw": 100,
        }

        rows = prepopulated_rows({"projects": [project]})

        self.assertEqual(1, len(rows))
        self.assertEqual("", rows[0]["capacity_basis"])

    def test_prepopulation_requires_actual_start_date_for_operating_projects(self):
        from manual_overrides import needs_manual_override, prepopulated_rows

        project = {
            "id": "P1",
            "technology": "Data Centre",
            "project_name": "Operating project",
            "project_status": "Operating",
            "da_status": "Not Submitted",
            "project_size_mw": 10,
            "capacity_basis": "Facility load",
            "state": "NSW",
            "region": "Sydney, Newcastle & Wollongong (SNW)",
            "council_area": "Sydney",
            "network": "NEM",
        }

        self.assertTrue(needs_manual_override(project))
        rows = prepopulated_rows({"projects": [project]})
        self.assertEqual("", rows[0]["existing_commissioning_date"])

        project["commissioning_date"] = "2021-06-15"
        self.assertFalse(needs_manual_override(project))

    def test_prepopulation_shows_existing_commissioning_date_as_context(self):
        from manual_overrides import prepopulated_rows

        project = {
            "id": "P1",
            "technology": "Data Centre",
            "project_name": "Operating project",
            "project_status": "Operating",
            "da_status": "Not Submitted",
            "state": "NSW",
            "region": "Sydney, Newcastle & Wollongong (SNW)",
            "council_area": "Sydney",
            "network": "NEM",
            "operation_date": "2021-06-15T00:00:00.000Z",
        }

        row = prepopulated_rows({"projects": [project]})[0]
        self.assertEqual("2021-06-15", row["existing_commissioning_date"])

    def test_prepopulation_preserves_existing_manual_values(self):
        from manual_overrides import write_prepopulated_overrides

        path = self.root / "manual_overrides.csv"
        path.write_text(
            "project_id,capacity_mw,capacity_basis,notes\n"
            "P1,12,Facility load,Analyst value\n",
            encoding="utf-8",
        )
        payload = {"projects": [{
            "id": "P1",
            "technology": "Data Centre",
            "project_name": "Needs review",
            "project_status": "Development",
            "da_status": "Not Submitted",
        }]}

        write_prepopulated_overrides(payload, path)

        with path.open(encoding="utf-8-sig", newline="") as handle:
            row = next(csv.DictReader(handle))
        self.assertEqual("12", row["capacity_mw"])
        self.assertEqual("Facility load", row["capacity_basis"])
        self.assertEqual("Analyst value", row["notes"])

    def tearDown(self):
        self.temp.cleanup()

    def test_overrides_are_used_in_reports_and_forecasts_without_mutating_source(self):
        project = {
            "id": "P1",
            "technology": "Data Centre",
            "project_status": "Development",
            "project_size_mw": None,
            "state": "VIC",
            "region": "Original region",
            "rez": "Original REZ",
        }
        payload = {"projects": [project]}
        snapshot_path = self.root / "snapshot.json"
        snapshot_path.write_text(json.dumps(payload), encoding="utf-8")

        report = renewmap_report.build_report(
            [snapshot_path], overrides_path=self.overrides
        )
        snapshot = report["snapshots"][0]
        self.assertEqual(25.0, snapshot["known_capacity_mw"])
        self.assertEqual({"Q1": 1}, snapshot["rez_counts"])
        self.assertEqual({"Q1": 25.0}, snapshot["known_capacity_by_rez_mw"])
        self.assertEqual({"New South Wales (NNSW)": 1}, snapshot["region_counts"])
        self.assertEqual({"Central West Orana": 1}, snapshot["aemo_rez_counts"])
        self.assertEqual(1, report["manual_overrides"]["matched_latest"])
        outputs = renewmap_report.save_report(report, self.root / "reports")
        self.assertIn("capacity_rez", outputs)
        self.assertEqual(
            "value,known_capacity_mw\nQ1,25.0\n",
            outputs["capacity_rez"].read_text(encoding="utf-8"),
        )

        forecast = renewmap_forecast.build_forecast(
            payload,
            renewmap_forecast.DEFAULT_ASSUMPTIONS,
            2028,
            2028,
            overrides_path=self.overrides,
        )
        medium = next(
            row for row in forecast["projects"]
            if row["scenario"] == "medium"
        )
        self.assertEqual(25.0, medium["capacity_mw"])
        self.assertEqual("2028-01-01", medium["commissioning_date"])
        self.assertEqual("VIC", project["state"])
        self.assertEqual("Original region", project["region"])
        self.assertIsNone(project["project_size_mw"])

    def test_registered_it_load_basis_is_used_by_reports_and_forecasts(self):
        self.overrides.write_text(
            "project_id,capacity_basis\nP1,IT load\n",
            encoding="utf-8",
        )
        project = {
            "id": "P1",
            "technology": "Data Centre",
            "project_status": "Operating",
            "project_size_mw": 100,
            "network": "NEM",
        }
        payload = {"projects": [project]}

        snapshot_path = self.root / "snapshot.json"
        snapshot_path.write_text(json.dumps(payload), encoding="utf-8")
        report = renewmap_report.build_report(
            [snapshot_path], overrides_path=self.overrides
        )
        snapshot = report["snapshots"][0]
        self.assertEqual(100.0, snapshot["known_capacity_by_basis_mw"]["IT load"])
        outputs = renewmap_report.save_report(report, self.root / "reports")
        with outputs["capacity_load_basis"].open(encoding="utf-8", newline="") as handle:
            basis_rows = list(csv.DictReader(handle))
        self.assertEqual("IT load", basis_rows[0]["capacity_basis"])
        self.assertEqual("100.0", basis_rows[0]["known_capacity_mw"])

        forecast = renewmap_forecast.build_forecast(
            payload,
            renewmap_forecast.DEFAULT_ASSUMPTIONS,
            2026,
            2026,
            overrides_path=self.overrides,
        )
        medium = next(row for row in forecast["projects"] if row["scenario"] == "medium")
        self.assertEqual("IT load", medium["capacity_basis"])
        self.assertEqual("explicit_it_load", medium["capacity_type"])
        self.assertAlmostEqual(101.25, medium["annual"][0]["average_demand_mw"])

    def test_unclassified_capacity_basis_is_reported_as_review_issue(self):
        project = {
            "id": "P1",
            "technology": "Data Centre",
            "project_status": "Operating",
            "project_size_mw": 100,
            "commissioning_date": "2020-01-01",
        }
        result = renewmap_forecast.calculate_project_forecast(
            project,
            "medium",
            renewmap_forecast.DEFAULT_ASSUMPTIONS["scenarios"]["medium"],
            2026,
            2026,
        )
        self.assertIn("unclassified_capacity_basis", result["issues"])

    def test_invalid_capacity_basis_is_rejected(self):
        self.overrides.write_text(
            "project_id,capacity_basis\nP1,unknown\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "capacity_basis must be one of"):
            renewmap_forecast.load_overrides(self.overrides)

    def test_excel_day_first_dates_are_accepted(self):
        self.overrides.write_text(
            "project_id,commissioning_date,da_approval_date\n"
            "P1,1/07/2018,25/12/2024\n"
            "P2,2026-03-01,\n",
            encoding="utf-8",
        )
        overrides = renewmap_forecast.load_overrides(self.overrides)
        self.assertEqual(overrides["P1"]["commissioning_date"], "2018-07-01")
        self.assertEqual(overrides["P1"]["da_approval_prj"], "2024-12-25")
        self.assertEqual(overrides["P2"]["commissioning_date"], "2026-03-01")

    def test_invalid_slash_date_is_rejected(self):
        self.overrides.write_text(
            "project_id,commissioning_date\nP1,07/25/2018\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "D/MM/YYYY"):
            renewmap_forecast.load_overrides(self.overrides)

    def test_report_flags_overrides_when_renewmap_has_values(self):
        self.overrides.write_text(
            "project_id,capacity_mw,da_approval_date,commissioning_date,state,council_area\n"
            "P1,25,2025-01-02,2028-01-01,NSW,Old council\n",
            encoding="utf-8",
        )
        snapshot_path = self.root / "snapshot.json"
        snapshot_path.write_text(json.dumps({"projects": [{
            "id": "P1",
            "technology": "Data Centre",
            "project_name": "Alpha",
            "project_status": "Development",
            "da_status": "Approved",
            "project_size_mw": "30",
            "operation_date": "2028-01-01T00:00:00.000Z",
            "state": "NSW",
            "fields": [{
                "field_key": "da_approval_prj",
                "value": "2025-01-02T00:00:00.000Z",
            }],
        }]}), encoding="utf-8")

        report = renewmap_report.build_report(
            [snapshot_path], overrides_path=self.overrides
        )
        updates = {
            row["field"]: row
            for row in report["manual_override_source_updates"]
        }

        self.assertEqual({"capacity_mw", "da_approval_date", "commissioning_date", "state"}, set(updates))
        self.assertEqual("review_difference", updates["capacity_mw"]["recommended_action"])
        self.assertFalse(updates["capacity_mw"]["values_match"])
        self.assertEqual("clear_override", updates["da_approval_date"]["recommended_action"])
        self.assertTrue(updates["da_approval_date"]["values_match"])
        self.assertNotIn("council_area", updates)

        outputs = renewmap_report.save_report(report, self.root / "reports")
        self.assertIn("manual_override_source_updates", outputs)
        with outputs["manual_override_source_updates"].open(
            encoding="utf-8", newline=""
        ) as handle:
            csv_rows = list(csv.DictReader(handle))
        self.assertEqual(4, len(csv_rows))

    def test_duplicate_project_ids_are_rejected(self):
        self.overrides.write_text(
            "project_id,capacity_mw\nP1,10\nP1,20\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "duplicates project_id"):
            renewmap_forecast.build_forecast(
                {"projects": []},
                renewmap_forecast.DEFAULT_ASSUMPTIONS,
                2028,
                2028,
                overrides_path=self.overrides,
            )

    def test_invalid_manual_capacity_is_rejected(self):
        self.overrides.write_text(
            "project_id,capacity_mw\nP1,-1\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "non-negative"):
            renewmap_report.build_report(
                [self.root / "unused.json"], overrides_path=self.overrides
            )

    def test_da_timestamp_overrides_update_nested_fields(self):
        self.overrides.write_text(
            "project_id,da_submission_date,da_approval_date\n"
            "P1,2025-02-01,2025-08-15\n",
            encoding="utf-8",
        )
        project = {
            "id": "P1",
            "technology": "Data Centre",
            "fields": [],
        }
        payload = renewmap_forecast.apply_overrides(
            {"projects": [project]},
            renewmap_forecast.load_overrides(self.overrides),
        )
        updated = payload["projects"][0]
        nested = {
            entry["field_key"]: entry["value"]
            for entry in updated["fields"]
        }
        self.assertEqual("2025-02-01", nested["da_submission_prj"])
        self.assertEqual("2025-08-15", nested["da_approval_prj"])


class MonthlyAndTimingTests(unittest.TestCase):
    SCENARIO = {
        "utilization": 1.0, "pue": 1.0, "project_probability": 1.0,
        "ramp_up": [1.0],
        "status_probability": {"Operating": 1.0, "Construction": 1.0},
        "status_timing_years": {"Operating": "operating", "Construction": 1,
                                "Development": 3},
        "maturity_probability": {"advanced": 0.5, "progressing": 0.25,
                                 "early": 0.1, "stalled": 0.0},
        "maturity_delay_years": {"advanced": 0, "progressing": 1, "early": 2},
        "da_status_maturity": {"Approved": "advanced", "Assessment": "progressing",
                               "Not Submitted": "early"},
    }

    def development(self, submitted):
        from datetime import date
        project = real_shape("D", "Data Centre", "Development", "100")
        project.update(capacity_basis="Facility load", da_status="Assessment",
                       fields=[{"field_key": "da_submission_prj", "value": submitted}])
        return renewmap_forecast.calculate_project_forecast(
            project, "manual", self.SCENARIO, 2027, 2033, as_of=date(2026, 12, 1))

    def test_ramp_share_keeps_annual_averages(self):
        share = renewmap_forecast.ramp_share
        ramp = [1 / 6, 2 / 6, 3 / 6, 4 / 6, 5 / 6, 1.0]
        # A linear 6-year ramp is the line (t + 0.5) / 6, full at 5.5 years.
        self.assertEqual(0.0, share(ramp, -0.1))
        self.assertAlmostEqual(1 / 12, share(ramp, 0))
        self.assertAlmostEqual(2 / 6, share(ramp, 1.5))
        self.assertAlmostEqual(5.9 / 6, share(ramp, 5.4))
        self.assertAlmostEqual(1.0, share(ramp, 5.5))
        self.assertAlmostEqual(1.0, share(ramp, 40))
        # Each operating year averages its listed share, as in an annual model,
        # except the last, which caps at mature load half way through (0.979).
        means = [sum(share(ramp, year + (k + 0.5) / 12) for k in range(12)) / 12
                 for year in range(6)]
        for year in range(5):
            self.assertAlmostEqual(ramp[year], means[year])
        self.assertAlmostEqual(1 - 0.5 / 24, means[5])

    def test_da_floor_is_not_added_to_the_maturity_delay(self):
        # Lodged Nov 2026: approval May 2028 (+1.5), build to May 2030 (+2).
        # Status timing Dec 2029 + 1 year progressing delay = Dec 2030, which is
        # later, so it applies. Before the fix the delay was added to May 2030.
        result = self.development("2026-11-15")
        self.assertEqual("2030-12-01", result["commissioning_date"])
        self.assertEqual("status_assumption", result["commissioning_date_source"])

    def test_da_floor_applies_when_later_than_the_delayed_date(self):
        # Lodged Dec 2027 (future-dated): floor Jun 2029 + 2 = Jun 2031 > Dec 2030.
        result = self.development("2027-12-15")
        self.assertEqual("2031-06-01", result["commissioning_date"])
        self.assertEqual("da_inferred", result["commissioning_date_source"])

    def test_planned_phase_maturity_replaces_the_project_rating(self):
        from datetime import date
        project = real_shape("A", "Data Centre", "Construction", "100")
        project.update(capacity_basis="Facility load", da_status="Approved")
        project["capacity_phases"] = [
            {"phase": "approved", "capacity_mw": 60.0, "status": "planned",
             "first_operation_date": None, "maturity": None},
            {"phase": "uplift", "capacity_mw": 40.0, "status": "planned",
             "first_operation_date": None, "maturity": "early"}]
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", self.SCENARIO, 2027, 2033, as_of=date(2026, 12, 1))
        phases = {p["phase"]: (p["probability"], p["commissioning_date"]) for p in result["phases"]}
        self.assertEqual((0.5, "2029-12-01"), phases["approved"])
        self.assertEqual((0.1, "2031-12-01"), phases["uplift"])

    def test_phase_loader_reads_maturity_for_planned_phases_only(self):
        from manual_overrides import load_capacity_phases
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "phases.csv"
        path.write_text("project_id,capacity_mw,status,maturity\nA,10,planned,Early\n",
                        encoding="utf-8")
        self.assertEqual("early", load_capacity_phases(path)["A"][0]["maturity"])
        path.write_text("project_id,capacity_mw,first_operation_date,status,maturity\n"
                        "A,10,1/07/2020,built,early\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "planned phases only"):
            load_capacity_phases(path)

    def test_new_capacity_utilisation_applies_from_its_date(self):
        from datetime import date
        scenario = {**self.SCENARIO, "utilization": 0.5,
                    "utilization_new": 0.6, "utilization_new_from": "2026-07-01"}
        project = real_shape("A", "Data Centre", "Operating", "100")
        project["capacity_basis"] = "Facility load"
        project["capacity_phases"] = [
            {"phase": "old", "capacity_mw": 50.0, "status": "built",
             "first_operation_date": date(2020, 7, 1)},
            {"phase": "new", "capacity_mw": 50.0, "status": "built",
             "first_operation_date": date(2026, 7, 1)}]
        result = renewmap_forecast.calculate_project_forecast(
            project, "manual", scenario, 2029, 2029)
        self.assertAlmostEqual(50 * 0.5 + 50 * 0.6, result["annual"][0]["average_demand_mw"])
        with self.assertRaisesRegex(ValueError, "given together"):
            renewmap_forecast.validate_scenario("s", {**self.SCENARIO, "utilization_new": 0.6})

    def test_new_capacity_pue_applies_to_it_load_from_its_date_only(self):
        from datetime import date
        scenario = {**self.SCENARIO, "pue": 1.35, "pue_new": 1.45, "pue_new_from": "2026-07-01"}

        def demand(basis, start):
            project = real_shape("A", "Data Centre", "Operating", "100")
            project["capacity_basis"] = basis
            project["capacity_phases"] = [
                {"phase": "1", "capacity_mw": 100.0, "status": "built",
                 "first_operation_date": start}]
            result = renewmap_forecast.calculate_project_forecast(
                project, "manual", scenario, 2030, 2030)
            return result["annual"][0]["average_demand_mw"]

        self.assertAlmostEqual(145.0, demand("IT load", date(2026, 7, 1)))
        self.assertAlmostEqual(135.0, demand("IT load", date(2026, 6, 1)))
        # Grid-rated (facility) capacity is capped: a higher PUE does not add load.
        self.assertAlmostEqual(100.0, demand("Facility load", date(2026, 7, 1)))
        with self.assertRaisesRegex(ValueError, "given together"):
            renewmap_forecast.validate_scenario("s", {**self.SCENARIO, "pue_new": 1.45})

    def test_monthly_totals_by_region_sum_to_the_annual_total(self):
        from datetime import date
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        overrides = Path(temp.name) / "overrides.csv"
        overrides.write_text("project_id\n", encoding="utf-8")
        phases = Path(temp.name) / "phases.csv"
        phases.write_text("project_id,capacity_mw\n", encoding="utf-8")
        projects = []
        for pid, state in (("A", "ACT"), ("B", "VIC"), ("C", "")):
            project = real_shape(pid, "Data Centre", "Operating", "10", state=state)
            project.update(capacity_basis="Facility load", commissioning_date="2025-11-01")
            projects.append(project)
        forecast = renewmap_forecast.build_forecast(
            {"projects": projects}, {"scenarios": {"manual": self.SCENARIO}},
            2026, 2027, overrides, date(2026, 12, 1), phases)
        months = forecast["monthly_totals"]["manual"]
        self.assertEqual(24, len(months["NEM"]))
        self.assertAlmostEqual(10 * (0.5 + 0.5 / 12), months["NSW"]["2025-11"]["average_demand_mw"], places=5)
        self.assertAlmostEqual(months["NSW"]["2026-03"]["demand_mwh"],
                               months["Other"]["2026-03"]["demand_mwh"])
        fy26 = sum(v["demand_mwh"] for m, v in months["NEM"].items() if "2025-07" <= m <= "2026-06")
        self.assertAlmostEqual(forecast["annual_totals"]["manual"]["2026"]["annual_demand_mwh"],
                               fy26, places=3)
        out = Path(temp.name) / "out"
        paths = renewmap_forecast.save_forecast(forecast, out, project_months=True)
        with paths["monthly_totals"].open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual({"NEM", "NSW", "VIC", "QLD", "SA", "TAS", "Other"},
                         {row["region"] for row in rows})
        self.assertEqual("2026", next(r for r in rows if r["month"] == "2025-07")["financial_year"])
        self.assertTrue(paths["project_month"].exists())
        self.assertNotIn("project_monthly", json.loads((out / "forecast.json").read_text("utf-8")))


if __name__ == "__main__":
    unittest.main()
