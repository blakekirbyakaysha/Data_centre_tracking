"""Tests for import_review_decisions.py (workbook "Your decision" -> review CSVs)."""
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path

from openpyxl import Workbook

import import_review_decisions as rd

HEADER = ["Rank", "Effort", "Priority", "Type", "Project", rd.DECISION_COL, rd.NOTE_COL, "Ref",
          rd.GEN_DECISION_COL, rd.GEN_NOTE_COL]
TODAY = date(2026, 12, 5)


def write_wb(path: Path, stamp: str, rows):
    """rows: (ref, decision, note, gen_decision, gen_note)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Your actions"
    ws.append(HEADER)
    for i, (ref, dec, note, gdec, gnote) in enumerate(rows, start=1):
        ws.append([i, "1 Decide", "A", "Decide proposal", "P", dec or None, note or None, ref, gdec or None, gnote or None])
    notes = wb.create_sheet("Notes")
    notes.append(["Near-term project review list", ""])
    notes.append(["Generated", stamp])
    wb.save(path)


def bump_mtime(path: Path, seconds=10):
    st = path.stat()
    os.utime(path, (st.st_atime, st.st_mtime + seconds))


class ImportDecisionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.props, self.issues, self.state = d / "p.csv", d / "i.csv", d / "state.json"
        self.wb = d / "near_term_review_list.xlsx"
        self.props.write_bytes(
            b"\xef\xbb\xbfproposal_id,project,decision,decision_note\n"
            b"A-01,Alpha,,\nA-02,Beta,,\n")
        self.issues.write_text("issue_id,project,owner,status\nI001,Gamma,You,open\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_import(self, *wbs):
        return rd.import_decisions(list(wbs) or [self.wb], self.props, self.issues, self.state, TODAY)

    def rows(self, path):
        return {r.get("proposal_id") or r.get("issue_id"): r for r in rd.read_csv_rows(path)[1]}

    def test_changed_cells_imported_unchanged_ignored(self):
        write_wb(self.wb, "2026-12-05 09:00:00",
                 [("A-01", "Agree with Claude", "", "", ""), ("A-02", "", "", "", ""),
                  ("I001", "done (see note)", "MW is 40", "", "")])
        changes, warnings = self.run_import()
        self.assertEqual(warnings, [])
        self.assertEqual(len(changes), 2)
        p = self.rows(self.props)
        self.assertEqual(p["A-01"]["decision"], "agree with Claude")  # canonical case
        self.assertEqual(p["A-01"]["decided_on"], "2026-12-05")
        self.assertEqual(p["A-01"]["applied_on"], "")
        self.assertEqual(p["A-02"]["decision"], "")
        i = self.rows(self.issues)
        self.assertEqual((i["I001"]["decision"], i["I001"]["decision_note"]), ("done (see note)", "MW is 40"))
        self.assertTrue(self.props.read_bytes().startswith(b"\xef\xbb\xbf"))  # BOM preserved
        self.assertNotIn(b"\r\n", self.issues.read_bytes())                  # LF line endings
        self.assertFalse(self.issues.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_reimport_of_unsaved_workbook_is_noop(self):
        write_wb(self.wb, "s1", [("A-01", "defer", "", "", "")])
        self.run_import()
        changes, _ = self.run_import()
        self.assertEqual(changes, [])

    def test_old_workbook_does_not_override_later_csv_change(self):
        write_wb(self.wb, "s1", [("A-01", "defer", "", "", "")])
        self.run_import()
        # Decision later changed in chat (Claude edits the CSV directly).
        f, rows, bom = rd.read_csv_rows(self.props)
        rows[0]["decision"] = "keep model as is"
        rd.write_csv_rows(self.props, f, rows, bom)
        # The same workbook is saved again without touching that row.
        write_wb(self.wb, "s1", [("A-01", "defer", "", "", "")])
        bump_mtime(self.wb)
        changes, _ = self.run_import()
        self.assertEqual(changes, [])
        self.assertEqual(self.rows(self.props)["A-01"]["decision"], "keep model as is")

    def test_fresh_build_uses_generated_baseline(self):
        write_wb(self.wb, "s1", [("A-01", "defer", "", "", "")])
        self.run_import()
        rd.forget_workbook(self.wb, self.state)
        # Rebuilt: generated value is defer; user changes to agree.
        write_wb(self.wb, "s2", [("A-01", "agree with Claude", "", "defer", "")])
        bump_mtime(self.wb)
        changes, _ = self.run_import()
        self.assertEqual(len(changes), 1)
        self.assertEqual(self.rows(self.props)["A-01"]["decision"], "agree with Claude")

    def test_later_workbook_wins(self):
        older = self.wb.with_name("near_term_review_list_20261205_090000.xlsx")
        write_wb(older, "s1", [("A-01", "defer", "", "", "")])
        write_wb(self.wb, "s2", [("A-01", "keep model as is", "", "", "")])
        bump_mtime(self.wb)
        self.run_import(older, self.wb)
        self.assertEqual(self.rows(self.props)["A-01"]["decision"], "keep model as is")

    def test_invalid_value_and_unknown_ref_warn(self):
        write_wb(self.wb, "s1", [("A-01", "maybe", "", "", ""), ("A-99", "defer", "", "", ""),
                                 ("I001", "agree with Claude", "", "", "")])  # proposal choice on an issue
        changes, warnings = self.run_import()
        self.assertEqual(changes, [])
        self.assertEqual(len(warnings), 3)
        self.assertEqual(self.rows(self.props)["A-01"]["decision"], "")

    def test_clearing_a_decision(self):
        write_wb(self.wb, "s1", [("A-01", "defer", "", "", "")])
        self.run_import()
        rd.forget_workbook(self.wb, self.state)
        write_wb(self.wb, "s2", [("A-01", "", "", "defer", "")])
        bump_mtime(self.wb)
        self.run_import()
        r = self.rows(self.props)["A-01"]
        self.assertEqual((r["decision"], r["decided_on"]), ("", ""))

    def test_old_workbook_without_decision_columns_is_ignored(self):
        wb = Workbook()
        wb.active.title = "Your actions"
        wb.active.append(["Rank", "Ref", "Record in"])
        wb.active.append([1, "A-01", "x"])
        wb.save(self.wb)
        changes, warnings = self.run_import()
        self.assertEqual((changes, warnings), ([], []))


if __name__ == "__main__":
    unittest.main()
