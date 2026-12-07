#!/usr/bin/env python3
"""Build the quarterly near-term project review list for the FY27-FY30 demand model.

Reads (never writes) the forecast outputs, the Renewmap snapshot, capacity_phases.csv
and manual_overrides.csv, and writes outputs/near_term_review/near_term_review_list.xlsx.

Hand-written judgement (evidence basis/date, flags, next check) lives in
data/review_notes.csv keyed by identity ("id:<uuid>"); edit that
file and rerun. Projects missing from it get an automatic evidence classification and
a "NOT REVIEWED" next-check placeholder.

Decisions the user types on the "Your actions" sheet are imported into the review CSVs
first (import_review_decisions.py), so rebuilding never loses them.

Usage:  python build_near_term_review.py [--as-of 2026-12-04] [--snapshot PATH]
                                         [--top-n 30] [--min-fy28 0.05] [--no-import]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

import import_review_decisions as decisions
from import_review_decisions import (DECISION_COL, GEN_DECISION_COL, GEN_NOTE_COL, ISSUE_CHOICES, NOTE_COL,
                                     PROPOSAL_CHOICES)

ROOT = Path(__file__).resolve().parent
YEAR_CSV = ROOT / "outputs" / "forecast_fy25_fy36" / "project_year_forecast.csv"
FORECAST_JSON = ROOT / "outputs" / "forecast_fy25_fy36" / "forecast.json"
MONTH_CSV = ROOT / "outputs" / "forecast_fy25_fy36" / "project_month_forecast.csv"
PHASES_CSV = ROOT / "data" / "capacity_phases.csv"
OVERRIDES_CSV = ROOT / "data" / "manual_overrides.csv"
ASSUMPTIONS_JSON = ROOT / "data" / "assumptions.json"
SNAPSHOT_DIR = ROOT / "data" / "renewmap" / "snapshots"
OUT_DIR = ROOT / "outputs" / "near_term_review"
NOTES_CSV = ROOT / "data" / "review_notes.csv"  # hand-edited input, tracked in git (outputs/ is ignored)
ISSUES_CSV = ROOT / "data" / "review_issues.csv"  # issues log: clean-ups, housekeeping, scheduled items
PROPOSALS_CSV = ROOT / "data" / "review_proposals.csv"  # agent first-pass proposals awaiting accept/reject
TIER_ORDER = {"A": 0, "B": 1, "C": 2, "Scheduled": 3, "Watch": 4, "Low": 5, "Housekeeping": 6, "Fill": 7, "": 8}
OUT_XLSX = OUT_DIR / "near_term_review_list.xlsx"

# Reconciliation target: medium NEM totals from the same forecast run (growth FY26->FY28, FY26->FY30).
ANNUAL_CSV = ROOT / "outputs" / "forecast_fy25_fy36" / "annual_totals.csv"
# Listed in the Timing review whatever their rank (user requests, 4 Dec 2026).
ALWAYS_LIST = ["Project Southgate Launceston", "Project Southgate George Town",
               "CDC Brooklyn Campus Two", "Equinix SY5"]
LADDER = [
    ("1 Metered/energised", "Metered load or confirmed energisation (operator-reported built MW is shown as 1 but is not metered)."),
    ("2 Physical milestone", "Topped out, fit-out, substation energised, works under way and observed."),
    ("3 Contract", "Retail supply agreement, lease, PPA."),
    ("4 Developer-stated or tracker-listed date", "Operator/developer statement or an aggregator (Baxtel, DCD, w.media) listing; trackers are the weaker end of this rung."),
    ("5 DA/planning approval only", "Approved DA/SSD, no sign of works or contract."),
    ("6 Status default assumption", "Model date is the Development/Construction status default."),
]
MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
MONTH_NUM = {m: i + 1 for i, m in enumerate(MONTHS.split("|"))}


# ----------------------------------------------------------------------------- helpers
def month_floor(d) -> str:
    return f"{d.year}-{d.month:02d}"


def fmt_mw(x: float) -> str:
    return f"{x:.1f}".rstrip("0").rstrip(".")


def clean_text(x) -> str:
    return "" if pd.isna(x) else str(x).strip()


def strip_audit_prefix(note: str) -> str:
    note = re.sub(r"(Timing research|Construction audit)\s+\d{1,2}\s+\w{3}\s+\d{4}\s+\(desktop\)\.?\s*", "", note)
    note = re.sub(r"User\s*\([^)]*\)[^.]*\.", "", note)
    return note.strip()


def parse_dates(text: str, as_of: date) -> list[date]:
    """Past dates mentioned in free text (day-month-year, month-year, d/m/yyyy, ASX URL stamps)."""
    out: list[date] = []
    for d_, m_, y_ in re.findall(rf"\b(\d{{1,2}})\s+({MONTHS})[a-z]*\.?\s+(\d{{4}})\b", text):
        out.append(date(int(y_), MONTH_NUM[m_], int(d_)))
    for m_, y_ in re.findall(rf"(?<!\d\s)\b({MONTHS})[a-z]*\.?\s+(\d{{4}})\b", text):
        out.append(date(int(y_), MONTH_NUM[m_], 15))  # month-only: mid-month convention
    for d_, m_, y_ in re.findall(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", text):
        try:
            out.append(date(int(y_), int(m_), int(d_)))
        except ValueError:
            pass
    for s in re.findall(r"/(20\d{6})/", text):
        try:
            out.append(datetime.strptime(s, "%Y%m%d").date())
        except ValueError:
            pass
    return [d for d in out if d <= as_of]


def auto_basis(note: str, date_source: str, has_dated_unbuilt: bool) -> str:
    if not has_dated_unbuilt:
        if date_source == "status_assumption":
            return LADDER[5][0]
        if date_source == "da_inferred":
            return LADDER[4][0]
    n = note.lower()
    if re.search(r"in operation|energis|metered|handed over|inaugural operations|operating since", n):
        return LADDER[0][0]
    if re.search(r"topped out|slab on ground|fit-out|construction started|under construction|main construction", n):
        return LADDER[1][0]
    if re.search(r"retail agreement|lease|\bppa\b|offtake", n):
        return LADDER[2][0]
    return LADDER[3][0]


def latest_snapshot() -> Path:
    files = sorted(SNAPSHOT_DIR.glob("*.json"))
    if not files:
        sys.exit(f"No snapshots in {SNAPSHOT_DIR}")
    return files[-1]


# ----------------------------------------------------------------------------- load
def load_all(snapshot: Path):
    year = pd.read_csv(YEAR_CSV)
    phases = pd.read_csv(PHASES_CSV, encoding="utf-8")
    phases["date"] = pd.to_datetime(phases["first_operation_date"], format="%d/%m/%Y", errors="coerce")
    overrides = pd.read_csv(OVERRIDES_CSV, encoding="utf-8-sig").set_index("project_id")
    assumptions = json.loads(ASSUMPTIONS_JSON.read_text(encoding="utf-8"))
    snap = json.loads(snapshot.read_text(encoding="utf-8"))
    dc = {"id:" + p["id"]: p for p in snap["projects"] if p.get("technology") == "Data Centre"}
    notes = pd.read_csv(NOTES_CSV, encoding="utf-8-sig").set_index("identity") if NOTES_CSV.exists() else pd.DataFrame()
    return year, phases, overrides, assumptions, dc, notes


def phase_probability(status: str, maturity, proj_maturity, scen: dict) -> float:
    """Mirror of renewmap_forecast.project_probability for a phase stand-in."""
    if status == "built":
        return 1.0
    if status == "planned":
        rating = maturity if isinstance(maturity, str) and maturity else proj_maturity
        return scen["maturity_probability"].get(rating, scen["project_probability"])
    return scen["status_probability"]["Construction"]


def new_capacity_twh(snapshot: Path) -> tuple[pd.DataFrame, date]:
    """Medium demand (TWh, identity x FY) from capacity first loaded after the snapshot date.

    Runs the forecast engine twice (medium only): as normal, and with every tranche whose
    modelled first-load date is after the snapshot removed. The difference is the demand
    whose timing the review can still change; fill of capacity already loaded (governed by
    the metered fill pace) cancels out.
    """
    import copy
    import renewmap_forecast as rf

    cut = rf.snapshot_as_of(snapshot)
    payload = json.loads(snapshot.read_text(encoding="utf-8"))
    assumptions = rf.load_assumptions(ASSUMPTIONS_JSON)
    med = copy.deepcopy(assumptions)
    med["scenarios"] = {"medium": med["scenarios"]["medium"]}

    def run():
        f = rf.build_forecast(payload, med, 2025, 2030, as_of=cut, phases_path=PHASES_CSV,
                              overrides_path=OVERRIDES_CSV)
        return {(p["identity"], a["year"]): a["annual_demand_mwh"] / 1e6
                for p in f["projects"] for a in p.get("annual", [])}

    base = run()
    orig = rf.shift_construction_tranches
    rf.shift_construction_tranches = lambda tr, v, *a: [t for t in orig(tr, v, *a) if t["commissioning"] <= cut]
    try:
        loaded = run()
    finally:
        rf.shift_construction_tranches = orig
    s = pd.Series({k: v - loaded.get(k, 0.0) for k, v in base.items()})
    s.index = pd.MultiIndex.from_tuples(s.index, names=["identity", "year"])
    return s.unstack("year").fillna(0.0), cut


# ----------------------------------------------------------------------------- main build
def build(args) -> None:
    as_of = date.fromisoformat(args.as_of)
    snapshot = Path(args.snapshot) if args.snapshot else latest_snapshot()
    year, phases, overrides, assumptions, dc, notes = load_all(snapshot)
    problems: list[str] = []
    med_scen = assumptions["scenarios"]["medium"]

    # --- per project yearly demand, all scenarios (TWh)
    def pivot(scen):
        p = year[year.scenario == scen].pivot_table(
            index="identity", columns="year", values="annual_demand_mwh", aggfunc="sum").fillna(0.0) / 1e6
        return p

    pm, pl, ph_ = pivot("medium"), pivot("low"), pivot("high")
    meta = year[year.scenario == "medium"].groupby("identity").agg(
        name=("name", "first"), status=("status", "first"), capacity_mw=("capacity_mw", "first"),
        capacity_basis=("capacity_basis", "first"), commissioning_date=("commissioning_date", "first"),
        date_source=("commissioning_date_source", "first"), maturity=("maturity", "first"),
        project_probability=("project_probability", "first"), da_status=("da_status", "first"),
        da_approval=("da_approval_date", "first"))
    df = meta.join(pm[[2026, 2027, 2028, 2029, 2030]].add_prefix("FY"))
    df["i27"] = df["FY2027"] - df["FY2026"]
    df["i28"] = df["FY2028"] - df["FY2026"]
    df["i29"] = df["FY2029"] - df["FY2026"]
    df["i30"] = df["FY2030"] - df["FY2026"]
    # Priority metric: demand from capacity first loaded after the snapshot, summed over the
    # priority years FY27-FY29 (TWh-years). Fill of capacity already loaded is excluded: its
    # pace is fitted to metering, so no project review changes it.
    newcap, cut = new_capacity_twh(snapshot)
    newcap = newcap.reindex(df.index).fillna(0.0)
    df["n27"], df["n28"], df["n29"] = newcap.get(2027, 0.0), newcap.get(2028, 0.0), newcap.get(2029, 0.0)
    df["e2729"] = df.n27 + df.n28 + df.n29
    df["fill2729"] = df.i27 + df.i28 + df.i29 - df.e2729
    for tag, p in (("low", pl), ("high", ph_)):
        df[f"{tag}28"] = (p[2028] - p[2026]).reindex(df.index)
        df[f"{tag}30"] = (p[2030] - p[2026]).reindex(df.index)
    df["pid"] = df.index.str[3:]

    # --- snapshot join
    missing = [i for i in df.index if i not in dc]
    if missing:
        problems.append(f"Snapshot join failed for {len(missing)} forecast projects: " + ", ".join(df.loc[missing, "name"]))
    nostate = [df.loc[i, "name"] for i in df.index if i in dc and not dc[i].get("state")]
    if nostate:
        problems.append("Projects with no state in snapshot: " + ", ".join(nostate))

    def snap_field(i, field):
        p = dc.get(i)
        if not p:
            return ""
        for f in p.get("fields", []):
            if f["field_name"] == field:
                v = f["value"]
                return ", ".join(v) if isinstance(v, list) else ("" if v is None else str(v))
        return ""

    df["state"] = [dc.get(i, {}).get("state", "") or "" for i in df.index]
    df["developer"] = [dc.get(i, {}).get("developer", "") or "" for i in df.index]
    df["owner"] = [dc.get(i, {}).get("owner", "") or "" for i in df.index]
    df["nsp"] = [snap_field(i, "Network Service Provider") or "not in Renewmap" for i in df.index]
    df["snap_status"] = [dc.get(i, {}).get("project_status", "") or "" for i in df.index]
    mism = df[(df.snap_status != "") & (df.snap_status != df.status)]
    if len(mism):
        problems.append("Forecast status differs from snapshot status for: " + ", ".join(
            f"{r['name']} ({r.status} vs {r.snap_status})" for _, r in mism.iterrows()))

    # --- phases
    ph_by_pid = {pid: g.reset_index(drop=True) for pid, g in phases.groupby("project_id")}
    unknown_phase_pids = [pid for pid in ph_by_pid if "id:" + pid not in df.index]
    if unknown_phase_pids:
        problems.append("capacity_phases.csv projects not in forecast (non-NEM or retired): " + ", ".join(
            ph_by_pid[p]["project_name"].iloc[0] for p in unknown_phase_pids))
    name_mism = [f"{ph_by_pid[p]['project_name'].iloc[0]} vs {df.loc['id:' + p, 'name']}" for p in ph_by_pid
                 if "id:" + p in df.index and ph_by_pid[p]["project_name"].iloc[0] != df.loc["id:" + p, "name"]]
    if name_mism:
        problems.append("Phase file name differs from forecast name: " + "; ".join(name_mism))
    for pid, g in ph_by_pid.items():
        ident = "id:" + pid
        if ident in df.index:
            cap = df.loc[ident, "capacity_mw"]
            tot = g["capacity_mw"].sum()
            if tot > cap + 1e-6:
                problems.append(f"Phases exceed capacity for {df.loc[ident, 'name']}: phases {tot:.1f} MW vs capacity {cap:.1f} MW")

    def unbuilt_dated(pid):
        g = ph_by_pid.get(pid)
        if g is None:
            return g
        return g[(g.status != "built") & g.date.notna()]

    # --- group membership
    df["has_dated_unbuilt"] = [len(unbuilt_dated(p)) > 0 if p in ph_by_pid else False for p in df.pid]
    df["has_undated_unbuilt"] = [
        bool(((ph_by_pid[p].status != "built") & ph_by_pid[p].date.isna()).any()) if p in ph_by_pid else False
        for p in df.pid]
    # Projects whose recorded phases are all built (and cover the capacity) are fill, whatever Renewmap's status.
    df["all_built"] = [
        bool(p in ph_by_pid and (ph_by_pid[p].status == "built").all()
             and ph_by_pid[p].capacity_mw.sum() >= df.loc["id:" + p, "capacity_mw"] - 1e-6)
        for p in df.pid]
    timing_mask = (df.status.isin(["Construction", "Commissioning", "Development"]) & ~df.all_built) | (
        (df.status == "Operating") & (df.has_dated_unbuilt | df.has_undated_unbuilt))
    group_a_all = df[timing_mask].sort_values(["e2729", "i30"], ascending=False).copy()
    group_b = df[~timing_mask].copy()
    group_a_all["rank"] = range(1, len(group_a_all) + 1)
    keep = (group_a_all["rank"] <= args.top_n) | (group_a_all.i28 >= args.min_fy28)
    request_mask = group_a_all.name.isin(ALWAYS_LIST)
    sel = group_a_all[keep | request_mask].copy()
    sel["by_request"] = request_mask[sel.index] & ~keep[sel.index]
    tot28, tot30 = group_a_all.i28.sum(), group_a_all.i30.sum()
    tot2729 = group_a_all.e2729.sum()
    sel["share2729"] = sel.e2729 / tot2729
    sel["cum2729"] = sel.share2729.cumsum()
    sel["share28"] = sel.i28 / tot28
    sel["share30"] = sel.i30 / tot30
    sel["cum28"] = sel.share28.cumsum()
    sel["cum30"] = sel.share30.cumsum()
    # Priority tier from cumulative share of FY27-FY29 exposure across the whole timing group.
    cum_all = (group_a_all.e2729 / tot2729).cumsum()
    tier_all = pd.Series(["A" if c - s < 0.5 else "B" if c - s < 0.8 else "C"
                          for c, s in zip(cum_all, group_a_all.e2729 / tot2729)], index=group_a_all.index)
    sel["tier"] = tier_all.reindex(sel.index)

    # --- reconciliation
    ann = pd.read_csv(ANNUAL_CSV)
    ann = ann[ann.scenario == "medium"].set_index("year").annual_demand_mwh / 1e6
    exp_all = (ann[2028] - ann[2026], ann[2030] - ann[2026])
    recon = []
    for label in ["All", "Construction", "Operating", "Development", "Commissioning"]:
        d_ = df if label == "All" else df[df.status == label]
        a28, a30 = d_.i28.sum(), d_.i30.sum()
        e28, e30 = exp_all if label == "All" else (None, None)
        recon.append((label, a28, e28, a30, e30))
        if label == "All" and (abs(a28 - e28) > 0.01 or abs(a30 - e30) > 0.01):
            problems.append(f"Reconciliation off: project sum {a28:.3f}/{a30:.3f} vs annual_totals.csv {e28:.3f}/{e30:.3f}")

    # --- freshness checks
    ymt = YEAR_CSV.stat().st_mtime
    for f in (PHASES_CSV, OVERRIDES_CSV, ASSUMPTIONS_JSON):
        if f.stat().st_mtime > ymt:
            problems.append(f"{f.name} is newer than project_year_forecast.csv: rerun the forecast before trusting this list")
    if MONTH_CSV.exists():
        mt = MONTH_CSV.stat().st_mtime
        mo = pd.read_csv(MONTH_CSV, usecols=["scenario", "month", "demand_mwh"])
        mo = mo[mo.scenario == "medium"]
        yr = mo.month.str[:4].astype(int) + (mo.month.str[5:].astype(int) >= 7)
        mfy = mo.groupby(yr).demand_mwh.sum() / 1e6
        yfy = pm.sum()
        bad = [f"FY{y}: monthly {mfy.get(y, 0):.2f} vs yearly {yfy[y]:.2f} TWh" for y in range(2026, 2031)
               if abs(mfy.get(y, 0) - yfy[y]) > 0.02 * max(yfy[y], 1e-9)]
        if bad or mt < ymt - 60:
            problems.append(
                "project_month_forecast.csv is stale or inconsistent with project_year_forecast.csv ("
                + "; ".join(bad) + "); it was not used. Regenerate with --project-months.")

    # Modelled first-load dates per phase (medium), incl. status timing for undated phases.
    modelled = {}
    if FORECAST_JSON.exists():
        for p in json.loads(FORECAST_JSON.read_text(encoding="utf-8"))["projects"]:
            if p["scenario"] == "medium":
                for ph in p.get("phases") or []:
                    modelled[(p["identity"], ph.get("phase"))] = ph.get("commissioning_date")

    # --- phase rows and text for selected projects
    phase_rows = []
    phase_text, first_load, first_phase, unbuilt_mw, first_phase_note = {}, {}, {}, {}, {}
    mw_flags_auto, status_flags = {}, {}
    for ident, r in sel.iterrows():
        pid = r.pid
        g = ph_by_pid.get(pid)
        cap = float(r.capacity_mw)
        rows = []
        if g is None:
            st = "under construction" if r.status in ("Construction", "Commissioning") else "planned"
            rows.append(dict(phase="(whole project, no phases)", mw=cap, date=pd.to_datetime(r.commissioning_date),
                             status=st, maturity=r.maturity, confidence="", prob=float(r.project_probability),
                             modelled_date="%s (%s)" % (month_floor(pd.to_datetime(r.commissioning_date)), r.date_source),
                             note="", source="", implied=True))
        else:
            for _, p in g.iterrows():
                dated = pd.notna(p.date)
                rows.append(dict(
                    phase=p.phase, mw=float(p.capacity_mw), date=p.date if dated else pd.NaT, status=p.status,
                    maturity=clean_text(p.maturity) or "", confidence=clean_text(p.confidence),
                    prob=phase_probability(p.status, clean_text(p.maturity), r.maturity, med_scen),
                    modelled_date=month_floor(p.date) if dated else (
                        f"{modelled[(ident, p.phase)][:7]} (undated: status timing)"
                        if modelled.get((ident, p.phase)) else "undated (status timing)"),
                    note=clean_text(p.notes), source=clean_text(p.source), implied=False))
            rem = cap - g.capacity_mw.sum()
            if rem > 1e-6:
                rows.append(dict(phase="(implied remainder)", mw=rem, date=pd.NaT, status="planned", maturity="",
                                 confidence="", prob=phase_probability("planned", "", r.maturity, med_scen),
                                 modelled_date="undated (status timing)", note="Recorded capacity not covered by phases (model makes it a planned tranche).",
                                 source="", implied=True))
        for row in rows:
            phase_rows.append({"Rank": r["rank"], "Project": r["name"], "State": r.state, "Project status": r.status,
                               "Phase": row["phase"], "MW": row["mw"],
                               "First-operation date": row["date"].date() if pd.notna(row["date"]) else None,
                               "Modelled date": row["modelled_date"], "Phase status": row["status"],
                               "Maturity": row["maturity"], "Confidence": row["confidence"],
                               "Probability (medium)": row["prob"], "Implied row": "yes" if row["implied"] else "",
                               "Phase note": row["note"], "Source": row["source"]})
        built = [x for x in rows if x["status"] == "built"]
        unb = [x for x in rows if x["status"] != "built"]
        unbuilt_mw[ident] = sum(x["mw"] for x in unb)
        dated_unb = sorted([x for x in unb if pd.notna(x["date"])], key=lambda x: x["date"])
        undated_unb = [x for x in unb if pd.isna(x["date"])]
        parts = []
        if built:
            parts.append(f"built {fmt_mw(sum(x['mw'] for x in built))}")
        abbr = {"under construction": "uc", "planned": "pl", "built": "b"}
        for x in dated_unb:
            parts.append(f"{fmt_mw(x['mw'])} @ {month_floor(x['date'])} {abbr[x['status']]} p.{round(x['prob'] * 100):02d}")
        for x in undated_unb:
            parts.append(f"{fmt_mw(x['mw'])} undated {abbr[x['status']]} p.{round(x['prob'] * 100):02d}")
        phase_text[ident] = "; ".join(parts)
        cd = pd.to_datetime(r.commissioning_date)
        if dated_unb:
            first_load[ident] = month_floor(dated_unb[0]["date"])
            first_phase[ident] = dated_unb[0]["phase"]
            first_phase_note[ident] = dated_unb[0]["note"]
        elif undated_unb and "(undated" in undated_unb[0]["modelled_date"]:
            first_load[ident] = undated_unb[0]["modelled_date"]
            first_phase[ident] = undated_unb[0]["phase"]
            first_phase_note[ident] = undated_unb[0]["note"]
        else:
            tag = "already loaded" if cd.date() <= as_of and not unb else "default timing"
            first_load[ident] = f"{month_floor(cd)} ({tag})"
            first_phase[ident] = unb[0]["phase"] if unb else (built[-1]["phase"] if built else "")
            first_phase_note[ident] = unb[0]["note"] if unb else ""
        alltext = " ".join(x["note"] for x in rows) + " " + clean_text(overrides.loc[pid, "notes"] if pid in overrides.index else "")
        mw_flags_auto[ident] = bool(re.search(
            r"placeholder|ESTIMATE, no published|Estimate, not sourced|supplied by the analyst", alltext))
        split_hit = bool(re.search(r"split evenly|even split|even-split|by building count|split by thirds|one third per|even thirds|\(split not found\)|MW split", alltext, re.I))
        mw_flags_auto[ident] = (mw_flags_auto[ident], split_hit)
        if g is not None:
            all_built = (g.status == "built").all()
            has_uc = (g.status == "under construction").any()
            if r.status in ("Construction", "Development") and all_built:
                status_flags[ident] = "Renewmap status stale: all phases are built"
            elif r.status == "Construction" and not has_uc:
                status_flags[ident] = "Renewmap says Construction but no phase is under construction"
    phase_df = pd.DataFrame(phase_rows)

    # --- evidence, flags, next check
    out_rows = []
    for ident, r in sel.iterrows():
        pid = r.pid
        note_row = notes.loc[ident] if (len(notes) and ident in notes.index) else None
        ov = overrides.loc[pid] if pid in overrides.index else None
        g = ph_by_pid.get(pid)
        unb_notes = " ".join(clean_text(x) for x in (g[g.status != "built"].notes if g is not None else []))
        unb_src = " ".join(clean_text(x) for x in (g[g.status != "built"].source if g is not None else []))
        # evidence date
        ev_date, ev_src = None, ""
        if note_row is not None and clean_text(note_row.get("evidence_date")):
            ev_date = date.fromisoformat(clean_text(note_row["evidence_date"]))
            ev_src = clean_text(note_row.get("evidence_date_note"))
        elif note_row is not None and clean_text(note_row.get("evidence_date_note")):
            ev_src = clean_text(note_row["evidence_date_note"])  # reviewer says none/undated
        else:
            cands = parse_dates(strip_audit_prefix(unb_notes) + " " + unb_src, as_of)
            if r.date_source in ("status_assumption", "da_inferred") and pd.notna(r.da_approval):
                cands.append(pd.to_datetime(r.da_approval).date())
            if cands:
                ev_date = max(cands)
                ev_src = "auto-parsed from notes/sources"
        age = round((as_of - ev_date).days / 30.4375, 1) if ev_date else None
        # evidence basis
        if note_row is not None and clean_text(note_row.get("evidence_basis")):
            basis, basis_src = clean_text(note_row["evidence_basis"]), "review_notes.csv"
            detail = clean_text(note_row.get("evidence_detail"))
        else:
            basis = auto_basis(first_phase_note.get(ident, "") + " " + unb_notes, r.date_source, r.has_dated_unbuilt)
            basis_src = "auto"
            detail = strip_audit_prefix(first_phase_note.get(ident, ""))[:350]
        next_check = clean_text(note_row.get("next_check")) if note_row is not None else ""
        if not next_check:
            next_check = "NOT REVIEWED: add a specific next check for this project in review_notes.csv."
            problems.append(f"No review_notes.csv entry for {r['name']} ({ident})")
        flags = []
        if age is not None and age > 6:
            flags.append(f"[STALE] evidence {age:.0f} months old")
        if ev_date is None:
            flags.append("[NO DATED EVIDENCE] " + (ev_src or "no dated source for the first-load date"))
        if r.date_source == "status_assumption" and not r.has_dated_unbuilt:
            flags.append("[DEFAULT DATE] first load is the status default")
        if note_row is not None and clean_text(note_row.get("date_flag")):
            flags.append("[DATE] " + clean_text(note_row["date_flag"]))
        placeholder, split = mw_flags_auto[ident]
        if placeholder:
            flags.append("[MW ESTIMATE/PLACEHOLDER]")
        if split:
            flags.append("[MW SPLIT ASSUMED]")
        if note_row is not None and clean_text(note_row.get("mw_flag")):
            flags.append("[MW] " + clean_text(note_row["mw_flag"]))
        if ident in status_flags:
            flags.append("[STATUS] " + status_flags[ident])
        if r.by_request:
            flags.append("[INCLUDED BY REQUEST] below the cut")
        mw_conf = clean_text(overrides.loc[pid, "basis_confidence"]) if pid in overrides.index else ""
        out_rows.append({
            "Rank": r["rank"], "Priority": r.tier, "Project": r["name"],
            "FY27-29 exposure (TWh)": r.e2729, "Share of FY27-29 timing exposure": r.share2729,
            "Cum share FY27-29": r.cum2729,
            "New-capacity TWh FY27": r.n27, "New-capacity TWh FY28": r.n28, "New-capacity TWh FY29": r.n29,
            "FY27-29 fill of loaded capacity (TWh, not reviewable)": r.fill2729,
            "State": r.state, "Status (Renewmap)": r.status,
            "Developer": r.developer, "Owner": r.owner, "NSP": r.nsp,
            "Total MW": r.capacity_mw, "MW basis": r.capacity_basis, "MW basis confidence (overrides)": mw_conf,
            "Unbuilt MW": unbuilt_mw[ident], "Phases (MW @ date status p.prob)": phase_text[ident],
            "Modelled first load (unloaded capacity)": first_load[ident],
            "Project commissioning_date (model)": pd.to_datetime(r.commissioning_date).date(),
            "Date source": r.date_source, "Maturity": r.maturity, "Project probability": r.project_probability,
            "FY26 TWh": r.FY2026, "FY27 TWh": r.FY2027, "FY28 TWh": r.FY2028, "FY29 TWh": r.FY2029, "FY30 TWh": r.FY2030,
            "Incr FY27-FY26": r.i27, "Incr FY28-FY26": r.i28, "Incr FY29-FY26": r.i29, "Incr FY30-FY26": r.i30,
            "Share of FY28 timing growth": r.share28, "Cum share FY28": r.cum28,
            "Share of FY30 timing growth": r.share30, "Cum share FY30": r.cum30,
            "Low incr FY28": r.low28, "High incr FY28": r.high28, "Low incr FY30": r.low30, "High incr FY30": r.high30,
            "Evidence basis": basis, "Evidence detail (key note)": detail,
            "Evidence date": ev_date, "Evidence date note": ev_src, "Evidence age (months at as-of)": age,
            "Flags": " | ".join(flags), "Next check": next_check, "Basis source": basis_src,
        })
    timing_df = pd.DataFrame(out_rows)

    # --- group b (context)
    b = group_b[group_b.status == "Operating"].sort_values(["i30", "i28"], ascending=False)
    bt28, bt30 = b.i28.sum(), b.i30.sum()
    b10 = b.head(10)
    und_mw = {}
    for ident, r in b10.iterrows():
        g = ph_by_pid.get(r.pid)
        und_mw[ident] = float(g[(g.status != "built") & g.date.isna()].capacity_mw.sum()) if g is not None else 0.0
    ctx_df = pd.DataFrame({
        "Rank": range(1, len(b10) + 1), "Project": b10["name"].values, "State": b10.state.values,
        "Developer": b10.developer.values, "Owner": b10.owner.values, "NSP": b10.nsp.values,
        "Total MW": b10.capacity_mw.values, "MW basis": b10.capacity_basis.values,
        "Undated planned MW (timing is status default)": [und_mw[i] for i in b10.index],
        "FY26 TWh": b10.FY2026.values, "FY27 TWh": b10.FY2027.values, "FY28 TWh": b10.FY2028.values,
        "FY29 TWh": b10.FY2029.values, "FY30 TWh": b10.FY2030.values,
        "Incr FY28-FY26": b10.i28.values, "Incr FY30-FY26": b10.i30.values,
        "Share of fleet-fill FY30 growth": (b10.i30 / bt30).values,
        "Low incr FY30": b10.low30.values, "High incr FY30": b10.high30.values,
        "Note": ["Growth is fill of capacity already loaded, governed by the fill pace fitted to AEMO Quarterly "
                 "Energy Dynamics metering; no timing review." + (
                     " Part of FY30 growth is an undated planned phase (status-default timing): check separately."
                     if und_mw[i] > 0 else "") for i in b10.index],
    })
    und_only = b[[bool(df.loc[i, "has_undated_unbuilt"]) for i in b.index]]
    if len(und_only):
        problems.append("Operating projects with only undated planned phases sit in the fill group (spec: dated future phases only): " +
                        "; ".join(f"{r['name']} (FY30 incr {r.i30:.3f})" for _, r in und_only.head(8).iterrows()))

    # --- issues log, proposals and the ranked action list
    def exposure(ident):
        return float(df.loc[ident, "e2729"]) if isinstance(ident, str) and ident in df.index else None

    def tier_of(ident):
        if isinstance(ident, str) and ident in tier_all.index:
            return tier_all[ident]
        return "Fill" if isinstance(ident, str) and ident in df.index else ""

    def rank_of(ident):
        return int(group_a_all.loc[ident, "rank"]) if isinstance(ident, str) and ident in group_a_all.index else None

    issues = pd.read_csv(ISSUES_CSV, encoding="utf-8-sig", dtype=str).fillna("") if ISSUES_CSV.exists() else pd.DataFrame()
    proposals = pd.read_csv(PROPOSALS_CSV, encoding="utf-8-sig", dtype=str).fillna("") if PROPOSALS_CSV.exists() else pd.DataFrame()
    issue_df = pd.DataFrame()
    if len(issues):
        iss = issues.copy()
        iss["exp"] = [float(x) if x else exposure(i) for x, i in zip(iss.impact_fy27_29_twh, iss.identity)]
        iss["prio"] = [o or tier_of(i) for o, i in zip(iss.priority_override, iss.identity)]
        iss["open_"] = iss.status.str.lower() != "closed"
        iss = iss.sort_values(by=["open_", "prio", "exp"], key=lambda s: s.map(TIER_ORDER) if s.name == "prio" else s,
                              ascending=[False, True, False])
        issue_df = pd.DataFrame({
            "Issue": iss.issue_id, "Status": iss.status, "Priority": iss.prio, "Owner": iss.owner,
            "Project": iss.project, "FY27-29 exposure (TWh)": iss.exp, "Category": iss.category,
            "Description": iss.description, "Action": iss.action, "Due": iss.due,
            "How surfaced": iss.how_surfaced, "Opened": iss.opened, "Closed": iss.closed, "Resolution": iss.resolution})

    # Decisions typed in the workbook ("Your decision" / "Your note") are imported into the CSVs
    # by import_review_decisions.py (run at the start of main). A decided row stays on the sheet
    # as "4 Decided, not yet applied" until Claude applies it (proposals: applied_on; issues: closed).
    def decided(row) -> bool:
        d = str(row.get("decision", "")).strip().lower()
        return bool(d) and d != "defer"

    actions = []
    if len(proposals):
        for _, p in proposals.iterrows():
            ct = p.change_type.strip().lower()
            contradicted = ct == "evidence only" and "contradict" in p.existing_evidence_check.lower()
            # Only items that need the user: proposed changes, unresolved items, contradicted evidence.
            if str(p.get("applied_on", "")).strip() or not (
                    ct in ("date", "mw", "status", "split", "needs human") or contradicted):
                continue
            needs_human = ct == "needs human" or contradicted
            actions.append({
                "_decided": decided(p), "_kind": "proposal",
                "Priority": tier_of(p.identity),
                "Type": ("Evidence contradicts our note" if contradicted else
                         "Resolve (agent could not)" if needs_human else "Decide proposal"),
                "Project": p.project,
                DECISION_COL: p.get("decision", ""), NOTE_COL: p.get("decision_note", ""),
                "Review rank": rank_of(p.identity), "FY27-29 exposure (TWh)": exposure(p.identity),
                "What to do": (p.rationale if needs_human else
                               f"Accept or reject: {p.field} {p.current_value or '(blank)'} -> {p.proposed_value}. {p.rationale}"),
                "Claude's recommendation": p.get("claude_recommendation", ""),
                "Evidence": f"{p.evidence_rung} | {p.source_title} ({p.source_date})".strip(" |()"),
                "Quote": p.quote, "Link": p.source_url, "Ref": p.proposal_id})
    if len(issues):
        for _, it in issues[(issues.status.str.lower() != "closed") & (issues.owner.str.lower() == "you")].iterrows():
            actions.append({
                "_decided": decided(it), "_kind": "issue",
                "Priority": it.priority_override or tier_of(it.identity), "Type": f"Issue: {it.category}",
                "Project": it.project,
                DECISION_COL: it.get("decision", ""), NOTE_COL: it.get("decision_note", ""),
                "Review rank": rank_of(it.identity),
                "FY27-29 exposure (TWh)": float(it.impact_fy27_29_twh) if it.impact_fy27_29_twh else exposure(it.identity),
                "What to do": it.action, "Claude's recommendation": "", "Evidence": it.description, "Quote": "", "Link": "", "Ref": it.issue_id})
    action_df = pd.DataFrame(actions)
    if len(action_df):
        # Effort class from the recommendation's leading word: decisions first, then optional
        # research, then items Claude recommends leaving unchanged (a quick confirm).
        def effort(rec):
            head = str(rec).split(".")[0].upper()
            if head.startswith(("DECIDE", "ACCEPT")):
                return "1 Decide"
            if head.startswith("OPTIONAL"):
                return "2 Optional"
            if head.startswith(("NO ACTION", "NO CHANGE")):
                return "3 Confirm no change"
            return "1 Decide" if rec else "2 Optional"
        action_df.insert(0, "Effort", ["4 Decided, not yet applied" if d else
                                       "2 Optional" if t == "Issue: Housekeeping" else effort(r)
                                       for d, r, t in zip(action_df["_decided"], action_df["Claude's recommendation"],
                                                          action_df["Type"])])
        action_df["_t"] = action_df.Priority.map(lambda x: TIER_ORDER.get(x, 8))
        action_df["_e"] = action_df["FY27-29 exposure (TWh)"].fillna(-1)
        action_df = action_df.sort_values(["Effort", "_t", "_e"], ascending=[True, True, False]).drop(
            columns=["_t", "_e", "_decided"]).reset_index(drop=True)
        action_df.insert(0, "Rank", range(1, len(action_df) + 1))
        # Hidden copies of what was written, so the importer only takes cells the user changed.
        action_df[GEN_DECISION_COL] = action_df[DECISION_COL]
        action_df[GEN_NOTE_COL] = action_df[NOTE_COL]
    prop_df = pd.DataFrame()
    if len(proposals):
        pr = proposals.copy()
        pr.insert(0, "Review rank", [rank_of(i) for i in pr.identity])
        pr.insert(1, "Priority", [tier_of(i) for i in pr.identity])
        pr.insert(2, "FY27-29 exposure (TWh)", [exposure(i) for i in pr.identity])
        prop_df = pr.sort_values(["Review rank", "proposal_id"], na_position="last")

    # --- coverage stats
    cov28, cov30 = sel.i28.sum() / tot28, sel.i30.sum() / tot30
    summary = dict(n_all=len(group_a_all), n_sel=len(sel), cov28=cov28, cov30=cov30, tot28=tot28, tot30=tot30,
                   b28=bt28, b30=bt30, recon=recon, cov2729=sel.e2729.sum() / tot2729, tot2729=tot2729,
                   n_actions=len(action_df))
    extra = dict(actions=action_df, issues=issue_df, proposals=prop_df)

    write_workbook(args, as_of, snapshot, timing_df, phase_df, ctx_df, summary, problems, len(dc), len(df), extra)
    print_summary(timing_df, summary, problems)


# ----------------------------------------------------------------------------- output
HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(bold=True, color="FFFFFF")
WRAP = Alignment(wrap_text=True, vertical="top")
TOP = Alignment(vertical="top")


def format_sheet(ws, widths: dict[str, float], wrap: set[str], fmt: dict[str, str], freeze_col: int = 3):
    headers = [c.value for c in ws[1]]
    ws.row_dimensions[1].height = 45
    for i, h in enumerate(headers, start=1):
        c = ws.cell(row=1, column=i)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = widths.get(h, 12)
        for row in range(2, ws.max_row + 1):
            cell = ws.cell(row=row, column=i)
            cell.alignment = WRAP if h in wrap else TOP
            if h in fmt:
                cell.number_format = fmt[h]
    ws.freeze_panes = ws.cell(row=2, column=freeze_col)
    ws.auto_filter.ref = ws.dimensions


INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")   # cells the user fills in
INPUT_HEADER_FILL = PatternFill("solid", fgColor="BF8F00")


def add_decision_inputs(ws, columns: list[str], kinds: list[str]):
    """Drop-downs and highlighting for Your decision / Your note; hide the generated copies."""
    dcol = get_column_letter(columns.index(DECISION_COL) + 1)
    ncol = get_column_letter(columns.index(NOTE_COL) + 1)
    lists = {"proposal": PROPOSAL_CHOICES, "issue": ISSUE_CHOICES}
    dvs = {}
    for k, choices in lists.items():
        dv = DataValidation(type="list", formula1='"' + ",".join(choices) + '"', allow_blank=True,
                            showErrorMessage=True, errorTitle="Your decision",
                            error="Pick from the list: " + " / ".join(choices))
        dv.promptTitle, dv.prompt, dv.showInputMessage = "Your decision", " / ".join(choices), True
        ws.add_data_validation(dv)
        dvs[k] = dv
    for r, kind in enumerate(kinds, start=2):
        dvs[kind].add(f"{dcol}{r}")
        ws[f"{dcol}{r}"].fill = INPUT_FILL
        ws[f"{ncol}{r}"].fill = INPUT_FILL
    for col in (dcol, ncol):
        ws[f"{col}1"].fill = INPUT_HEADER_FILL
    for h in (GEN_DECISION_COL, GEN_NOTE_COL):
        ws.column_dimensions[get_column_letter(columns.index(h) + 1)].hidden = True
    # Limit the filter to visible columns so the hidden ones are not offered.
    last_visible = get_column_letter(min(columns.index(GEN_DECISION_COL), columns.index(GEN_NOTE_COL)))
    ws.auto_filter.ref = f"A1:{last_visible}{ws.max_row}"


def write_workbook(args, as_of, snapshot, timing_df, phase_df, ctx_df, s, problems, n_dc, n_fc, extra):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_XLSX
    try:
        writer = pd.ExcelWriter(path, engine="openpyxl")
        _write(writer, args, as_of, snapshot, timing_df, phase_df, ctx_df, s, problems, n_dc, n_fc, extra)
        writer.close()
    except PermissionError:
        alt = OUT_XLSX.with_name(f"near_term_review_list_{datetime.now():%Y%m%d_%H%M%S}.xlsx")
        print(f"{OUT_XLSX.name} is locked (open in Excel?); writing {alt.name} instead")
        writer = pd.ExcelWriter(alt, engine="openpyxl")
        _write(writer, args, as_of, snapshot, timing_df, phase_df, ctx_df, s, problems, n_dc, n_fc, extra)
        writer.close()
        path = alt
    decisions.forget_workbook(path)  # a fresh build: earlier import state for this file no longer applies
    print("Wrote", path)


def _write(writer, args, as_of, snapshot, timing_df, phase_df, ctx_df, s, problems, n_dc, n_fc, extra):
    twh, pct = "0.000", "0.0%"
    act = extra["actions"]
    kinds = list(act["_kind"]) if len(act) else []
    if len(act):
        act = act.drop(columns=["_kind"])
        act.to_excel(writer, sheet_name="Your actions", index=False)
    else:
        pd.DataFrame({"Rank": [], "What to do": ["No open actions for you."]}).to_excel(
            writer, sheet_name="Your actions", index=False)
    timing_df.to_excel(writer, sheet_name="Timing review", index=False)
    if len(extra["proposals"]):
        extra["proposals"].to_excel(writer, sheet_name="Proposals", index=False)
    if len(extra["issues"]):
        extra["issues"].to_excel(writer, sheet_name="Issues", index=False)
    phase_df.to_excel(writer, sheet_name="Phases", index=False)
    ctx_df.to_excel(writer, sheet_name="Existing fleet (context)", index=False)
    wb = writer.book
    format_sheet(wb["Your actions"],
                 {"Rank": 6, "Effort": 12, "Priority": 9, "Type": 18, "Project": 28, "Review rank": 8,
                  "FY27-29 exposure (TWh)": 10, "What to do": 60, "Claude's recommendation": 60, "Evidence": 40,
                  "Quote": 60, "Link": 40, "Ref": 8, DECISION_COL: 20, NOTE_COL: 36},
                 {"Type", "Project", "What to do", "Claude's recommendation", "Evidence", "Quote", "Link", NOTE_COL},
                 {"FY27-29 exposure (TWh)": twh}, freeze_col=7)
    if len(act):
        add_decision_inputs(wb["Your actions"], list(act.columns), kinds)
    if "Proposals" in wb.sheetnames:
        wide = {"quote": 60, "rationale": 50, "source_url": 40, "source_title": 30, "current_value": 18,
                "proposed_value": 18, "project": 28, "phase": 22, "decision_note": 30}
        format_sheet(wb["Proposals"], {**{c: 12 for c in extra["proposals"].columns}, **wide}, set(wide),
                     {"FY27-29 exposure (TWh)": twh}, freeze_col=5)
    if "Issues" in wb.sheetnames:
        format_sheet(wb["Issues"],
                     {"Issue": 7, "Status": 8, "Priority": 11, "Owner": 8, "Project": 28, "FY27-29 exposure (TWh)": 10,
                      "Category": 13, "Description": 60, "Action": 55, "Due": 11, "How surfaced": 30, "Resolution": 35},
                     {"Project", "Description", "Action", "How surfaced", "Resolution"},
                     {"FY27-29 exposure (TWh)": twh}, freeze_col=3)
    format_sheet(wb["Timing review"],
                 {"Rank": 6, "Priority": 8, "FY27-29 exposure (TWh)": 10, "Share of FY27-29 timing exposure": 10,
                  "Cum share FY27-29": 10, "Project": 30, "State": 7, "Status (Renewmap)": 13, "Developer": 18, "Owner": 18, "NSP": 16,
                  "Total MW": 9, "MW basis": 13, "MW basis confidence (overrides)": 14, "Unbuilt MW": 9,
                  "Phases (MW @ date status p.prob)": 42, "Modelled first load (unloaded capacity)": 18,
                  "Project commissioning_date (model)": 13, "Date source": 16, "Maturity": 11, "Project probability": 10,
                  "Evidence basis": 24, "Evidence detail (key note)": 60, "Evidence date": 12, "Evidence date note": 26,
                  "Evidence age (months at as-of)": 10, "Flags": 55, "Next check": 70, "Basis source": 12},
                 {"Phases (MW @ date status p.prob)", "Evidence basis", "Evidence detail (key note)", "Evidence date note",
                  "Flags", "Next check", "Developer", "Owner", "NSP", "Project"},
                 {**{c: twh for c in timing_df.columns if "TWh" in c or "incr" in c.lower()},
                  **{c: pct for c in timing_df.columns if "share" in c.lower()},
                  "Total MW": "0.0", "Unbuilt MW": "0.0", "Project probability": "0.00", "Evidence age (months at as-of)": "0.0",
                  "Evidence date": "yyyy-mm-dd", "Project commissioning_date (model)": "yyyy-mm-dd"}, freeze_col=4)
    format_sheet(wb["Phases"],
                 {"Rank": 6, "Project": 30, "State": 7, "Project status": 13, "Phase": 32, "MW": 9, "First-operation date": 13,
                  "Modelled date": 22, "Phase status": 16, "Maturity": 11, "Confidence": 11, "Probability (medium)": 11,
                  "Implied row": 8, "Phase note": 80, "Source": 50},
                 {"Phase note", "Source", "Phase", "Project"}, {"MW": "0.0", "Probability (medium)": "0.00",
                                                              "First-operation date": "yyyy-mm-dd"})
    format_sheet(wb["Existing fleet (context)"],
                 {"Rank": 6, "Project": 30, "State": 7, "Developer": 18, "Owner": 18, "NSP": 16, "Total MW": 9, "MW basis": 13,
                  "Undated planned MW (timing is status default)": 16, "Note": 70},
                 {"Note", "Project", "Developer", "Owner"},
                 {**{c: twh for c in ctx_df.columns if "TWh" in c or "incr" in c.lower()},
                  "Share of fleet-fill FY30 growth": pct, "Total MW": "0.0",
                  "Undated planned MW (timing is status default)": "0.0"})

    ws = wb.create_sheet("Notes")
    ws.column_dimensions["A"].width = 44
    for col in "BCDEF":
        ws.column_dimensions[col].width = 16
    ws.column_dimensions["B"].width = 110

    def line(a="", b="", bold=False):
        ws.append([a, b])
        r = ws.max_row
        ws.cell(r, 1).alignment = WRAP
        ws.cell(r, 2).alignment = WRAP
        if bold:
            ws.cell(r, 1).font = Font(bold=True)

    line("Near-term project review list", "", True)
    line("Generated", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))  # also the build id used by the decision import
    line("As-of date (evidence age)", as_of.isoformat())
    line("Renewmap snapshot", f"{snapshot.name} ({n_dc} Data Centre projects; {n_fc} in the NEM forecast)")
    line("Forecast used", "outputs/forecast_fy25_fy36/project_year_forecast.csv (medium for ranking; low/high for sensitivity). "
                          "project_month_forecast.csv is not used (see data checks).")
    line("Financial years", "FY28 = Jul 2027 to Jun 2028 (year column 2028). Increments are FYxx minus FY26, in TWh.")
    line()
    line("Method", "", True)
    line("Your actions", "Everything that needs the user's judgement or manual work, ranked: agent proposals awaiting accept/reject, "
                         "items the agent could not resolve, and open issues owned by 'You'. Sorted by priority tier, then by "
                         "the project's FY27-29 exposure.")
    line("How to decide", "Fill in the yellow 'Your decision' drop-down (and 'Your note' where needed), save, close, and tell "
                          "Claude. Proposals: agree with Claude = apply Claude's recommendation; keep model as is = no change; "
                          "other (see note) = do what the note says; defer = leave for the next review. Issues: done (see note) / "
                          "drop / defer. The next rebuild copies your entries into data/review_proposals.csv and "
                          "data/review_issues.csv (import_review_decisions.py), so nothing is lost. Decided rows stay here as "
                          "'4 Decided, not yet applied' (you can still change them) until Claude applies them.")
    line("FY27-29 exposure", "Priority metric (FY27-FY29 are the priority years): medium growth over FY26 summed over FY27, FY28 "
                             "and FY29, in TWh. A project that loads early and large scores high; one that only loads in FY29 scores low.")
    line("Priority tiers", "A = projects making up the first 50% of FY27-29 timing exposure (in rank order), B = the next 30%, "
                           "C = the rest. Issues can carry Scheduled / Watch / Low / Housekeeping instead.")
    line("Timing review group", "Projects whose growth comes from capacity not yet loaded: Renewmap status Construction, "
                                "Commissioning or Development (unless every recorded phase is built), plus Operating projects with any "
                                "future (non-built) phase, dated or undated, in capacity_phases.csv. Ranked by FY27-29 exposure "
                                f"(tie-break FY30 increment). Top {args.top_n} plus any project with FY28 increment >= "
                                f"{args.min_fy28} TWh, plus {', '.join(ALWAYS_LIST)} if they fall below the cut ('included by request').")
    line("Shares", "Shares and cumulative shares are of the whole timing group (all eligible projects, not only the listed ones), "
                   "accumulated in rank order.")
    line("Issues log", "data/review_issues.csv: data clean-ups, housekeeping, scheduled and watch items not tied to a listed project's "
                       "next check. Owner 'You' items appear in Your actions.")
    line("Proposals", "data/review_proposals.csv: agent first-pass findings per project (proposed change, source, verbatim quote, "
                      "source date). decision / decision_note / decided_on come from 'Your decision' on the Your actions "
                      "sheet; Claude applies them to capacity_phases.csv / review_notes.csv, sets applied_on and reruns the forecast.")
    line("Existing-fleet group", "Operating projects with no future phases, and projects whose phases are all built. Growth is fill of loaded capacity, governed by the fill pace "
                                 "fitted to AEMO Quarterly Energy Dynamics metering. Top 10 by FY30 increment, context only.")
    line("Modelled first load", "Earliest dated non-built phase. If none, the project commissioning_date from the forecast, tagged "
                                "'default timing' (status/DA-derived) or 'already loaded'. Undated planned phases are timed by status "
                                "assumptions and maturity delay, not by a date.")
    line("Phase probability (medium)", "built 1.00; under construction = Construction status probability; planned = maturity probability "
                                       "(advanced .28, progressing .10, early .04), as in renewmap_forecast.project_probability.")
    line("Evidence date", "Most recent dated source behind the first-load date. Month-only dates are taken as the 15th. The 'Timing "
                          "research / Construction audit 3 Dec 2026' stamp is the review date, not evidence, and is ignored. From "
                          "review_notes.csv where present, else auto-parsed. Age = months from as-of.")
    line("Judgement columns", "Evidence basis/detail/date, date and MW flags and the next check are read from "
                              "data/review_notes.csv (keyed by identity); edit it and rerun. Auto flags: STALE (>6 "
                              "months), NO DATED EVIDENCE, DEFAULT DATE, MW ESTIMATE/PLACEHOLDER, MW SPLIT ASSUMED, STATUS.")
    line()
    line("Evidence ladder (strongest first)", "", True)
    for k, v in LADDER:
        line(k, v)
    line()
    line("Totals reconciliation (medium, NEM, TWh)", "", True)
    ws.append(["Status", "FY26-FY28 actual / expected", "FY26-FY30 actual / expected"])
    r0 = ws.max_row
    for c in range(1, 4):
        ws.cell(r0, c).font = Font(bold=True)
    for label, a28, e28, a30, e30 in s["recon"]:
        ws.append([label, f"{a28:.3f} / {e28:.3f}" if e28 is not None else f"{a28:.3f}",
                   f"{a30:.3f} / {e30:.3f}" if e30 is not None else f"{a30:.3f}"])
    line()
    line("Group coverage", "", True)
    line("Timing group (all eligible)", f"{s['n_all']} projects; FY28 growth {s['tot28']:.3f} TWh, FY30 growth {s['tot30']:.3f} TWh")
    line("Listed in Timing review", f"{s['n_sel']} projects covering {s['cov2729']:.1%} of FY27-29 exposure, {s['cov28']:.1%} of FY28 "
                                    f"and {s['cov30']:.1%} of FY30 timing-group growth")
    line("Existing-fleet group (Operating, no future phases)", f"FY28 growth {s['b28']:.3f} TWh, FY30 growth {s['b30']:.3f} TWh")
    line()
    line("Data checks and problems found (not fixed)", "", True)
    if problems:
        for p in problems:
            line("-", p)
    else:
        line("-", "none")


def print_summary(timing_df, s, problems):
    print(f"Timing group: {s['n_all']} projects; listed {s['n_sel']} covering {s['cov2729']:.1%} of FY27-29 exposure, "
          f"{s['cov28']:.1%} of FY28, {s['cov30']:.1%} of FY30 growth; {s['n_actions']} actions for you")
    if len(timing_df):
        print("Top 10 by FY27-29 exposure:")
        for _, r in timing_df.head(10).iterrows():
            print(f"  {r['Rank']:>2} {r['Priority']} {r['Project']:<40} {r['FY27-29 exposure (TWh)']:.3f}  first load {r['Modelled first load (unloaded capacity)']}")
    for label, a28, e28, a30, e30 in s["recon"]:
        exp = f"  (annual_totals {e28:.3f} / {e30:.3f})" if e28 is not None else ""
        print(f"  {label:<14} FY26-28 {a28:6.3f}  FY26-30 {a30:6.3f}{exp}")
    for p in problems:
        print("PROBLEM:", p)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--as-of", default=date.today().isoformat(), help="date for evidence age (default today)")
    ap.add_argument("--snapshot", default=None, help="Renewmap snapshot JSON (default: latest in data/renewmap/snapshots)")
    ap.add_argument("--top-n", type=int, default=30)
    ap.add_argument("--min-fy28", type=float, default=0.05, help="also list projects with FY28 increment >= this (TWh)")
    ap.add_argument("--no-import", action="store_true",
                    help="skip importing decisions typed in the existing workbook (they would be overwritten)")
    args = ap.parse_args()
    if not args.no_import:
        decisions.run()  # before the workbook is overwritten
    build(args)


if __name__ == "__main__":
    main()
