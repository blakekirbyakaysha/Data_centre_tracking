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
        "commissioning_date": "2027-07-01",
        }
        scenario = {
        "it_load_fraction": 0.5,
        "utilization": 1.0,
        "pue": 2.0,
        "project_probability": 1.0,
        "ramp_up": [1.0],
        }

        result = renewmap_forecast.calculate_project_forecast(
        project, "manual", scenario, 2027, 2028
        )

        self.assertEqual(2027, result["annual"][0]["year"])
        self.assertAlmostEqual(
        100.0 * 0.5 * 2.0 * (13 - 7) / 12.0,
        result["annual"][0]["average_demand_mw"],
        )
        self.assertEqual(100.0, result["annual"][1]["average_demand_mw"])
        self.assertEqual([], result["issues"])

    def test_explicit_it_load_does_not_apply_it_load_fraction(self):
        project = {
        "id": "P1",
        "it_load_mw": 40,
        "commissioning_year": 2026,
        }
        scenario = {
        "it_load_fraction": 0.1,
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
                "commissioning_date": "2026-01-01",
            },
            {
                "id": "P2",
                "it_load_mw": 10,
                "commissioning_date": "2026-01-01",
            },
        ]
        }
        assumptions = {
        "units": {},
        "scenarios": {
            "medium": {
                "it_load_fraction": 1.0,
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


def real_shape(pid, tech, status, mw, state="NSW", sub_region="Sydney (SYD)"):
    return {
        "id": pid, "project_name": f"Project {pid}", "technology": tech,
        "project_type": "load", "project_status": status, "project_size_mw": mw,
        "state": state, "council_area": "Council",
        "fields": [{"field_key": "aemo_sub_region_prj", "value": [sub_region]}],
    }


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

    def test_status_timing_fallback_and_exclusion(self):
        scenario = renewmap_forecast.DEFAULT_ASSUMPTIONS["scenarios"]["medium"]
        op = renewmap_forecast.calculate_project_forecast(
            real_shape("A", "Data Centre", "Operating", "100"), "medium", scenario, 2026, 2026)
        # 100 MW * 0.6 IT * 1.35 PUE * 0.75 util * probability 1.0 * ramp 1.0
        self.assertAlmostEqual(60.75, op["annual"][0]["average_demand_mw"])
        self.assertEqual("status_assumption", op["commissioning_date_source"])
        dev = renewmap_forecast.calculate_project_forecast(
            real_shape("B", "Data Centre", "Development", "100"), "medium", scenario, 2026, 2030)
        self.assertEqual("2029-07-01", dev["commissioning_date"])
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

    def test_prepopulation_ignores_optional_locations_and_status_timing_fallback(self):
        from manual_overrides import needs_manual_override

        project = {
            "id": "P1",
            "technology": "Data Centre",
            "project_name": "Operating project",
            "project_status": "Operating",
            "da_status": "Not Submitted",
            "project_size_mw": 10,
            "state": "NSW",
            "region": "Sydney, Newcastle & Wollongong (SNW)",
            "council_area": "Sydney",
            "network": "NEM",
        }

        self.assertFalse(needs_manual_override(project))

    def test_prepopulation_preserves_existing_manual_values(self):
        from manual_overrides import write_prepopulated_overrides

        path = self.root / "manual_overrides.csv"
        path.write_text(
            "project_id,capacity_mw,notes\nP1,12,Analyst value\n",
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


if __name__ == "__main__":
    unittest.main()
