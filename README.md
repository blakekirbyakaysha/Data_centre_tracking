# Data centre pipeline tracker

This project fetches Renewmap data, preserves successful dated snapshots, and
produces comparisons, pipeline/location reports, and a separate scenario-based
electricity-demand forecast.

## Setup

From the workspace root:

```powershell
python -m pip install -r requirements.txt
```

Place the Renewmap API key in `data/renewmap_api_key.txt`, or set the
`RENEWMAP_API_KEY` environment variable:

```powershell
$env:RENEWMAP_API_KEY = "your-key"
```

Do not print or commit the key. The key file and generated data are excluded
by `.gitignore`.

## Fetch a snapshot

```powershell
python sources.py
```

Each successful response is stored unchanged in
`data/renewmap/snapshots/<UTC timestamp>.json`, and the latest payload is
also mirrored at `data/renewmap_projects.json`. Failed attempts are recorded
in `data/renewmap/renewmap_run_log.jsonl`; they do not create or replace
snapshots.

Live HTTP or certificate failures are reported and leave existing saved data
intact.

Every successful refresh also overwrites `projects.csv` with the filtered
Renewmap data-centre projects. The export retains all available data-centre
columns, including sparse DA submission and DA approval timestamps. The CSV is
intended for direct NEM tracking, while retaining network labels such as
`Off-Grid` to monitor non-NEM trends.

Renewmap returns all energy projects. Compare and forecast keep only
`technology == "Data Centre"` unless you pass `--all-projects`. Reports default
to NEM-connected data centres for the detailed main pipeline. Off-grid data
centres in NSW, VIC, QLD, SA, TAS, and ACT are reported separately in a concise
side-interest section; they are not included in NEM state, stage, or REZ
totals. The report's `--all-projects` option includes other technologies but
keeps NEM and off-grid pipelines separate.

## Compare snapshots

```powershell
python renewmap_compare.py data/renewmap/snapshots/BEFORE.json data/renewmap/snapshots/AFTER.json
```

The JSON comparison is written to `data/renewmap/comparisons/`. Matched
projects require a stable identifier. Missing or duplicate identifiers are
reported rather than matched by name or position. A disappearance means only
that the project was absent from the later snapshot; cancellation requires an
observed cancellation-like status transition.

## Produce reports

Pass two or more snapshots in chronological order:

```powershell
python renewmap_report.py data/renewmap/snapshots/BEFORE.json data/renewmap/snapshots/AFTER.json
```

Outputs are written to `data/renewmap/reports/`. Use `monthly_update.md` as the
shareable summary: it shows current facility capacity by development status,
the development pipeline split by state and DA stage, month-to-month state/DA
stage and REZ capacity changes, status movements, new DA approvals, and
projects entering or disappearing from the snapshot. The state matrix is in
MW and includes Operating, Construction, Development by DA status,
Commissioning, and an active-pipeline total. Active-pipeline totals include Operating,
Construction, Commissioning, and Development; other and terminal statuses are
shown separately. Its changes section compares the latest
adjacent snapshot pair supplied.

`state_pipeline.csv` contains the current state-by-stage matrix, and
`state_pipeline_changes.csv` records the same cells before and after each
snapshot pair, including capacity and project-count changes.
`state_rez_pipeline.csv` and `state_rez_pipeline_changes.csv` provide REZ and
“No REZ recorded” capacity by state, both current and by snapshot pair.
`off_grid_summary.csv` and `off_grid_changes.csv` provide the corresponding
concise off-grid status totals and changes. `pipeline_summary.csv`,
`pipeline_changes.csv`, and `da_approvals.csv` provide other compact tables.
The detailed CSVs retain location counts and capacity, including LGA and
postcode. “No REZ recorded” is reported separately and should not be read as a
verified non-REZ location. Capacity totals use known, valid MW values only;
missing and invalid values are reported in the data-quality outputs. A project
disappearing from a snapshot is not treated as a confirmed withdrawal.

Each report run also writes `run_manifest.json`. It records the run ID,
snapshots used, and archived output filenames. A timestamped copy of every
report run is stored in `data/renewmap/reports/archive/<run-id>/`; the top-level
report files remain the latest-run convenience copies. If a report set existed
before the manifest was introduced, it is retained under a `pre-manifest-*`
archive entry.

## Maintain manual overrides

Edit `data/manual_overrides.csv` to correct or fill project data without
changing the preserved Renewmap snapshots. Match each row by the project's
stable Renewmap `id` in `project_id`; use one row per project. Supported
override columns are `capacity_mw`, `capacity_basis`, `rez`, `aemo_rez`,
`aemo_sub_region`, `state`, `council_area`, `network`, and
`commissioning_date`. Set `capacity_basis` to `IT load` or `Facility load`
only when verified; leave it blank when unknown. Unclassified capacity remains
flagged in reports and forecasts. `notes` is for analyst context. Leave other
cells empty to retain the snapshot value. Capacity must be a finite,
non-negative MW value.

After refreshing the snapshot, rebuild the review list from the latest saved
Renewmap payload with:

```powershell
python manual_overrides.py data/renewmap_projects.json --output data/manual_overrides.csv
```

This command does not contact Renewmap. It reads `data/renewmap_projects.json`,
selects data-centre projects that need review, and rewrites
`data/manual_overrides.csv` with their IDs and current source context. It does
not guess or fill override values. Any values and notes you have entered are
preserved. Empty rows that no longer meet the review criteria are removed.

The review list includes projects missing capacity or with an unclassified
capacity load basis, forecast timing that cannot be supplied by an existing
status assumption, operating projects without an explicit commissioning/
operation date, an approval datetime for an approved DA, or core report fields
(status, DA status, network, state, region, or council area). Operating
projects are listed without a date because the forecast otherwise treats them
as already fully ramped. The
`existing_commissioning_date` column shows a date already present in Renewmap;
enter a researched date in `commissioning_date` to model the ramp from that
date. Sparse optional groupings such as REZ and postcode do not by themselves
add every project to the list.

Report summaries and demand forecasts apply these overrides automatically.
For another CSV, pass `--overrides path\to\file.csv` to either command. Snapshot
comparisons continue to compare the original Renewmap data, so analyst
corrections are not mistaken for changes made by Renewmap.

Reports include `capacity_by_load_basis.csv` and a matching section in
`monthly_update.md`. These classify the raw Renewmap MW values as IT load,
facility load, or unclassified; they do not convert the capacity totals.
Forecasts cover NEM-connected projects only. Projects whose network (after
overrides) is anything other than `NEM` are left out and listed in
`excluded_non_nem_projects` in `forecast.json`; projects with no network recorded
are kept so the gap stays visible.

Facility load is defined as IT load x PUE (IT plus cooling and supporting
systems). Forecasts therefore apply PUE to registered IT load only; facility
load is used as-is and is never uplifted again. Capacity with no recorded basis
is modelled as facility load and flagged `unclassified_capacity_basis`.

Ramp start is taken from, in order: `commissioning_date` (override or Renewmap),
else the later of the status assumption and the DA-derived earliest date (DA
approval date, or DA submission date + `da_approval_years`, plus `build_years`;
both set per scenario in `assumptions.json`). DA dates only delay a project and
never bring it forward; operating projects are not affected. The result is
reported as `commissioning_date_source` (`renewmap`, `da_inferred` or
`status_assumption`).

`basis_confidence` and `basis_evidence` in the override CSV record the research
behind a `capacity_basis`; they are kept for audit and never applied.

Each report run also writes `run_manifest.json`. It records the run ID,
snapshots used, and archived output filenames. A timestamped copy of every
report run is stored in `data/renewmap/reports/archive/<run-id>/`; the top-level
report files remain the latest-run convenience copies. If a report set existed
before the manifest was introduced, it is retained under a `pre-manifest-*`
archive entry.

## Maintain manual overrides

Edit `data/manual_overrides.csv` to correct or fill project data without
changing the preserved Renewmap snapshots. Match each row by the project's
stable Renewmap `id` in `project_id`; use one row per project. Supported
override columns are `capacity_mw`, `capacity_basis`, `rez`, `aemo_rez`,
`aemo_sub_region`, `state`, `council_area`, `network`, and
`commissioning_date`. Set `capacity_basis` to `IT load` or `Facility load`
only when verified; leave it blank when unknown. Unclassified capacity remains
flagged in reports and forecasts. `notes` is for analyst context. Leave other
cells empty to retain the snapshot value. Capacity must be a finite,
non-negative MW value.

After refreshing the snapshot, rebuild the review list from the latest saved
Renewmap payload with:

```powershell
python manual_overrides.py data/renewmap_projects.json --output data/manual_overrides.csv
```

This command does not contact Renewmap. It reads `data/renewmap_projects.json`,
selects data-centre projects that need review, and rewrites
`data/manual_overrides.csv` with their IDs and current source context. It does
not guess or fill override values. Any values and notes you have entered are
preserved. Empty rows that no longer meet the review criteria are removed.

The review list includes projects missing capacity or with an unclassified
capacity load basis, forecast timing that cannot be supplied by an existing
status assumption, operating projects without an explicit commissioning/
operation date, an approval datetime for an approved DA, or core report fields
(status, DA status, network, state, region, or council area). Operating
projects are listed without a date because the forecast otherwise treats them
as already fully ramped. The
`existing_commissioning_date` column shows a date already present in Renewmap;
enter a researched date in `commissioning_date` to model the ramp from that
date. Sparse optional groupings such as REZ and postcode do not by themselves
add every project to the list.

Report summaries and demand forecasts apply these overrides automatically.
For another CSV, pass `--overrides path\to\file.csv` to either command. Snapshot
comparisons continue to compare the original Renewmap data, so analyst
corrections are not mistaken for changes made by Renewmap.

Reports include `capacity_by_load_basis.csv` and a matching section in
`monthly_update.md`. These classify the raw Renewmap MW values as IT load,
facility load, or unclassified; they do not convert the capacity totals.
Facility load is defined as IT load x PUE (IT plus cooling and supporting
systems). Forecasts therefore apply PUE to registered IT load only; facility
load is used as-is and is never uplifted again. Capacity with no recorded basis
is modelled as facility load and flagged `unclassified_capacity_basis`.

Ramp start is taken from, in order: `commissioning_date` (override or Renewmap),
else the later of the status assumption and the DA-derived earliest date (DA
approval date, or DA submission date + `da_approval_years`, plus `build_years`;
both set per scenario in `assumptions.json`). DA dates only delay a project and
never bring it forward; operating projects are not affected. The result is
reported as `commissioning_date_source` (`renewmap`, `da_inferred` or
`status_assumption`).

`basis_confidence` and `basis_evidence` in the override CSV record the research
behind a `capacity_basis`; they are kept for audit and never applied.
`import_research.py` folds a research workbook into the CSV:

```powershell
python import_research.py projects_check.xlsx --working-xlsb data\manual_overrides_working.xlsb
```

It sets only blank cells (use `--replace` to overwrite), leaves unresolved bases
blank, and writes a capacity only when it differs from the Renewmap snapshot.

Each report run also writes `run_manifest.json`. It records the run ID,
snapshots used, and archived output filenames. A timestamped copy of every
report run is stored in `data/renewmap/reports/archive/<run-id>/`; the top-level
report files remain the latest-run convenience copies. If a report set existed
before the manifest was introduced, it is retained under a `pre-manifest-*`
archive entry.

## Maintain manual overrides

Edit `data/manual_overrides.csv` to correct or fill project data without
changing the preserved Renewmap snapshots. Match each row by the project's
stable Renewmap `id` in `project_id`; use one row per project. Supported
override columns are `capacity_mw`, `capacity_basis`, `rez`, `aemo_rez`,
`aemo_sub_region`, `state`, `council_area`, `network`, and
`commissioning_date`. Set `capacity_basis` to `IT load` or `Facility load`
only when verified; leave it blank when unknown. Unclassified capacity remains
flagged in reports and forecasts. `notes` is for analyst context. Leave other
cells empty to retain the snapshot value. Capacity must be a finite,
non-negative MW value.

After refreshing the snapshot, rebuild the review list from the latest saved
Renewmap payload with:

```powershell
python manual_overrides.py data/renewmap_projects.json --output data/manual_overrides.csv
```

This command does not contact Renewmap. It reads `data/renewmap_projects.json`,
selects data-centre projects that need review, and rewrites
`data/manual_overrides.csv` with their IDs and current source context. It does
not guess or fill override values. Any values and notes you have entered are
preserved. Empty rows that no longer meet the review criteria are removed.

The review list includes projects missing capacity or with an unclassified
capacity load basis, forecast timing that cannot be supplied by an existing
status assumption, operating projects without an explicit commissioning/
operation date, an approval datetime for an approved DA, or core report fields
(status, DA status, network, state, region, or council area). Operating
projects are listed without a date because the forecast otherwise treats them
as already fully ramped. The
`existing_commissioning_date` column shows a date already present in Renewmap;
enter a researched date in `commissioning_date` to model the ramp from that
date. Sparse optional groupings such as REZ and postcode do not by themselves
add every project to the list.

Report summaries and demand forecasts apply these overrides automatically.
For another CSV, pass `--overrides path\to\file.csv` to either command. Snapshot
comparisons continue to compare the original Renewmap data, so analyst
corrections are not mistaken for changes made by Renewmap.

Reports include `capacity_by_load_basis.csv` and a matching section in
`monthly_update.md`. These classify the raw Renewmap MW values as IT load,
facility load, or unclassified; they do not convert the capacity totals.
Forecasts apply PUE to registered IT load and the scenario's IT-load fraction
to registered facility load. Unclassified capacity retains the historical
facility-capacity assumption and is flagged for review.

Each report run also writes
`data/renewmap/reports/manual_override_source_updates.csv`. It lists manual
overrides for which the latest raw snapshot now has a value, with both values
shown. `clear_override` means the values match and the manual cell can be
cleared to resume using Renewmap data; `review_difference` means the values
differ and should be checked before changing the override. No override is
cleared automatically.

## Forecast electricity demand

Edit the planning assumptions in
`data/renewmap/scenarios/assumptions.json`, then run:

```powershell
python renewmap_forecast.py data/renewmap/snapshots/SNAPSHOT.json --start-year 2026 --end-year 2035
```

Forecast JSON and CSV files are written to `data/renewmap/scenarios/`. The
model is separate from Renewmap snapshots. Capacity is MW; annual demand is
MWh/year; PUE is a facility-to-IT demand ratio; utilisation and probability
are fractions. Missing capacity or commissioning dates are identified rather
than invented.

Forecast years are Australian financial years ending 30 June: `--start-year
2026` is FY2025-26 (1 July 2025 to 30 June 2026). A project contributes from
its commissioning month to the end of that financial year, and each `ramp_up`
step is one financial year.

Status-based timing in `status_timing_years` (for projects with no
commissioning date) is counted from the as-of date, which defaults to the
date in the snapshot file name. A forecast window that starts in a past
financial year therefore does not move pipeline projects into the past. Pass
`--as-of YYYY-MM-DD` to override it.

Override dates may be entered as `YYYY-MM-DD` or day-first `D/MM/YYYY` (the
format Excel uses when it re-saves the CSV in an Australian locale).

### Development maturity

Development-status capacity, including `planned` phases of any project, is
weighted by a maturity rating rather than the flat `project_probability`:

- The rating is the `maturity` column in `manual_overrides.csv` (`advanced`,
  `progressing`, `early` or `stalled`). If that is blank, it comes from the
  project's DA status via `da_status_maturity` in the assumptions file
  (Approved = advanced, Assessment = progressing, Not Submitted = early,
  Not Approved or Withdrawn = stalled).
- Each scenario's `maturity_probability` gives the probability per rating.
  `advanced` equals that scenario's `project_probability`, so approved projects
  are unchanged.
- Projects with no rating keep `project_probability`. Construction, Operating
  and built or under-construction phases keep `status_probability`.
- `project_probability_source` in `forecast.json` shows `maturity_manual` or
  `maturity_da_status` where a rating was used.

Development capacity with no date is also spread over time. This covers
Development projects timed by `status_timing_years` (or by the DA-derived
floor) and undated `planned` phases, including remainders:

- `maturity_delay_years` delays the Development timing date by rating (e.g.
  early +1 year, stalled +2).
- `development_spread` then splits the capacity across consecutive years from
  that date. For example, `[0.25, 0.25, 0.25, 0.25]` lands a quarter at +0,
  +1, +2 and +3 years, and each share ramps from its own date.
- Dated phases, manual commissioning dates and non-Development projects are
  not spread.

### Capacity phases

Renewmap usually records a campus's planned full build-out, so a single
first-operation date would treat the whole campus as built and ramped since
its first hall opened. `data/capacity_phases.csv` splits a project's recorded
capacity into build phases that each ramp from their own date:

| column | meaning |
|---|---|
| `project_id` | Renewmap project id (as in `manual_overrides.csv`) |
| `project_name` | for readability only |
| `phase` | label, e.g. `Stage 1` or `DH3` |
| `capacity_mw` | MW in the project's load basis (IT or facility) |
| `first_operation_date` | `YYYY-MM-DD` or `D/MM/YYYY`; required for built phases |
| `status` | `built`, `under construction` or `planned` (blank: built if dated, else planned) |
| `confidence`, `source`, `notes` | evidence for the row |

- Built phases ramp from their date with the project's own probability.
- Undated phases are timed and weighted like Construction (`under
  construction`) or Development (`planned`) projects in each scenario.
- Recorded capacity not covered by phases becomes an automatic `remainder`
  phase, treated as planned. If phases add up to more than the recorded
  capacity, the project is flagged `phases_exceed_capacity` and the phase
  total is used.
- Projects without phase rows are modelled exactly as before.

Pass `--phases path\to\file.csv` to use another file. Phase rows whose
project id is not in the snapshot are listed in `forecast.json` under
`unmatched_capacity_phase_projects`.

Forecasts also write `installed_capacity.csv`: capacity operating at 30 June
of each financial year, as IT load, facility load, and IT- and
facility-equivalent totals using each scenario's PUE (unclassified capacity is
counted as facility load). Use it to compare installed capacity with external
benchmarks separately from consumption.

## Local data layout

```text
data/
  renewmap_api_key.txt
  renewmap_projects.json
  manual_overrides.csv
  renewmap/
    snapshots/
    comparisons/
    reports/
    scenarios/
      assumptions.json
    renewmap_run_log.jsonl
```

## Run core checks

The focused checks use mocks and small in-memory payloads; they do not require
the live API or an API key:

```powershell
python -m unittest -v test_sources
```

## Output limitations

- Complete snapshot history starts when successful local snapshots begin.
  Renewmap history and historical full-database/as-of access were not established.
- Renewmap output fields and identifiers determine the usable identity,
  lifecycle, capacity, date, and location coverage.
- Manual corrections are maintained separately in `data/manual_overrides.csv`;
  they affect reports and forecasts, not the archived source snapshots.
- A project absent from an export is not a confirmed cancellation.
- Forecast demand is scenario planning, not observed consumption or a guarantee
  of project delivery.
