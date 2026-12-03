# Handoff: data centre demand model (3 Dec 2026, after the FY36 recalibration)

Read this first, then `RESEARCH_PLAN.md` for the evidence behind each number and
`README.md` for how the tools work. Last commit is `15d70bc`. **Uncommitted:**
`data/renewmap/scenarios/assumptions.json` (spread off; Development timing -1 year and
probabilities x0.6), `data/capacity_phases.csv` (Construction audit), `README.md` and
`RESEARCH_PLAN.md` (ramp label, revised calibration), this file, a `.gitignore` line for
`outputs/`, and three new scripts (`build_scenario_charts.py`,
`export_assumptions_workbook.py`, `build_driver_analysis.py`). 73 tests pass. Outputs
were regenerated after the changes.

## Where we are

Snapshot `20261202T223120917703Z`. NEM, TWh per financial year.

| | FY25 | FY26 | FY30 | FY36 |
|---|---|---|---|---|
| Low | 3.5 | 4.3 | 12.0 | 27.0 |
| Medium | 4.0 | 4.9 | 15.1 | 35.9 |
| High | 5.1 | 6.3 | 20.1 | 55.2 |
| Metered / Oxford 2026 Step Change | 3.9 | 5.0 | 15.5 | 33.7 |
| Oxford Slower Growth / Accelerated Transition | | | 10.5 / 20.1 | 15.1 / 52.5 |

- Medium matches metered FY25 (+3%) and FY26 (-1%). **Medium FY30 is 2% below Oxford
  (15.13 vs 15.5); the user chose this (option "A: evidence-led") over keeping FY30 above
  Oxford**, because the Construction audit showed the pipeline is slower than modelled.
  Low and high FY30 stay above Slower Growth / Accelerated Transition.
- **FY36 calibrated 3 Dec (second attempt): medium 35.9**, 6.6% above Step Change. How:
  Construction audit (stage rows in `capacity_phases.csv`, later stages planned at
  Development probability), Development first load 1 year earlier (medium 3 years), and
  Development probabilities x0.6 in all scenarios. Ramp unchanged (median 6). Full
  reasoning in `RESEARCH_PLAN.md`, "FY36 calibration (3 Dec 2026, revised)".
- **Rejected by the user:** spread (not Oxford), and delaying Development first load to
  5-6 years after DA approval ("nobody would believe" it). Do not propose either again.

## What Oxford actually does (verified from the 2026 PDF, `temp_docs/`)

Per project: probability x rated MW x ramp x mature load (51% hyperscaler / 47%
co-locator / 45% other). One rated capacity per project, **no phases, no spread**. The ramp
is the only build-out mechanism, per project, from a start date supplied by network service
providers (min 5, median 6, mean 7.1, max 15 years; Slower Growth 20% slower, Accelerated
20% faster). Probability comes from a logistic model on connection status (median 28%).
Existing data centres are modelled separately, bottom-up from surveys and operator
interviews. Renewmap has no start dates for Development projects, so our Construction and
Development timings and the maturity delay are our own stand-ins for those dates.

## What drives the forecast (`outputs/forecast_drivers.xlsx`, `outputs/forecast_sensitivity.png`)

Regenerated after the audit. Medium FY36, TWh: existing fleet 10.7, Commissioning 0.3,
Construction 12.5, Development 12.4 (advanced 2.2, progressing 6.2, early 4.0). The
sensitivity table in the workbook is current; the earlier figures in this file are
superseded. FY36 is now carried roughly a third each by the existing fleet, Construction
and Development.

## ESOO regional comparison (`temp_docs/data.xlsx` = ESOO 2026, `data (1).xlsx` = ESOO 2025)

Both are xlsx (not csv); filter `SubCategory == "Data Centre"`. Details in memory file
`esoo-regional-benchmarks.md`. Medium, FY26 / FY30 / FY36, model against ESOO 2026 Step
Change (TWh):

| | Model | ESOO Step Change |
|---|---|---|
| NSW (incl. ACT) | 3.2 / 8.5 / 18.0* | 3.29 / 8.57 / 17.23 |
| VIC | 1.35 / 8.1 / 15.7* | 1.54 / 6.08 / 12.57 |
| QLD | 0.27 / 0.31 / 1.7* | 0.08 flat to 2050 |
| SA | 0.12 / 0.18 / 0.8* | 0.12 / 0.15 / 2.51 |
| TAS | 0.00 / 0.22 / 0.67* | 0.00 / 0.57 / 1.30 |

*Superseded. Medium after the audit, FY26 / FY30 / FY36: NSW 3.19 / 8.12 / 18.3, VIC
1.35 / 6.26 / 13.5, QLD 0.27 / 0.37 / 2.0, SA 0.12 / 0.18 / 1.2, TAS 0.00 / 0.20 / 0.62
(`outputs/scenario_demand_by_region.csv`). VIC FY30 is now +3% on ESOO (was +33%), and
NSW FY30 is 5% below.

- The NEM FY26 total matches only because QLD's excess (+0.19) offsets NSW / VIC (-0.29).
  ESOO has QLD flat at 0.08 while the model's 17 operating QLD sites (53 MW) give 0.27.
  ESOO appears to miss existing QLD sites.
- **User caveats:** QLD interest has grown since ESOO 2026, and some existing data centres
  appear to be missing from ESOO for other states. We have not been told which sites.
  Ask, and offer to list operating sites by state with modelled FY26 demand (NSW 51
  sites, VIC 20, QLD 17, SA 9).
- Like-for-like (excluding QLD) medium is about 6% low in FY26 (4.66 vs 4.95); utilisation
  0.53 would fix FY26 but overshoots FY25 by about 4%, so utilisation and the older ramp
  need a joint refit once the missing sites are known.
- VIC is above ESOO (FY30 +33%); SA and TAS are below at FY36 (even high is below Step
  Change). TAS: one 104 MW campus under construction gives 0.22 TWh at FY30 against
  ESOO's 0.57 (maybe a faster ramp for big construction-stage campuses; unconfirmed).
  SA proposals are all rated "early" or "stalled".
- ESOO 2026 "Step Change Committed & Anticipated" is identical to Step Change, and "High
  Data Centre Sensitivity" to Accelerated Transition, so committed and pipeline cannot be
  separated.

## Open items, in suggested order

1. **Done 3 Dec: FY36 calibration** (see above). Follow-ups from the audit: Davis Road
   (NSW portal says 180 MW power consumption vs 132 MW IT override); Southgate (one
   aggregator says Firmus/CDC scrapped the wider programme, unverified); Marsden Park
   stage 2 kept under construction (unconfirmed); MEL2 / MEL02 / Ferris Road stage MW are
   building-count splits. Victorian permit pages returned HTTP 403 to the research agents.
2. **Done 3 Dec: ramp label.** Newer ramps are now documented as Oxford's median (6 years
   x 1.2 / 1.0 / 0.8), not the mean 7.1. Moving to the mean (7) would cut medium FY30 to
   about 13.8.
3. **Existing-fleet baseline.** Get the list of missing sites from the user, then refit
   utilisation and the older ramp on a like-for-like basis (FY25 3.9, FY26 5.0 less sites
   Oxford lacks).
4. **QLD, SA, TAS.** Project-level `maturity` overrides in `manual_overrides.csv` need no
   code. A region-level multiplier would be a code change (ask first). Report regional
   numbers as expected values, and consider a high case where named big campuses are built.
5. **Commit** the uncommitted items above (user decides grouping; likely one commit for the
   calibration (assumptions, phases, docs), one for the three scripts and `.gitignore`).
6. **NGER overshoot** (FY25, medium): NEXTDC 1.17x, AirTrunk 1.27x, CDC 1.35x, Equinix
   0.84x. Open: AirTrunk quotes IT MW and its figures imply PUE about 1.2 against 1.35;
   CDC's "built MW" includes redundancy.
7. **Data gaps.** PAC1 Leakes Road (no MW); EC5/EC6 and HU4/HU5 even splits; CDC Brooklyn
   mapping; new override rows (Hunter Horizon Park, NTL2, Singleton Station AI Campus, NT
   with no network recorded); SkyLab / South East Adelaide (1.2 GW) dropped out of the
   snapshot. Leakes Rd 120, Kinloch 200 and Ferris Road 160 are assumptions.
8. **Housekeeping.** `DEFAULT_ASSUMPTIONS` in `renewmap_forecast.py` is stale;
   `it_load_fraction` in the JSON is unused; the plan's "Status" heading still says 1 Dec and
   its item 4 and 5 tables show older figures.

## Current assumptions (medium unless stated; low / high in the JSON and the workbook)

- Utilisation 0.45 / 0.50 / 0.60; PUE 1.50 / 1.35 / 1.25.
- Ramp years older / newer (newer = commissioned from 1 Jul 2022): low 12 / 7, medium
  10 / 6, high 8 / 5. Older fitted to metered FY25 and FY26 (two parameters, two points).
- Construction probability 0.90 / 0.95 / 1.0; timing 2 / 1 / 1 years.
- Development: maturity probability (advanced / progressing / early / stalled) low
  0.15 / 0.072 / 0.03 / 0, medium 0.18 / 0.108 / 0.054 / 0.012, high 0.30 / 0.18 / 0.09 /
  0.018; start 4 / 3 / 3 years; maturity delay 0 / 1 / 2 / 3 years; no spread.
- Planned stages of Construction campuses (in `capacity_phases.csv`) take the project's
  Development maturity probability.
- Segment ramps are built but dormant (`ramp_up_by_segment` unset).

## How to run

```powershell
python -m unittest -q                                   # 73 tests, no network
python sources.py                                       # new snapshot (needs API key file; never print the key)
python renewmap_forecast.py data/renewmap/snapshots/NEW.json --start-year 2025 --end-year 2036 --output-dir outputs/forecast_fy25_fy36
python build_scenario_charts.py data/renewmap/snapshots/NEW.json outputs/forecast_fy25_fy36 --output-dir outputs   # regional charts (html, png, csv)
python build_driver_analysis.py data/renewmap/snapshots/NEW.json                                                # drivers workbook + sensitivity chart (about 10 s)
python export_assumptions_workbook.py                                                                           # outputs/scenario_assumptions.xlsx (read-only view of the JSON)
# to test assumptions without touching repo outputs:
python renewmap_forecast.py <snapshot> --start-year 2025 --end-year 2036 --assumptions <copy.json> --output-dir <scratch>
```

`outputs/` is gitignored. The assumptions workbook is read-only: edit the JSON and
re-export. Edit the JSON by round-trip (`json.dumps(indent=2)` reproduces it byte for byte).

## Corrections to earlier statements (don't repeat them)

- Oxford 2026 is **not** a committed/anticipated-only list; it weights every connection
  request, including Proposed, by a logistic model (median 28%).
- The "AWS paper" ramp figures (hyperscale 15 / colocation 9 / enterprise 5) have no source.
  The 2025 Oxford report's segment ramps (14 / 11 / 10 years) are superseded by 2026.
- "36% of 2025 ESOO projects cancelled" has no source in hand.
- Per-project spread does **not** reflect Oxford's method and double-counts with the ramp.
  An earlier claim that per-project and pipeline-level spread are equivalent holds for NEM
  totals only, not for thin regions.

## User steers and working agreements

- Model should **not sit below Oxford at FY30** in any scenario. Hyperscale should not be
  assumed slower to ramp. Medium FY36 should sit near, but above, Step Change.
- The user wants every driver defensible to their team and prefers Oxford-consistent
  structure over tuning levers. Explain what drives a number, and say plainly when a lever
  is our own invention.
- Ask before large code changes. Small data fixes and documented calibrations were fine
  directly. Do not commit unless asked.
- Unmatched small operating sites are not worth chasing unless material.
- Benchmarks and steers are in the project memory (`oxford-economics-benchmarks.md`,
  `esoo-regional-benchmarks.md`).

## Practical notes

- `data/manual_overrides.csv` has a BOM and CRLF endings; edit it with Python's `csv`
  round trip, not text replacement. Several repo files are CRLF; git normalises on commit.
- Forecast and report outputs, snapshots, `temp_docs/` and the API key file are gitignored.
- `pdftotext` works; there is no PDF-to-image renderer. Node is not installed (the dataviz
  palette validator cannot run; the chart colours use the reference palette's first three
  slots unchanged). LibreOffice is not installed but Excel is (use PowerShell COM to
  recalculate or export). To eyeball a sheet: save as HTML from Excel, strip the
  `Main-File` link and script tag from the sheet file, then screenshot it with
  `msedge --headless --screenshot`. The user also has their own Excel open
  (`projects_check`); never kill Excel processes.
- Scratch calibration scripts lived in the session temp folder and were not saved; each ran
  the real forecast against an assumptions copy. `build_driver_analysis.py` now covers the
  one-at-a-time sensitivity case.
