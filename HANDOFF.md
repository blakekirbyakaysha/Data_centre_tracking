# Handoff: data centre demand model (3 Dec 2026)

Read this first, then `RESEARCH_PLAN.md` for the evidence behind each number and
`README.md` for how the tools work. The FY36 calibration (below) is **uncommitted**
(`assumptions.json`, `RESEARCH_PLAN.md`, this file); 73 tests passing.

## State in one table

Snapshot `20261202T223120917703Z`. NEM, TWh per financial year.

| | FY25 | FY26 | FY30 | FY36 |
|---|---|---|---|---|
| Low | 3.5 | 4.3 | 13.1 | 28.9 |
| Medium | 4.0 | 4.9 | 17.3 | 36.9 |
| High | 5.1 | 6.3 | 22.9 | 54.4 |
| Metered / Oxford 2026 Step Change | 3.9 | 5.0 | 15.5 | 33.7 |
| Oxford Slower Growth / Accelerated Transition | | | 10.5 / 20.1 | 15.1 / 52.5 |

- Medium matches metered FY25 (+3%) and FY26 (-1%), and FY30 is above Oxford in all
  three scenarios, which is what the user asked for.
- **FY36 (calibrated 3 Dec, per the user's steer):** medium 36.9 sits just above
  Step Change (33.7), and high 54.4 just above Accelerated Transition (52.5). Low
  (28.9) cannot go lower: its no-pipeline floor is 25.4, against Slower Growth 15.1.
  Low and high were adjusted only to keep the ordering and were not specified by the
  user, so they are judgement calls.

## What changed this session

| Area | Change | Files |
|---|---|---|
| README | Removed three duplicated sections; documented segments and vintage ramp | `README.md` |
| Data refresh | New snapshot (4,048 projects); override list rebuilt, no analyst values lost | `data/manual_overrides.csv`, `projects.csv` |
| AWS Melbourne MW | 171 Leakes Rd 488 -> 120; Kinloch Court 200; Ferris Road 160 (all facility load, "Assumed (manual)") | `data/manual_overrides.csv` |
| Scenarios | Medium and high maturity probability, high timing, ramps (below) | `data/renewmap/scenarios/assumptions.json` |
| Code | `segment` override column + `ramp_up_by_segment`; `ramp_up_new` / `ramp_up_new_from` | `manual_overrides.py`, `renewmap_forecast.py` |
| Tests | 19 new (segments 11, vintage 8) | `test_sources.py` |
| Plan | Findings, corrected claims, results | `RESEARCH_PLAN.md` |

Current assumptions (details and sources in the plan):

- **Maturity probability** (advanced / progressing / early / stalled; the chance a
  Development-stage project is built): low 0.25 / 0.12 / 0.05 / 0, medium
  0.30 / 0.18 / 0.09 / 0.02, high 0.50 / 0.30 / 0.15 / 0.03. Advanced 0.30 is close to
  Oxford's 28% median completion.
- **Development timing** (all scenarios): spread equal over 6 years, maturity delay
  0 / 1 / 2 / 3 years; years to Development timing low 5, medium 4, high 4.
- **Ramp years** (older / newer capacity, newer = commissioned from 1 Jul 2022):
  low 12 / 7, medium 10 / 6, high 8 / 5. Newer = Oxford 2026 mean 7.1 x 1.2 / 1.0 /
  0.8. Older was fitted to metered FY25 and FY26 together (two parameters, two
  points: not validated).
- **Segment ramps are built but dormant**: no scenario sets `ramp_up_by_segment`.
  `segment_by_operator` still assigns a segment to each project and
  `forecast.json` reports it. A manual `segment` override beats the name match.

## How to run

```powershell
python -m unittest -q                                   # 73 tests, no network
python sources.py                                       # new snapshot (needs API key file; never print the key)
python renewmap_report.py data/renewmap/snapshots/PREV.json data/renewmap/snapshots/NEW.json
python manual_overrides.py data/renewmap_projects.json --output data/manual_overrides.csv
python renewmap_forecast.py data/renewmap/snapshots/NEW.json --start-year 2026 --end-year 2036
# to test assumptions without touching repo outputs:
python renewmap_forecast.py <snapshot> --start-year 2025 --end-year 2036 --assumptions <copy.json> --output-dir <scratch>
```

`--start-year 2025` gives FY25, which can be compared with metered 3.9 TWh and with
NGER operator energy. After rebuilding the overrides, diff old against new to confirm
no analyst values were dropped (it has been clean each time).

## Open items, in suggested order

1. **Commit** the FY36 calibration (`assumptions.json`, `RESEARCH_PLAN.md`,
   `HANDOFF.md`). Everything earlier is committed.
2. **FY36 pipeline volume: done** (see the table above). With every Development
   probability at zero the medium FY36 is 27.5 TWh, so the 36.9 result needs about 9
   TWh from the pipeline. Still open: whether low and high should follow the same
   logic (low is at its floor; high could instead be set well above Accelerated
   Transition), and whether the slower Development timing (4 years, spread over 6)
   is realistic for data centres; the evidence for it is only that it hits the target
   at moderate probabilities.
3. **NGER overshoot** (FY25, medium): NEXTDC 1.17x, AirTrunk 1.27x, CDC 1.35x, Equinix
   0.84x. Audit found no major phase-data error. Open: AirTrunk quotes IT MW and its own
   figures imply PUE about 1.2 against the model's 1.35; CDC's "built MW" includes
   redundancy (Infratil moved to leasable MW in Jun 2026, so not like-for-like).
4. **Data gaps.** PAC1 Leakes Road (no MW); EC5/EC6 and HU4/HU5 even splits;
   CDC Brooklyn mapping; the three new override rows (Hunter Horizon Park, NTL2,
   Singleton Station AI Campus); SkyLab / South East Adelaide (1.2 GW) disappeared
   from the snapshot, so check it. Leakes Rd 120, Kinloch 200 (secondary source) and
   Ferris Road 160 (midpoint estimate, range 120-200) are all assumptions.
5. **Housekeeping.** `DEFAULT_ASSUMPTIONS` in `renewmap_forecast.py` is stale (the JSON
   overrides it); `it_load_fraction` in the JSON is unused; the plan's "Status" heading
   still says 1 Dec; the plan's item 4 and 5 tables show older modelled MW and FY30
   figures.

## Corrections to earlier statements (don't repeat them)

- Oxford 2026 is **not** a committed/anticipated-only list. It weights every project
  in AEMO's connection request database, including Proposed, by a logistic model
  (median completion 28%; over a third of requests withdrawn in 12 months).
- The "AWS paper" ramp figures (hyperscale 15 / colocation 9 / enterprise 5) have no
  source. Do not cite them. The 2025 Oxford report (in `temp_docs/`) has real
  segment ramps (hyperscaler mean 14, co-locator 11, enterprise 10 years) but they are
  superseded by 2026 (mean 7.1, no segment split).
- "36% of 2025 ESOO projects cancelled" has no source in hand; the AEMO connection
  scorecard has nothing data-centre-specific (user checked).

## User steers and working agreements

- The model should **not sit below Oxford at FY30** in any scenario: the Renewmap
  pipeline is more current than Oxford's. Hyperscale should not be assumed slower to
  ramp, given AI demand.
- Ask before large code changes (the plan says so for ramp work). Small data fixes
  and documented calibrations were fine to do directly.
- Unmatched small operating sites are not worth chasing unless material.
- These steers and the Oxford benchmarks are saved in the project memory file
  `oxford-economics-benchmarks.md`.

## Practical notes

- `data/manual_overrides.csv` has a BOM and CRLF line endings. Python's `csv` round
  trip is byte-identical, so edit rows that way rather than with text replacement.
- Forecast and report outputs, snapshots, `temp_docs/` and the API key file are
  gitignored. `temp_docs/` holds the Oxford 2025 and 2026 PDFs, the Infratil HY27
  pack, NEXTDC FY26 and planning documents.
- `pdftotext` works; there is no PDF-to-image renderer, so diagrams in PDFs cannot be read.
- The scratch scripts used for calibration (grid searches over probabilities and
  ramps, the NGER comparison) lived in the session's temp folder and were not saved.
  Recreate them if needed; each runs the real forecast against an assumptions copy.
