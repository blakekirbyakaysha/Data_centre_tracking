# Data centre pipeline tracker

This project fetches Renewmap data, preserves successful dated snapshots, and
produces comparisons, pipeline/location reports, and a separate scenario-based
electricity-demand forecast.

## Setup

From the workspace root:

```powershell
py -m pip install -r requirements.txt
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
py sources.py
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
py renewmap_compare.py data/renewmap/snapshots/BEFORE.json data/renewmap/snapshots/AFTER.json
```

The JSON comparison is written to `data/renewmap/comparisons/`. Matched
projects require a stable identifier. Missing or duplicate identifiers are
reported rather than matched by name or position. A disappearance means only
that the project was absent from the later snapshot; cancellation requires an
observed cancellation-like status transition.

## Produce reports

Pass two or more snapshots in chronological order:

```powershell
py renewmap_report.py data/renewmap/snapshots/BEFORE.json data/renewmap/snapshots/AFTER.json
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
override columns are `capacity_mw`, `rez`, `aemo_rez`, `aemo_sub_region`,
`state`, `council_area`, `network`, and `commissioning_date`. `notes` is for
analyst context. Leave a cell empty to retain the snapshot value. Capacity
must be a finite, non-negative MW value.

Rebuild the review list after a snapshot refresh with:

```powershell
py manual_overrides.py data/renewmap_projects.json --output data/manual_overrides.csv
```

The generator includes data-centre projects missing capacity, forecast timing
that cannot be supplied by an existing status assumption, approved DA approval
datetimes, or core report fields (status, DA status, network, state, region, or
council area). Sparse optional groupings such as REZ and postcode do not by
themselves add every project to the review list. Existing analyst-entered
overrides and notes are retained when the list is regenerated.

Report summaries and demand forecasts apply these overrides automatically.
For another CSV, pass `--overrides path\to\file.csv` to either command. Snapshot
comparisons continue to compare the original Renewmap data, so analyst
corrections are not mistaken for changes made by Renewmap.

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
py renewmap_forecast.py data/renewmap/snapshots/SNAPSHOT.json --start-year 2026 --end-year 2035
```

Forecast JSON and CSV files are written to `data/renewmap/scenarios/`. The
model is separate from Renewmap snapshots. Capacity is MW; annual demand is
MWh/year; PUE is a facility-to-IT demand ratio; utilisation and probability
are fractions. Missing capacity or commissioning dates are identified rather
than invented.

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
py -m unittest -v test_sources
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
