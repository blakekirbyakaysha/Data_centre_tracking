# Handoff: data centre demand model (3 Dec 2026, end of day)

**Purpose of the next session:** the user will bring assumptions they want to
interrogate or change. This file is written for that: section 4 is the register of
every assumption (value, where it lives, basis, what it moves), section 6 is the
procedure for testing and applying a change, and section 7 lists the constraints any
change has to be checked against. `RESEARCH_PLAN.md` holds the evidence behind each
number; `README.md` explains the tools.

## 1. State of the repo

- Snapshot in use: `data/renewmap/snapshots/20261202T223120917703Z.json` (as-of 2 Dec 2026).
- Everything is committed; the working tree was clean at handoff. Recent commits:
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
| Low | 3.53 | 4.30 | 12.04 | 27.01 |
| Medium | 4.01 | 4.93 | 15.13 | 35.91 |
| High | 5.14 | 6.34 | 20.13 | 55.21 |
| Metered (AEMO site metering, via Oxford) | 3.9 | 5.0 | | |
| ESOO 2026 / Oxford Slower Growth | | 5.03 | 10.51 | 15.14 |
| ESOO 2026 / Oxford Step Change | | 5.03 | 15.45 | 33.69 |
| ESOO 2026 / Oxford Accelerated Transition | | 5.03 | 20.07 | 52.45 |

Medium FY36 by block (`outputs/forecast_drivers.xlsx`): existing fleet 10.7,
Commissioning 0.3, Construction 12.5, Development 12.4 (advanced 2.2, progressing 6.2,
early 4.0, stalled 0.1). FY30: existing 9.3, Commissioning 0.2, Construction 5.4,
Development 0.2. FY30 is set almost entirely by existing and under-construction capacity;
FY36 is roughly a third each.

Regions, FY26 / FY30 / FY36 (model medium vs ESOO 2026 Step Change; full low / high and all
three ESOO scenarios in `outputs/scenario_demand_by_region.csv` and the charts):

| | Model medium | ESOO Step Change |
|---|---|---|
| NSW (incl. ACT) | 3.19 / 8.12 / 18.34 | 3.29 / 8.57 / 17.23 |
| VIC | 1.35 / 6.25 / 13.51 | 1.54 / 6.08 / 12.56 |
| QLD | 0.27 / 0.37 / 2.04 | 0.08 / 0.08 / 0.08 (flat in every scenario) |
| SA | 0.12 / 0.18 / 1.21 | 0.12 / 0.15 / 2.51 |
| TAS | 0.00 / 0.20 / 0.62 | 0.00 / 0.57 / 1.30 |

The NEM total also includes NT (about 0.2 TWh medium FY36: projects with no network
recorded). **The user has decided not to tune QLD, SA or TAS to ESOO** (Oxford's project
list is unknown), so regional gaps are context, not targets.

## 3. How demand is calculated

Per project (or per phase, where `capacity_phases.csv` has rows):

`average MW = facility MW x utilisation x ramp share x probability`, and TWh = average MW
x 8,760 / 1e6. Facility MW = IT MW x PUE where capacity is recorded as IT load; facility
load is used as is; unknown basis is treated as facility load. The ramp share starts from
the commissioning date (phase date, override date, DA-derived date, or the status timing
assumption, in that order) and rises linearly over the ramp length. Probability depends on
status (Operating / Commissioning / Construction) or, for Development, on the maturity
rating (manual override, else from DA status).

## 4. Assumption register

All scenario values are in `data/renewmap/scenarios/assumptions.json` (low / medium /
high). Sensitivities are one-at-a-time on medium, NEM TWh, from
`outputs/forecast_drivers.xlsx` (base FY26 4.93, FY30 15.13, FY36 35.91).

| # | Assumption | Low / Medium / High | JSON key | Basis | Medium sensitivity (FY26 / FY30 / FY36) | Pinned by |
|---|---|---|---|---|---|---|
| A1 | Mature utilisation (of facility capacity) | 0.45 / 0.50 / 0.60 | `utilization` | Draw-based sources (EPRI, NEXTDC billed vs drawn); fitted with A3 to metered FY25/FY26 | 45%: 4.44 / 13.62 / 32.32; 55%: 5.42 / 16.64 / 39.51 | Metered FY25/26 |
| A2 | PUE (applied to IT-load capacity only) | 1.50 / 1.35 / 1.25 | `pue` | Planning assumption; AirTrunk's figures imply about 1.2 | 1.25: 4.65 / 14.44 / 34.72; 1.45: 5.21 / 15.82 / 37.11 | Metered FY25/26 |
| A3 | Ramp, older capacity (before cut-off, and undated Operating) | 12 / 10 / 8 yrs | `ramp_up` | Fitted with A1 to metered FY25 and FY26 (two parameters, two points) | 8 yrs: 5.30 / 15.15 / 35.91; 12 yrs: 4.62 / 15.01 / 35.91 | Metered FY25/26 |
| A4 | Ramp, newer capacity (commissioned from cut-off) | 7 / 6 / 5 yrs | `ramp_up_new` | Oxford 2026 **median** 6 yrs x 1.2 / 1.0 / 0.8 (Oxford mean is 7.1) | 5 yrs: 5.23 / 16.85 / 36.76; 7 yrs: 4.71 / 13.76 / 34.38 | Partly metered |
| A5 | Newer-ramp cut-off date | 1 Jul 2022 (all) | `ramp_up_new_from` | Oxford 2025 Rapid AI convention | 2020: 5.20 / 15.15 / 35.91; 2025: 4.42 / 14.38 / 35.91 | Metered |
| A6 | Construction probability | 0.90 / 0.95 / 1.0 | `status_probability.Construction` | Planning assumption; Oxford gives no construction-stage figure in text | 80%: 4.93 / 14.32 / 34.14; 100%: 4.93 / 15.40 / 36.51 | |
| A7 | Construction timing (undated) | 2 / 1 / 1 yrs | `status_timing_years.Construction` | Planning assumption; most big campuses now have dated phases | 0 yrs: FY30 15.85; 2 yrs: FY30 14.35; FY36 unchanged | |
| A8 | Development timing (first load, years after snapshot, before maturity delay) | 4 / 3 / 3 yrs | `status_timing_years.Development` | Audit: campuses under way take 2-3 yrs from construction start to first hall. User rejected 5-6 yrs as not credible | 1 yr earlier: 4.93 / 15.96 / 36.67; 1 yr later: 4.93 / 14.84 / 34.08 | |
| A9 | Maturity probability (advanced / progressing / early / stalled) | L 0.15 / 0.072 / 0.03 / 0; M 0.18 / 0.108 / 0.054 / 0.012; H 0.30 / 0.18 / 0.09 / 0.018 | `maturity_probability` | x0.6 of the earlier set, calibrated so medium FY36 sits just above Step Change. Argued by MW-weighted realisation (Oxford Step Change implies about 5.8 GW of new rated capacity at full load by FY36), not Oxford's 28% count median | x0.5: 4.93 / 14.91 / 28.77; x1.5: 4.93 / 15.35 / 43.06 | FY36 steer |
| A10 | Maturity delay (advanced / progressing / early / stalled) | 0 / 1 / 2 / 3 yrs (all) | `maturity_delay_years` | Our own stand-in for NSP start dates | none: 16.07 / 36.72 (FY30 / FY36); +1 each: 14.84 / 34.08 | |
| A11 | DA status to maturity | Approved advanced, Assessment progressing, Not Submitted early, Not Approved / Withdrawn stalled | `da_status_maturity` | Judgement; overridden per project by `maturity` in overrides | | |
| A12 | Development spread | [1.0] (off) | `development_spread` | Off: not in Oxford's method and double-counts with the ramp. **User rejected spread** | 4 yrs: FY36 32.79; 6 yrs: FY36 30.35 | |
| A13 | Fallback probability (other statuses, no maturity) | 0.5 / 0.5 / 0.7 | `project_probability` | Rarely used | | |
| A14 | DA timing defaults | 1.5 yrs approval, 2 yrs build | not in JSON (code defaults) | Only used where a project has DA dates | | |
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
- **Unresolved conflicts:** Davis Road, NSW portal says 180 MW power consumption vs our
  132 MW IT override; Marsden Park stage 2 kept under construction (plausible, unconfirmed);
  Marsden Park 1000 MW facility total kept (720 MW / 504 MW IT approved plus a proposed
  uplift).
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

- **Metered fit:** medium FY25 about 3.9 (now 4.01, +3%) and FY26 about 5.0 (now 4.93, -1%).
  Moving A1-A5 breaks this unless the older ramp (A3) is refitted.
- **FY30:** the steer is "not below Oxford in any scenario", **except medium, which the user
  accepted at 15.13 vs 15.45** (evidence-led, 3 Dec). Low 12.04 vs 10.51 and high 20.13 vs
  20.07 are above, high only just: small cuts to Construction or the newer ramp can push
  high below.
- **FY36:** medium near, but above, Step Change 33.69 (now 35.91, +6.6%). Low and high were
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
