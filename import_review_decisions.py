#!/usr/bin/env python3
"""Copy the user's decisions from the review workbook's "Your actions" sheet into the CSVs.

The user fills in "Your decision" (drop-down) and "Your note" on the "Your actions" sheet of
outputs/near_term_review/near_term_review_list.xlsx and saves. This script writes them to
data/review_proposals.csv (proposal rows, Ref A-xx) and data/review_issues.csv (issue rows,
Ref Ixxx) as decision / decision_note / decided_on. Claude then applies the decisions.

Only cells the user changed are imported: each row carries hidden "(generated ...)" columns
holding what the builder wrote, and a state file remembers what was already imported from
each workbook, so an old workbook cannot overwrite a later decision. Every
near_term_review_list*.xlsx in the folder is read, oldest first (the builder writes a
timestamped copy when the main file is open in Excel).

build_near_term_review.py runs this before rebuilding, so typed decisions are never lost.

Usage:  python import_review_decisions.py [--dry-run] [WORKBOOK ...]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "outputs" / "near_term_review"
PROPOSALS_CSV = ROOT / "data" / "review_proposals.csv"
ISSUES_CSV = ROOT / "data" / "review_issues.csv"
STATE_JSON = OUT_DIR / ".decision_import_state.json"
SHEET = "Your actions"

PROPOSAL_CHOICES = ["agree with Claude", "keep model as is", "other (see note)", "defer"]
ISSUE_CHOICES = ["done (see note)", "drop", "defer"]
DECISION_COL, NOTE_COL = "Your decision", "Your note"
GEN_DECISION_COL, GEN_NOTE_COL = "(generated decision)", "(generated note)"
DECISION_FIELDS = ["decision", "decision_note", "decided_on"]
PROPOSAL_EXTRA_FIELDS = ["applied_on"]  # Claude sets this once a decision has been applied


# ----------------------------------------------------------------------------- CSV helpers
def read_csv_rows(path: Path):
    """Return (fieldnames, rows, has_bom). Rows are dicts of strings."""
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(text.splitlines())
    rows = [{k: (v or "") for k, v in r.items()} for r in reader]
    return list(reader.fieldnames or []), rows, bom


def write_csv_rows(path: Path, fieldnames, rows, bom: bool):
    with open(path, "w", encoding="utf-8-sig" if bom else "utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})


def ensure_fields(fieldnames, rows, extra):
    for col in extra:
        if col not in fieldnames:
            fieldnames.append(col)
            for r in rows:
                r.setdefault(col, "")


def canonical(value: str, choices) -> str | None:
    """Map a typed value to its canonical choice ('' stays ''); None if not a valid choice."""
    v = (value or "").strip()
    if not v:
        return ""
    for c in choices:
        if v.lower() == c.lower():
            return c
    return None


# ----------------------------------------------------------------------------- workbook
def _cell(v) -> str:
    return "" if v is None else str(v).strip()


def read_workbook(path: Path):
    """Return (generated_stamp, rows) from the Your actions sheet; rows are dicts with
    ref, decision, note, gen_decision, gen_note. Returns (stamp, []) if the sheet has no
    decision columns (a workbook built before this feature)."""
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        stamp = ""
        if "Notes" in wb.sheetnames:
            for a, b, *_ in wb["Notes"].iter_rows(min_row=1, max_row=10, max_col=2, values_only=True):
                if _cell(a) == "Generated":
                    stamp = _cell(b)
                    break
        if SHEET not in wb.sheetnames:
            return stamp, []
        it = wb[SHEET].iter_rows(values_only=True)
        header = [_cell(h) for h in next(it, [])]
        need = ["Ref", DECISION_COL, NOTE_COL, GEN_DECISION_COL, GEN_NOTE_COL]
        if not all(h in header for h in need):
            return stamp, []
        idx = {h: header.index(h) for h in need}
        rows = []
        for values in it:
            values = list(values) + [None] * (len(header) - len(values))
            ref = _cell(values[idx["Ref"]])
            if not ref:
                continue
            rows.append({"ref": ref,
                         "decision": _cell(values[idx[DECISION_COL]]),
                         "note": _cell(values[idx[NOTE_COL]]),
                         "gen_decision": _cell(values[idx[GEN_DECISION_COL]]),
                         "gen_note": _cell(values[idx[GEN_NOTE_COL]])})
        return stamp, rows
    finally:
        wb.close()


def default_workbooks(out_dir: Path = OUT_DIR):
    return sorted(out_dir.glob("near_term_review_list*.xlsx"), key=lambda p: p.stat().st_mtime)


# ----------------------------------------------------------------------------- import
def import_decisions(workbooks, proposals_csv: Path = PROPOSALS_CSV, issues_csv: Path = ISSUES_CSV,
                     state_path: Path = STATE_JSON, today: date | None = None, dry_run: bool = False):
    """Import changed decisions from the workbooks (processed in the order given).
    Returns (changes, warnings) as lists of strings."""
    today_s = (today or date.today()).isoformat()
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}

    p_fields, p_rows, p_bom = read_csv_rows(proposals_csv) if proposals_csv.exists() else ([], [], False)
    i_fields, i_rows, i_bom = read_csv_rows(issues_csv) if issues_csv.exists() else ([], [], False)
    if p_rows:
        ensure_fields(p_fields, p_rows, DECISION_FIELDS + PROPOSAL_EXTRA_FIELDS)
    if i_rows:
        ensure_fields(i_fields, i_rows, DECISION_FIELDS)
    by_ref = {}
    for r in p_rows:
        by_ref[r.get("proposal_id", "").strip()] = ("proposal", r)
    for r in i_rows:
        by_ref[r.get("issue_id", "").strip()] = ("issue", r)

    changes, warnings = [], []
    p_dirty = i_dirty = False
    for wb_path in workbooks:
        wb_path = Path(wb_path)
        key = wb_path.name
        mtime = wb_path.stat().st_mtime
        prev = state.get(key, {})
        try:
            stamp, rows = read_workbook(wb_path)
        except PermissionError:
            warnings.append(f"{key}: could not be read (locked?); skipped. Save and close it, then rerun.")
            continue
        # Baseline = what was last imported from this exact workbook build, else what the builder wrote.
        same_build = prev.get("stamp") == stamp and stamp
        if same_build and prev.get("mtime") == mtime:
            continue  # not saved since the last import
        baseline = prev.get("rows", {}) if same_build else {}
        seen = {}
        for row in rows:
            ref = row["ref"]
            seen[ref] = [row["decision"], row["note"]]
            base = baseline.get(ref, [row["gen_decision"], row["gen_note"]])
            if [row["decision"], row["note"]] == list(base):
                continue
            if ref not in by_ref:
                warnings.append(f"{key}: Ref {ref} not found in the CSVs; decision '{row['decision']}' not imported.")
                continue
            kind, target = by_ref[ref]
            choices = PROPOSAL_CHOICES if kind == "proposal" else ISSUE_CHOICES
            dec = canonical(row["decision"], choices)
            if dec is None:
                warnings.append(f"{key}: Ref {ref}: '{row['decision']}' is not one of {choices}; not imported.")
                continue
            old = (target.get("decision", ""), target.get("decision_note", ""))
            if (dec, row["note"]) == old:
                continue
            target["decision"], target["decision_note"] = dec, row["note"]
            target["decided_on"] = today_s if dec else ""
            if kind == "proposal":
                target["applied_on"] = ""
                p_dirty = True
            else:
                i_dirty = True
            changes.append(f"{ref} ({target.get('project', '')}): "
                           f"'{old[0] or '(blank)'}' -> '{dec or '(blank)'}'"
                           + (f"; note: {row['note']}" if row["note"] else "") + f"  [from {key}]")
        state[key] = {"stamp": stamp, "mtime": mtime, "rows": seen}

    if not dry_run:
        if p_dirty:
            write_csv_rows(proposals_csv, p_fields, p_rows, p_bom)
        if i_dirty:
            write_csv_rows(issues_csv, i_fields, i_rows, i_bom)
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, indent=1), encoding="utf-8")
    return changes, warnings


def forget_workbook(path: Path, state_path: Path = STATE_JSON):
    """Called by the builder after it (re)writes a workbook: its old import state no longer applies."""
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state.pop(Path(path).name, None) is not None:
            state_path.write_text(json.dumps(state, indent=1), encoding="utf-8")


def run(workbooks=None, dry_run=False) -> bool:
    """Import and print a summary. Returns False if any warning was raised."""
    workbooks = list(workbooks) if workbooks else default_workbooks()
    if not workbooks:
        print("Decision import: no review workbook found.")
        return True
    changes, warnings = import_decisions(workbooks, dry_run=dry_run)
    tag = " (dry run, nothing written)" if dry_run else ""
    if changes:
        print(f"Decision import{tag}: {len(changes)} change(s)")
        for c in changes:
            print("  " + c)
    else:
        print(f"Decision import{tag}: no new decisions in the workbook.")
    for w in warnings:
        print("  WARNING: " + w)
    return not warnings


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("workbooks", nargs="*", help="workbook(s) to read (default: all review workbooks, oldest first)")
    ap.add_argument("--dry-run", action="store_true", help="show what would change without writing")
    args = ap.parse_args(argv)
    ok = run(args.workbooks, args.dry_run)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
