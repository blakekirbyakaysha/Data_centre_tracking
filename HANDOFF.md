# Handoff: data centre demand model (3 Dec 2026, end of day)

**Purpose of the next session:** the user will bring assumptions they want to
interrogate or change. This file is written for that: section 4 is the register of
every assumption (value, where it lives, basis, what it moves), section 6 is the
procedure for testing and applying a change, and section 7 lists the constraints any
change has to be checked against. `RESEARCH_PLAN.md` holds the evidence behind each
number; `README.md` explains the tools.

## 0. Later session, 3 Dec 2026: monthly engine and scenario restructure (commit 84d5391, branch monthly-engine-and-scenario-restructure)

Committed on branch `monthly-engine-and-scenario-restructure` (not merged to main). Changed: `renewmap_forecast.py`,
`manual_overrides.py`, `test_sources.py` (80 tests pass), `build_driver_analysis.py`,
`export_assumptions_workbook.py`, `assumptions.json`, `capacity_phases.csv` (new
`maturity` column), `manual_overrides.csv` (Marsden Park), README, RESEARCH_PLAN, this
file. Details and evidence: RESEARCH_PLAN "Monthly engine and scenario restructure".
In short:

- **Monthly time step.** `monthly_totals.csv` (scenario x region x month) is written
  every run; `--project-months` adds `project_month_forecast.csv`. Ramp entries are
  operating-year averages, so a linear N-year ramp is (t + 0.5) / N monthly.
- **Flat across scenarios:** PUE 1.35, existing utilisation 0.50, older ramp 8 years
  (refit: medium FY25 4.12 / FY26 4.97 vs metered 3.9 / 5.0).
- **`utilization_new`** (capacity from 1 Jul 2026): 0.45 / 0.50 / 0.60.
- **DA double count fixed:** DA floor applied after the maturity delay, not added.
- **Policy risk on unlodged DAs:** `maturity_delay_years.early` 3 / 2 / 1.
- **High:** Development timing 2 years (was 3).
- **Cooling / water sensitivity (sensitivity only, user decision):** `pue_new` + `pue_new_from`
  apply to IT-load capacity from 1 Jul 2026. Not set in any scenario. Driver analysis case
  1.25 / 1.45: medium FY36 34.4 / 35.8 (base 35.1). Facility-rated capacity is unaffected.
- **Marsden Park:** CDC Stage 2 uplift (to 743.5 MW IT) is pre-lodgement: planned phase
  rated `early`, 342 MW facility; project 1,072 MW.
- `outputs/scenario_assumptions.xlsx` was NOT regenerated: it was open in Excel. Close it
  and rerun `python export_assumptions_workbook.py`.
- **Medium FY30 brought back to ESOO (user approved 'option 1'):** medium Development timing
  3 -> 2 yrs; maturity probabilities advanced 0.18 -> 0.28 (Oxford median), progressing
  0.108 -> 0.10, early 0.054 -> 0.04; delays unchanged. FY30 14.14 -> 15.47, FY36 35.08 ->
  36.80. Why: Oxford says prospective projects are ~43% of Project Approach growth to FY30;
  ours were 4% (now about 12%, plus planned phases of Construction campuses). Oxford's
  published series is a 50/50 blend of its Project Approach and an Economic Approach, adopted
  because the pipeline may overstate demand.

Sections 2-4 and 7 below are updated for this; section 1 describes the last commit.

## 1. State of the repo

- Snapshot in use: `data/renewmap/snapshots/20261202T223120917703Z.json` (as-of 2 Dec 2026).
- At the last commit the working tree was clean. Recent commits:
  `348428f` (FY36 recalibration: Construction audit, Development x0.6, timing),
  `7b2a287` (charts, drivers and workbook scripts), then the latest commit, "Add ESOO
  regional comparison, complete assumptions workbook, housekeeping", which contains:
  - Housekeeping: `it_load_fraction` removed from the JSON, workbook and a test;
    `DEFAULT_ASSUMPTIONS` in `renewmap_forecast.py` documented as a test fixture; a
    missing assumptions file now raises an error instead of being recreated from it.
  - `export_assumptions_workbook.py`: now covers every assumption (new sheets Capacity
    phases and Project overrides; rules fixed in code; `ramp_up_by_segment`; excluded
    statuses; stale "mean 7.1" and "spread" wording fixed).
  - `build_scenario_charts.py`: ESOO 2026 regional projections (dashed) in every panel.
  - `build_driver_analysis.py`: the Development timing sensitivity is now base +/- 1 year
    (it was hard-coded 3 / 5, and 3 became the base).
  - `data/capacity_phases.csv`: Launceston note corrected (Stirling North, below).
  - Docs: this file, `RESEARCH_PLAN.md`, and a "Review outputs" section in `README.md`.
- 73 tests pass. All outputs in `outputs/` are regenerated and current.

## 2. Results now (NEM, TWh per financial year)

| | FY25 | FY26 | FY30 | FY36 |
|---|---|---|---|---|
| Low | 4.01 | 4.78 | 11.50 | 25.64 |
| Medium | 4.12 | 4.97 | 15.47 | 36.80 |
| High | 4.26 | 5.24 | 20.69 | 54.89 |
| Metered (AEMO site metering, via Oxford) | 3.9 | 5.0 | | |
| ESOO 2026 / Oxford Slower Growth | | 5.03 | 10.51 | 15.14 |
| ESOO 2026 / Oxford Step Change | | 5.03 | 15.45 | 33.69 |
| ESOO 2026 / Oxford Accelerated Transition | | 5.03 | 20.07 | 52.45 |

Medium by pipeline block and region: `outputs/forecast_drivers.xlsx` and
`outputs/scenario_demand_by_region.csv` (regenerated in the later session; the earlier
block and regional figures here were superseded). FY30 is still set mostly by existing
and under-construction capacity; FY36 is roughly a third each of existing, Construction
and Development.

The NEM total also includes NT (about 0.2 TWh medium FY36: projects with no network
recorded). **The user has decided not to tune QLD, SA or TAS to ESOO** (Oxford's project
list is unknown), so regional gaps are context, not targets.

## 3. How demand is calculated

Per project (or per phase, where `capacity_phases.csv` has rows):

`average MW = facility MW x utilisation x ramp share x probability`, **calculated for each
calendar month**; MWh = average MW x hours in the month, and a financial year is the sum
of its months. Facility MW = IT MW x PUE where capacity is recorded as IT load; facility
load is used as is; unknown basis is treated as facility load. Utilisation is
`utilization_new` for capacity commissioned from 1 Jul 2026, else `utilization`. The
ramp share starts from the commissioning month (phase date, override date, or the status
timing assumption plus maturity delay, with any DA-derived date as a floor) and follows
the ramp list as operating-year averages: (t + 0.5) / N for a linear N-year ramp. Probability depends on
status (Operating / Commissioning / Construction) or, for Development, on the maturity
rating (manual override, else from DA status).

## 4. Assumption register

All scenario values are in `data/renewmap/scenarios/assumptions.json` (low / medium /
high). Sensitivities are one-at-a-time on medium, NEM TWh, from
`outputs/forecast_drivers.xlsx` (base FY26 4.97, FY30 14.14, FY36 35.08). Sensitivity figures in the table below are from before the later session's restructure (section 0); current ones are in the workbook.

| # | Assumption | Low / Medium / High | JSON key | Basis | Medium sensitivity (FY26 / FY30 / FY36) | Pinned by |
|---|---|---|---|---|---|---|
| A1 | Mature utilisation, existing capacity | 0.50 all | `utilization` | AEMO 'around 50%', Oxford 51/47/45%, Equinix vs NGER. Flat: metering pins it | | Metered FY25/26 |
| A1b | Mature utilisation, capacity from 1 Jul 2026 | 0.45 / 0.50 / 0.60 | `utilization_new`, `utilization_new_from` | Our deviation (Oxford holds it flat). High: AI training near-flat, pre-leased (EPRI 75% / 57%, NEXTDC 0.61-0.66). Low: oversupply, idle contracted (Oxford 45%, Ireland ~44%) | 45% / 60%: FY36 32.5 / 40.2 | |
| A2 | PUE = rated facility MW / IT MW (IT-load capacity only) | 1.35 all | `pue` | Planning documents: 1.21-1.45, median 1.39 (7 sites, RESEARCH_PLAN). Not a scenario driver. Old low 1.5 / high 1.25 ran against the scenarios | 1.25 / 1.45: FY36 33.9 / 36.3 | Metered FY25/26 |
| A3 | Ramp, older capacity (before cut-off, and undated Operating) | 8 yrs all | `ramp_up` | Refit with utilisation fixed at 0.50 under the monthly engine: FY25 4.12 / FY26 4.97 (metered 3.9 / 5.0) | 7 / 9 yrs: FY26 5.13 / 4.79 | Metered FY25/26 |
| A4 | Ramp, newer capacity (commissioned from cut-off) | 7 / 6 / 5 yrs | `ramp_up_new` | Oxford 2026 **median** 6 yrs x 1.2 / 1.0 / 0.8 (Oxford mean is 7.1) | 5 yrs: 5.23 / 16.85 / 36.76; 7 yrs: 4.71 / 13.76 / 34.38 | Partly metered |
| A5 | Newer-ramp cut-off date | 1 Jul 2022 (all) | `ramp_up_new_from` | Oxford 2025 Rapid AI convention | 2020: 5.20 / 15.15 / 35.91; 2025: 4.42 / 14.38 / 35.91 | Metered |
| A6 | Construction probability | 0.90 / 0.95 / 1.0 | `status_probability.Construction` | Planning assumption; Oxford gives no construction-stage figure in text | 80%: 4.93 / 14.32 / 34.14; 100%: 4.93 / 15.40 / 36.51 | |
| A7 | Construction timing (undated) | 2 / 1 / 1 yrs | `status_timing_years.Construction` | Planning assumption; most big campuses now have dated phases | 0 yrs: FY30 15.85; 2 yrs: FY30 14.35; FY36 unchanged | |
| A8 | Development timing (first load, years after snapshot, before maturity delay) | 4 / 2 / 2 yrs (later session: high 3 -> 2 to reach Accelerated FY30; medium 3 -> 2 with re-graded probabilities to reach Step Change FY30) | `status_timing_years.Development` | Audit: campuses under way take 2-3 yrs from construction start to first hall. User rejected 5-6 yrs as not credible | 1 yr earlier: 4.93 / 15.96 / 36.67; 1 yr later: 4.93 / 14.84 / 34.08 | |
| A9 | Maturity probability (advanced / progressing / early / stalled) | L 0.15 / 0.072 / 0.03 / 0; M 0.28 / 0.10 / 0.04 / 0.012 (re-graded later session: advanced = Oxford median 28%); H 0.30 / 0.18 / 0.09 / 0.018 | `maturity_probability` | x0.6 of the earlier set, calibrated so medium FY36 sits just above Step Change. Argued by MW-weighted realisation (Oxford Step Change implies about 5.8 GW of new rated capacity at full load by FY36), not Oxford's 28% count median | x0.5: 4.93 / 14.91 / 28.77; x1.5: 4.93 / 15.35 / 43.06 | FY36 steer |
| A10 | Maturity delay (advanced / progressing / early / stalled) | 0 / 1 / 2 / 3 yrs, except early: low 3 / medium 2 / high 1 | `maturity_delay_years` | Our own stand-in for NSP start dates. `early` (DA not lodged) also carries policy risk: tighter approvals in low, fast-tracking in high (user: intervention most likely hits unlodged DAs) | none: FY36 36.7; +1 each: 33.0 | |
| A11 | DA status to maturity | Approved advanced, Assessment progressing, Not Submitted early, Not Approved / Withdrawn stalled | `da_status_maturity` | Judgement; overridden per project by `maturity` in overrides | | |
| A12 | Development spread | [1.0] (off) | `development_spread` | Off: not in Oxford's method and double-counts with the ramp. **User rejected spread** | 4 yrs: FY36 32.79; 6 yrs: FY36 30.35 | |
| A13 | Fallback probability (other statuses, no maturity) | 0.5 / 0.5 / 0.7 | `project_probability` | Rarely used | | |
| A14 | DA timing defaults | 1.5 yrs approval, 2 yrs build | not in JSON (code defaults; per-scenario keys `da_approval_years`, `build_years` work) | Only for Development projects with DA dates; now a floor on the maturity-delayed date, not added to it (double count fixed). Build 2 yrs has no source: Construction audit suggests 2-3; 2.5 would be better supported (FY36 effect under 1 TWh) | | |
| A15 | Segment ramps | not set | `ramp_up_by_segment` | Built but dormant; user steer: hyperscale not slower | | |
| A16 | Planned phases of Construction campuses | Development maturity probability; undated ones use Development timing | rule in code | Construction audit 3 Dec | see section 5 | |

The sensitivity chart is `outputs/forecast_sensitivity.png`. Rows marked yellow in the
workbook move FY26 by more than 5%: metered data pins those (A1-A5), so changing one needs
a refit of the others (normally A3 against metered FY25 3.9 / FY26 5.0).

## 5. Project-level assumptions (judgement calls worth interrogating)

In `data/capacity_phases.csv` (83 rows) and `data/manual_overrides.csv` (180 projects with
an applied override). Both are now listed in full in `outputs/scenario_assumptions.xlsx`.

- **Construction audit (3 Dec, desktop, mostly aggregator sources):** AirTrunk MEL2 118
  under construction (Dec 2027) + 2 x 118 planned (2029, 2030); STACK MEL02 126 (Sep 2027)
  + 126 planned (2028); AWS Ferris Road 80 (Jan 2028) + 80 planned; Lanceley Place 90
  (Jul 2028); Southgate Launceston 42 (Jul 2027) + 42 (Jan 2028) + 20 planned; AWS Kinloch
  Court 200 and AWS 171 Leakes Rd 120 all planned (no evidence of works); Davis Road 55
  (2029) + 77 (2031) planned; NEXTDC S4 stages 2-4 and M3 Stages 6-7 planned. MEL2, MEL02
  and Ferris splits are by building count (no stage MW published).
- **Estimated MW (no published figure):** Kinloch Court 200, Ferris Road 160, Leakes Rd 120
  (facility). Laverton One first tranche 20 MW is a placeholder.
- **Davis Road resolved:** NSW portal 180 MW power consumption and our 132 MW IT are
  consistent (ratio 1.36 = facility vs IT), not a conflict.
- **Marsden Park (later session):** SSD stage 2 (MP2/MP5, within the approved 720 MW / 504 MW
  IT SSD) stays under construction, unconfirmed. CDC's separate "Stage 2" SSD, the uplift to
  743.5 MW IT, is pre-lodgement and in community engagement (user, 3 Dec): planned phase rated
  `early`, 342 MW facility (239.5 MW IT x 1.43, the approved SSD's ratio); project total
  1,072 MW facility.
- **Other project data:** user is content to leave the remaining items until review or the
  next Renewmap update.
- **Southgate:** "Southgate" is ambiguous (Firmus uses it for Launceston, George Town,
  Wesley Vale, Stirling North and Tailem Bend); name the site. **Stirling North** (SA,
  1500 MW): user says the Firmus/CDC partnership is not going ahead but the site seems to
  remain in development, chance unclear; it is already Development / early (0.054, 0.30 TWh
  medium FY36), unchanged. Launceston (TAS, 104 MW) stays as audited.
- Top 10 projects are about a third of medium FY36 (CDC Marsden Park leads).

## 6. How to test and apply a change

1. **Try it on a copy first.** Copy the JSON (or the phases / overrides CSV) to the session
   scratchpad, edit the copy, then run against it:
   ```powershell
   python renewmap_forecast.py data/renewmap/snapshots/20261202T223120917703Z.json --start-year 2025 --end-year 2036 --assumptions <copy.json> [--phases <copy.csv>] [--overrides <copy.csv>] --output-dir <scratch dir>
   ```
   Read `annual_totals.csv` in the scratch dir. Note the forecast's default `--output-dir`
   is `data/renewmap/scenarios`; always pass one. For many variants, a small Python loop
   calling `build_forecast(payload, assumptions, 2025, 2036, as_of=..., phases_path=...)`
   (as `build_driver_analysis.py` does) is faster; earlier scratch versions were not kept.
2. **Check the constraints in section 7.**
3. **Apply.** Edit `assumptions.json` by JSON round trip (`json.dumps(obj, indent=2)` plus
   the trailing newline reproduces it byte for byte). Edit the CSVs with Python's `csv`
   module, keeping encoding and line endings (`manual_overrides.csv` has a BOM and CRLF;
   `capacity_phases.csv` is LF, no BOM). `project_status` in the overrides file is context
   only and never applied: to treat a Construction project as Development, add an undated
   `planned` phase covering its capacity.
4. **Regenerate everything:**
   ```powershell
   $S = "data/renewmap/snapshots/20261202T223120917703Z.json"
   python -m unittest -q
   python renewmap_forecast.py $S --start-year 2025 --end-year 2036 --output-dir outputs/forecast_fy25_fy36
   python build_scenario_charts.py $S outputs/forecast_fy25_fy36 --output-dir outputs   # charts + ESOO comparison
   python build_driver_analysis.py $S                                                  # blocks, top projects, sensitivities (~10 s)
   python export_assumptions_workbook.py                                               # fails if the xlsx is open in Excel
   ```
5. **Record it:** update `RESEARCH_PLAN.md` (the "FY36 calibration (3 Dec 2026, revised)"
   paragraph and the status table near the top), this file, and the `BASIS` text in
   `export_assumptions_workbook.py` if the reasoning for a value changes.

## 7. Constraints and user steers (check every change against these)

- **Metered fit:** medium FY25 about 3.9 (now 4.12, +6%) and FY26 about 5.0 (now 4.97, -1%).
  Low and high FY26 are 4.78 / 5.24 (they differ only through the newer ramp and Construction).
  Moving A1-A5 breaks this unless the older ramp (A3) is refitted. A1, A2 and A3 are flat
  across scenarios by user decision (3 Dec, later session).
- **FY30:** the steer is "not below Oxford in any scenario". Now low 11.50 vs 10.51, medium
  15.47 vs 15.45 (only just: small cuts to Construction, the newer ramp or Development timing
  push it below), high 20.69 vs 20.07.
- **FY36:** medium near, but above, Step Change 33.69 (now 36.80, +9.2%: accepted as the cost
  of matching FY30). Low and high were
  moved in step with medium to keep the ordering; the user has not set targets for them.
- **Ordering** low < medium < high in every year.
- **Structure:** prefer Oxford-consistent mechanisms (probability x rated MW x ramp x mature
  load; one start date and a ramp per project). Every lever must be defensible to the user's
  team; say plainly when a lever is our own invention.
- **Rejected, do not propose again:** Development spread; Development first load 5-6 years
  after DA approval.
- **Dropped by the user:** existing-fleet missing-sites refit; tuning QLD / SA / TAS to ESOO.
- Hyperscale should not be assumed slower to ramp.
- Ask before large code changes; small data fixes and documented calibrations are fine. Do
  not commit unless asked.

## 8. Benchmarks and what Oxford does

- Oxford Economics 2026 forecast update for AEMO (PDF in `temp_docs/`) = ESOO 2026 data
  centre series (`temp_docs/data.xlsx`; filter `SubCategory == "Data Centre"`; `data
  (1).xlsx` is ESOO 2025). ESOO's "Committed & Anticipated" equals Step Change and "High
  Data Centre Sensitivity" equals Accelerated Transition.
- Oxford per project: probability (logistic on connection status, median 28% by count) x
  rated MW x ramp (NSP-supplied start; min 5 / median 6 / mean 7.1 / max 15 yrs; Slower
  Growth 20% slower, Accelerated 20% faster) x mature load (51% hyperscaler / 47%
  co-locator / 45% other). No phases, no spread. Existing data centres modelled bottom-up.
  Renewmap has no start dates for Development projects, so A7, A8 and A10 are our stand-ins.
- FY26 Oxford: 2.2 GW rated, 1.4 GW IT installed, about 0.58 GW average draw.
- Rough implication used for A9: Step Change FY36 33.7 TWh = 3.85 GW average, less about
  1.05 GW from the existing fleet, at about 48% mature load gives about 5.8 GW of new rated
  capacity at full load by FY36, against 4.4 GW Renewmap listed as under construction before
  the audit. This is approximate arithmetic, not a published figure.

## 9. Other open items (lower priority)

- NGER overshoot (FY25, medium): NEXTDC 1.17x, AirTrunk 1.27x, CDC 1.35x, Equinix 0.84x;
  likely capacity basis (AirTrunk IT MW, implied PUE about 1.2; CDC "built MW" includes
  redundancy).
- Data gaps: PAC1 Leakes Road (no MW); EC5/EC6 and HU4/HU5 even splits; CDC Brooklyn
  mapping; SkyLab / South East Adelaide (1.2 GW) dropped out of the snapshot; NT projects
  with no network recorded.

## 10. Corrections to earlier statements (do not repeat)

- Oxford 2026 is not a committed/anticipated-only list; it weights every connection request.
- The "AWS paper" ramps (15 / 9 / 5) have no source; Oxford 2025 segment ramps are
  superseded by 2026.
- "36% of 2025 ESOO projects cancelled" has no source.
- Per-project spread does not reflect Oxford's method.
- The newer ramp is Oxford's median (6), not the mean (7.1).

## 11. Practical notes

- In this environment the Bash tool mangles long `<<'EOF'` heredocs that contain quotes;
  write Python edit scripts to the scratchpad with the Write tool and run them.
- `outputs/`, snapshots, `temp_docs/` and the API key file are gitignored. Never print the
  API key.
- Excel is installed (PowerShell COM works); LibreOffice and Node are not (the dataviz
  palette validator cannot run; chart colours are the reference palette's first three
  slots). The user often has workbooks open; never kill Excel. Headless Edge screenshots
  work for checking the HTML chart:
  `msedge --headless=new --window-size=1300,1500 --screenshot=<png> file:///C:/Dev/Data_centre_tracking/outputs/scenario_demand_by_region.html`.
- `pdftotext` works; there is no PDF-to-image renderer.
- Victorian planning register pages returned HTTP 403 to research agents.
- Project memory holds the benchmarks and steers (`oxford-economics-benchmarks.md`,
  `esoo-regional-benchmarks.md`).
