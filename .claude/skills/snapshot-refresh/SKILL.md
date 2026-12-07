---
name: snapshot-refresh
description: Take a new Renewmap snapshot for the data centre tracker and carry it through - fetch, compare with the previous snapshot, build the monthly pipeline report, rebuild the manual override review list, research missing project data (capacity basis, commissioning dates, MW) with sourced evidence, check stale overrides, and rerun the forecast. Use when the user asks to refresh, update or pull new Renewmap data, run the monthly update, or research override gaps.
---

# Snapshot refresh

Never print or commit the Renewmap API key (`data/renewmap_api_key.txt` or
`RENEWMAP_API_KEY`). Snapshots, reports and `outputs/` are git-ignored.

## 1. Fetch and report

```powershell
python sources.py
```

A successful run writes `data/renewmap/snapshots/<UTC timestamp>.json`, mirrors it to
`data/renewmap_projects.json` and rewrites the tracked `projects.csv`. A failure is logged in
`data/renewmap/renewmap_run_log.jsonl` and leaves saved data intact; report it, do not retry
in a loop. Then, with the previous and new snapshot in date order:

```powershell
python renewmap_compare.py <previous>.json <new>.json
python renewmap_report.py <previous>.json <new>.json
```

Summarise `data/renewmap/reports/monthly_update.md` for the user: status movements, new DA
approvals, entries and disappearances (a disappearance is not a cancellation), MW changes.

## 2. Overrides: what needs research

```powershell
python manual_overrides.py data/renewmap_projects.json --output data/manual_overrides.csv
```

This keeps every value already entered and lists projects missing capacity, capacity basis,
commissioning date (for Operating), DA approval dates or core fields. Also open
`data/renewmap/reports/manual_override_source_updates.csv`: `clear_override` rows (Renewmap
now matches) can be cleared; `review_difference` rows need a look before changing anything.
Nothing is cleared automatically.

Prioritise by forecast weight (Operating and Construction, large MW, NSW / VIC first);
small, low-probability Development projects rarely matter.

## 3. Research (subagents for volume)

For more than a handful of projects, split them across parallel `general-purpose` agents,
research only. For each project ask for: `capacity_basis` (`IT load` or `Facility load` -
only when a source states it), MW, first operation / commissioning date, and for each a
source URL, source date, verbatim quote and confidence. Rules:
- Never guess. Leave a cell blank when unverified; unknown basis is modelled as facility
  load and flagged, which is the honest default.
- Facility load = IT load x PUE. A planning document giving both rated facility MW and IT
  MW also gives a PUE data point (record it in `EVIDENCE.md` section 4).
- A campus total is not a first-stage size: if only part is built, propose phase rows for
  `data/capacity_phases.csv` (built / under construction / planned, each with its own date)
  rather than one commissioning date for the whole campus.
- Watch identity traps: one site under several names or operators (e.g. "Southgate" is used
  for several Firmus sites; CDC Brooklyn mapping), duplicates of the same building.

Verify quotes for anything that moves the forecast before writing it.

## 4. Apply

Write values into `data/manual_overrides.csv` (UTF-8 with BOM, CRLF; Python `csv` module),
with `notes`, and `basis_confidence` / `basis_evidence` for capacity basis (audit only,
never applied). `project_status` is context only. Phases go in `data/capacity_phases.csv`
(LF, no BOM). Snapshot comparisons always use raw Renewmap data, so overrides never show up
as Renewmap changes.

## 5. Rerun and record

```powershell
python regenerate_all.py           # uses the newest snapshot by default
```

Report the change in medium / low / high FY27-FY30 and FY36, split into "Renewmap changes"
and "our overrides" where it matters, and check the steers in `HANDOFF.md` section 7. Update
the snapshot named in `HANDOFF.md` section 1 and "Start here", add a dated entry to
`KNOWN_ISSUES.md`. If the refresh moved FY27-29 materially, offer the `quarterly-review`
skill.
