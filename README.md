# Data centre pipeline tracker

This project fetches Renewmap data, preserves successful dated snapshots, and
produces comparisons, pipeline/location reports, and a separate scenario-based
electricity-demand forecast.

## Documentation map

| File | What it holds |
|---|---|
| `README.md` | How to run each script and how the model works (this file) |
| `HANDOFF.md` | Current state: results, assumption register, constraints and user steers |
| `KNOWN_ISSUES.md` | Everything still open: scheduled updates, data gaps, model limitations, potential improvements |
| `EVIDENCE.md` | Sourced evidence behind each calibration and the main project data decisions |
| `CLAUDE.md` | Working rules for Claude Code in this repo |
| `.claude/skills/` | Claude Code skills for the recurring, judgement-heavy work (see "Claude Code skills") |

## Scripts

| Script | Purpose |
|---|---|
| `sources.py` | Fetch a Renewmap snapshot (uses `convert.py` to write `projects.csv`) |
| `renewmap_compare.py`, `renewmap_report.py` | Compare snapshots; monthly pipeline report |
| `manual_overrides.py` | Rebuild the project-override review list |
| `renewmap_forecast.py` | The demand forecast engine (`data/assumptions.json`, phases, overrides) |
| `compare_forecasts.py` | Archive each forecast version; latest-vs-previous comparison |
| `build_scenario_charts.py`, `build_driver_analysis.py`, `export_assumptions_workbook.py` | Charts, drivers and sensitivities, assumptions workbook |
| `check_qed.py` | Model vs AEMO QED metered NSW + VIC load |
| `build_near_term_review.py`, `import_review_decisions.py` | Near-term review workbook and decision import |
| `regenerate_all.py` | Tests, then everything above in order |
| `test_*.py` | Unit tests (mocks and small in-memory payloads; no API key needed) |

## Setup

Developed and tested on Python 3.13. From the workspace root:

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

## Quick start: regenerate everything

```powershell
python regenerate_all.py [--snapshot PATH] [--skip-tests] [--no-review]
```

Runs the tests, then the forecast (FY25-FY36, with `--project-months`, into
`outputs/forecast_fy25_fy36/`), the forecast history and latest-vs-previous comparison,
the regional charts, the driver analysis, the assumptions
workbook, the AEMO QED fit and the near-term review list, using the newest snapshot unless
one is given. Failing tests or a failing forecast stop the run; a later step that fails
(usually a workbook open in Excel) is reported at the end. Each step is described below.

## End-to-end workflow: Renewmap report to final forecast

The full cycle, run monthly for the Renewmap report and at least quarterly (after each AEMO
QED release) for the review. "Claude" steps are judgement-heavy and have a skill; they can
also be done by hand following the sections below. Close the review workbook in Excel before
any step that rebuilds it.

| # | Step | Who | Command or skill | Output to check |
|---|---|---|---|---|
| 1 | Fetch a Renewmap snapshot | Claude or you | `python sources.py` | new file in `data/renewmap/snapshots/` |
| 2 | Compare and report | Claude or you | `renewmap_compare.py`, `renewmap_report.py` | `data/renewmap/reports/monthly_update.md` |
| 3 | Update project data | Claude | `snapshot-refresh` skill | `data/manual_overrides.csv`, `data/capacity_phases.csv` |
| 4 | Add new benchmark data (if any) | Claude, you approve | `benchmark-update` skill | `python check_qed.py` |
| 5 | Regenerate the forecast and review list | Claude or you | `python regenerate_all.py` | `outputs/near_term_review/near_term_review_list.xlsx` |
| 6 | Agent first pass on the top projects | Claude | `quarterly-review` skill | new rows on "Your actions" |
| 7 | **Manual review of the near-term list** | **You** | the workbook | "Your decision" filled in, saved, closed |
| 8 | Apply decisions and rerun | Claude | `apply-review-decisions` skill | TWh effect, steers hold |
| 9 | Final forecast and sign-off | Claude, you check | `python regenerate_all.py` | `outputs/forecast_fy25_fy36/`, charts, workbooks |

**1. Fetch.** `python sources.py` saves a dated snapshot, mirrors it to
`data/renewmap_projects.json` and rewrites `projects.csv`. A failed fetch is logged and
leaves saved data alone (see "Fetch a snapshot").

**2. Renewmap report.** With the previous and new snapshot, in date order:

```powershell
python renewmap_compare.py data/renewmap/snapshots/PREVIOUS.json data/renewmap/snapshots/NEW.json
python renewmap_report.py data/renewmap/snapshots/PREVIOUS.json data/renewmap/snapshots/NEW.json
```

Read `data/renewmap/reports/monthly_update.md`: capacity by status, the state x DA-stage
pipeline, status movements, new DA approvals, projects entering or leaving the snapshot (a
disappearance is not a cancellation). This is the shareable monthly summary.

**3. Project data.** `python manual_overrides.py data/renewmap_projects.json --output
data/manual_overrides.csv` refreshes the list of projects needing data (values already
entered are kept). Check `data/renewmap/reports/manual_override_source_updates.csv` for
overrides Renewmap now supplies (`clear_override` / `review_difference`). Research the gaps
with sources (capacity basis, MW, commissioning dates; phase rows for part-built campuses),
largest NSW / VIC Operating and Construction projects first. See "Maintain manual overrides"
and "Capacity phases".

**4. Benchmarks.** When AEMO publishes a QED quarter, add NSW and VIC data centre MW to
`QED_ACTUALS` in `check_qed.py`. A newly metered quarter should not differ by scenario, so
the scenario pivot dates (second `ramp_speed_schedule` entry and `construction_shift_from`,
currently 1 Oct 2026) move forward a quarter, and the metered fill pace is refitted if the
fit drifts. These are model changes: test them on a copy first (`HANDOFF.md` section 6).
Skip this step if nothing new is out.

**5. Regenerate.** `python regenerate_all.py` runs the tests, the forecast, charts, driver
analysis, assumptions workbook, QED fit and the near-term review list. Check the QED table it
prints and any `PROBLEM:` lines (projects with no review notes).

**6. Agent first pass.** For the top ~10 projects by FY27-29 exposure, research agents
look for anything newer than the evidence in `data/review_notes.csv` (operator releases,
results presentations, network notices, planning documents, trade press). Every finding
carries a URL, a verbatim quote and the source date; Claude checks the quotes, estimates the
FY27-29 effect, adds a recommendation and writes the rows to `data/review_proposals.csv`,
then rebuilds the workbook (`python build_near_term_review.py`). Expect mostly confirmations:
operators rarely publish energisation dates.

**7. Manual review of the near-term list (you).** Open
`outputs/near_term_review/near_term_review_list.xlsx`. It opens on **"Your actions"**,
sorted by effort, then priority tier (A = first 50% of FY27-29 exposure, B = next 30%,
C = the rest), then exposure:

- **1 Decide**: proposed changes and judgement calls that move FY27-FY29.
- **2 Optional**: things only you can check (a contact, a register that blocks automated
  access, housekeeping). Skip them if you like; "defer" keeps them open.
- **3 Confirm no change**: Claude recommends leaving the model alone; a quick confirm.
- **4 Decided, not yet applied**: rows you have already decided (still editable).

For each row read "What to do", "Claude's recommendation", "Evidence", "Quote" and "Link",
then pick from the yellow **"Your decision"** drop-down and add **"Your note"** where useful:

| Choice | Meaning |
|---|---|
| agree with Claude | apply Claude's recommendation |
| keep model as is | no change (the item is closed) |
| other (see note) | do what the note says (include a source link if you have one) |
| defer | leave it open for the next cycle |
| done (see note) / drop / defer | for issue rows (Ref `Ixxx`) |

The other sheets are context: "Timing review" (one row per project: modelled dates, evidence
rung and age, next check), "Proposals" (all agent findings), "Issues", "Phases", "Existing
fleet", "Notes" (method). Do not edit the CSVs; the workbook is the only place to decide.
**Save and close** the workbook, then tell Claude the decisions are in. Only saved cells are
read, and only cells changed since the workbook was built, so an older copy cannot overwrite
a later decision.

**8. Apply.** `python import_review_decisions.py` copies your choices into
`data/review_proposals.csv` and `data/review_issues.csv` (the review builder also runs it
first, so rebuilding never loses typed decisions, but rebuilding alone does **not** apply
them). Claude turns each decision into edits to `data/capacity_phases.csv` or
`data/manual_overrides.csv` (with the source and a "Re-timed ... (review A-xx)" note), sets
`applied_on`, closes decided issues and moves to step 9.

**9. Final forecast.** `python regenerate_all.py` again. Then check, against `HANDOFF.md`
section 7:

- QED fit unchanged (`check_qed.py`);
- low < medium < high in every year; report the gap to ESOO FY30 and FY36 (a benchmark,
  not a target since 4 Dec 2026);
- the review builder reports no unexpected `PROBLEM:` lines.

The final forecast is `outputs/forecast_fy25_fy36/` (`annual_totals.csv`,
`monthly_totals.csv` by region, `installed_capacity.csv`, per-project files), with
`outputs/scenario_demand_by_region.*` (model vs ESOO by region), `outputs/forecast_drivers.xlsx`
and `outputs/scenario_assumptions.xlsx`. Record the results and any changed reasoning in
`HANDOFF.md`, update `KNOWN_ISSUES.md`, and commit the tracked inputs
(`data/`, `projects.csv`, docs); `outputs/` and snapshots are not tracked.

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
`aemo_sub_region`, `state`, `council_area`, `network`, `commissioning_date`,
`da_submission_date`, `da_approval_date`, `maturity` and `segment`. Set `capacity_basis` to `IT load` or `Facility load`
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

Each report run also writes
`data/renewmap/reports/manual_override_source_updates.csv`. It lists manual
overrides for which the latest raw snapshot now has a value, with both values
shown. `clear_override` means the values match and the manual cell can be
cleared to resume using Renewmap data; `review_difference` means the values
differ and should be checked before changing the override. No override is
cleared automatically.

## Forecast electricity demand

Edit the planning assumptions in
`data/assumptions.json`, then run:

```powershell
python renewmap_forecast.py data/renewmap/snapshots/SNAPSHOT.json --start-year 2026 --end-year 2035 [--project-months]
```

Forecast JSON and CSV files are written to `outputs/forecast/` by default
(the review workflow passes `--output-dir outputs/forecast_fy25_fy36 --project-months`;
always include `--project-months` there so `project_month_forecast.csv` stays
in step with the annual files). The
model is separate from Renewmap snapshots. Capacity is MW; annual demand is
MWh/year; PUE is a facility-to-IT demand ratio; utilisation and probability
are fractions. Missing capacity or commissioning dates are identified rather
than invented.

Forecasts cover NEM-connected projects only. Projects whose network (after
overrides) is anything other than `NEM` are left out and listed in
`excluded_non_nem_projects` in `forecast.json`; projects with no network recorded
are kept so the gap stays visible.

Forecast years are Australian financial years ending 30 June: `--start-year
2026` is FY2025-26 (1 July 2025 to 30 June 2026). Demand is calculated **by
calendar month**: each capacity tranche contributes from its commissioning month,
and a financial year is the sum of its months (MWh use actual hours per month).
Each `ramp_up` entry is the average share of mature load over one operating year
counted from the start date, as in an annual model; monthly, the share runs
linearly through the middle of each operating year, so a linear N-year ramp is
`(t + 0.5) / N` and reaches mature load N - 0.5 years after the start.

Monthly outputs (for the 3-year medium-term model):

- `monthly_totals.csv`: scenario, region (`NEM`, `NSW` incl. ACT, `VIC`, `QLD`,
  `SA`, `TAS`, `Other` = no state or outside the five regions), month
  (`YYYY-MM`), financial year, average MW and MWh. Always written.
- `project_month_forecast.csv`: the same by project. Large, so written only with
  `--project-months`. Per-project months are never put in `forecast.json`.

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

Development capacity with no date is also delayed by maturity and can optionally be
spread over time. This covers Development projects timed by `status_timing_years` (or
by the DA-derived floor) and undated `planned` phases, including remainders. The
spread is off in every scenario (`development_spread` is `[1.0]`); the delay is on:

- `maturity_delay_years` delays the Development timing date by rating (e.g.
  early +1 year, stalled +2). Where the project has DA dates, the DA-derived
  earliest date (approval, or submission + `da_approval_years`, plus
  `build_years`) is then applied as a floor: the later of the two is used.
  The two are not added, since both stand for the wait for approval.
- `development_spread` then splits the capacity across consecutive years from
  that date. For example, `[0.25, 0.25, 0.25, 0.25]` lands a quarter at +0,
  +1, +2 and +3 years, and each share ramps from its own date.
- Dated phases, manual commissioning dates and non-Development projects are
  not spread.

### Market segments and ramp-up

Data centres reach mature load at different speeds, so each scenario can give
hyperscale, colocation and enterprise facilities their own ramp. A project's
`segment` comes from, in order:

1. the `segment` column in `manual_overrides.csv` (`hyperscale`, `colocation` or
   `enterprise`); then
2. a match of the operator name against `segment_by_operator` in
   `assumptions.json`. The owner, then developer, then project name is searched
   for each phrase as a whole word, ignoring case; the first phrase in the file
   that matches wins, so list more specific names first. Oxford Economics calls
   the segments Hyperscaler, Co-locator and Edge/Telco/Enterprise/Other.

Each scenario's optional `ramp_up_by_segment` maps a segment to a `ramp_up` list
(one entry per financial year) used instead of `ramp_up` for those projects. A
project with no segment, or whose segment has no ramp listed, uses the plain
`ramp_up`, and a scenario with neither setting behaves as before. Every capacity
phase of a project uses the project's segment ramp. `forecast.json` records
`segment` and `segment_source` (`manual` or `operator`) per project, and
`project_year_forecast.csv` has a `segment` column.

### Ramp by vintage

Capacity commissioned recently fills faster than older capacity (AI-era demand),
so a scenario can set `ramp_up_new` and `ramp_up_new_from` (a date, `YYYY-MM-DD`
or `D/MM/YYYY`; both must be given together):

- A phase (or a project with no phases) commissioned **on or after**
  `ramp_up_new_from` ramps on `ramp_up_new`.
- Older capacity, and Operating projects with no date, ramp on `ramp_up`.
- Status-timed projects (Construction and Development with no date) are dated in
  the future, so they use `ramp_up_new`.
- A segment ramp (`ramp_up_by_segment`), where one is listed, applies to all of
  that segment's capacity and takes precedence over vintage.
- A scenario without these settings behaves as before.

A third tier, `ramp_up_future_years` (a straight line, 0% at the start and 100% exactly N
years later; or `ramp_up_future`, an operating-year-average list like the others) with
`ramp_up_future_from`, takes precedence over `ramp_up_new` for capacity first loaded on or
after its date. Order:
segment ramp, then future, then newer, then `ramp_up`.

### Fill pace (`ramp_speed_schedule`)

**What it does.** Every capacity tranche (a phase, or a whole project with no phases) has a
ramp: the share of mature load it draws, rising from its start month. The ramp is normally
read off a "ramp clock" that runs at one month per calendar month. The fill pace speeds up or
slows down that clock for capacity that is already built (or opening before a cut-off date),
so the existing fleet can fill faster or slower than its plain ramp says. It never changes
mature load (utilisation x PUE x capacity) or the start date; it only changes how quickly a
tranche climbs its ramp.

**The two settings** (per scenario, in `assumptions.json`; give both or neither):

| key | meaning |
|---|---|
| `ramp_speed_capacity_before` | cut-off date. Only tranches first loaded **before** it use the schedule. Tranches first loaded on or after it ignore the schedule (they use `ramp_up_future_years`). Set to 1 Jul 2026 in every scenario |
| `ramp_speed_schedule` | list of `[start date, pace]` entries, dates increasing, pace above 0 |

**Reading the schedule.** A pace is "ramp-clock months per calendar month". 1.0 is the plain
ramp; 2.2 means the tranche advances 2.2 months along its ramp for every real month; 0.5
means it advances half a month. Each entry applies from its date until the next entry's
date, and the last entry applies from its date onward. Before the first date the pace is 1.0
(plain ramp). An entry with pace 1.0 is allowed and is how you switch the schedule off again.

**The calculation.** For each month, for each tranche already open and covered by the
cut-off:

```text
ramp clock (months) = calendar months since the tranche started
                      + sum over windows of (pace - 1) x months of that window that fall
                        after the tranche started and up to the month being calculated
ramp share          = the tranche's ramp (older, newer or future list) read at that clock,
                      as in "Ramp by vintage" above (clock + 0.5 months, in years); 100% once
                      the clock passes the ramp length
```

Only the time since the tranche **started** is sped up, so a window that began before a hall
opened does not give that hall a head start. Because the clock is cumulative, a faster pace
moves the whole ramp forward from then on; it does not "catch up" and fall back. Once a
tranche reaches 100%, a faster pace changes nothing further.

**Current settings** (identical in every scenario until 1 Oct 2026, so the metered history
is the same):

| scenario | 1 Oct 2025 to 30 Sep 2026 | from 1 Oct 2026 |
|---|---|---|
| low | 2.2 | 0.5 (AI fit-outs slow; our own value) |
| medium | 2.2 | 2.2 (the observed pace continues) |
| high | 2.2 | 3.3 (1.5 x medium) |

The 2.2 is fitted to AEMO QED actual NSW + VIC load (see `EVIDENCE.md` section 1). The
second date, 1 Oct 2026, is the first month without metering; when a new QED quarter is added
it moves forward a quarter (`benchmark-update` skill).

**Worked example.** A hall opened 1 Jul 2024. It is "newer" capacity, so it follows the
6-year `ramp_up_new`. Medium and low/high are the same until Sep 2026:

| month | plain ramp | clock, medium | share, medium | share, low | share, high |
|---|---|---|---|---|---|
| Sep 2025 (before the schedule starts) | 28% | 14 months | 28% | 28% | 28% |
| Sep 2026 (11 months at 2.2) | 45% | 39 months | 63% | 63% | 63% |
| Jun 2027 | 58% | 59 months | 91% | 72% | 100% |
| Jun 2028 | 74% | 85 months | 100% | 80% | 100% |
| Jun 2030 | 100% | 138 months | 100% | 97% | 100% |

How the clock is built: in Sep 2026 the hall is 26 calendar months old, and 11 of them
(Oct 2025 to Sep 2026) fell in the 2.2 window, so clock = 26 + 1.2 x 11 = 39.2 months. By Jun
2027 it is 35 months old; the first window is complete (+1.2 x 12 = 14.4) and the second
window (from Oct 2026, 8 months) adds 8 x (pace - 1): medium 35 + 14.4 + 9.6 = 59.0, low
35 + 14.4 - 4.0 = 45.4, high 35 + 14.4 + 18.4 = 67.8. Reading each clock off the 6-year ramp
gives the shares in the table.

`construction_shift_months` (whole months, may be negative) with `construction_shift_from`
(a date) moves the first-load date of dated under-construction phases dated on or after
that date. None moves earlier than that date or, when the snapshot is later, earlier than the
snapshot month (so an earlier shift never starts a phase in the past, and never delays one that
is already dated before it); built, planned and earlier phases stay put.

`pue_new` and `pue_new_from` work the same way for PUE (IT-load capacity only; grid-rated
capacity is capped, so PUE does not change its load). No scenario sets them; the driver
analysis uses them for a cooling sensitivity (liquid cooling 1.25 / dry cooling under water
limits 1.45).

### Current scenario settings

**Metered history, the same in every scenario:** older ramp 8 years,
newer ramp (capacity from 1 Jul 2022) 6 years (Oxford Economics' 2026 **median**; mean
7.1), and a fill pace of 2.2 from 1 Oct 2025 for capacity first loaded before 1 Jul 2026.
The pace is fitted to AEMO Quarterly Energy Dynamics actual NSW + VIC load, which tracked
the plain ramps to Q3 2025 and then accelerated (+47% year on year to 709 MW in Q3 2026;
model 710). The cut-off follows Oxford's 2025 Rapid AI sensitivity.

**Scenarios, from the first unmetered month:**
- `ramp_up_future_years` 7.5 / 6 / 4.5 years for capacity first loaded from 1 Jul 2026 (user-set
  4 Dec 2026): a straight line from 0% at the start to 100% exactly N years later (k/N after k
  years). Oxford's median is 6 years; Oxford is a reference, not a target.
- `status_timing_years` for undated projects: Construction 2 / 1.5 / 1 and Development
  4 / 2.5 / 2 years from the snapshot (low / medium / high).
- Fill pace from 1 Oct 2026, capacity already loaded: 0.5 / 2.2 / 3.3. Medium keeps the
  observed pace; low (our own value) assumes AI fit-outs slow; high is 1.5x medium
  (Oxford: existing facilities ramp faster in Accelerated Transition).
- `construction_shift_months` +12 / 0 / -6 for dated under-construction phases from
  1 Oct 2026: our stand-in for Oxford's scenario allocation of whole projects and
  network-supplied start dates. Floored at the snapshot month.

No segment ramps are set. Oxford's 2026 report has no
segment split, and its 2025 ramps (mean 14 years hyperscaler, 11 co-locator, 10
enterprise) are superseded. These are planning assumptions to adjust in
`assumptions.json`; see `EVIDENCE.md` for the evidence.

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
| `maturity` | optional, planned phases only: the phase's own maturity rating, replacing the project's (e.g. an expansion whose DA is not lodged on a campus whose main DA is approved) |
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

## Review outputs

These scripts turn a forecast run into material for review (all write to the
gitignored `outputs/`; `regenerate_all.py` runs them in order):

```powershell
python compare_forecasts.py [--snapshot PATH] [--previous ID] [--label TEXT]
python build_scenario_charts.py SNAPSHOT outputs/forecast_fy25_fy36 --output-dir outputs
python build_driver_analysis.py SNAPSHOT
python export_assumptions_workbook.py
python check_qed.py
```

- `compare_forecasts.py`: how the forecast moved between updates. Archives each new
  forecast version in `data/forecast_history/<UTC stamp>/` (annual, monthly-by-region and
  capacity totals, a compact project-by-year file, `meta.json` with snapshot date, git
  commit and input-file hashes; a rerun with identical numbers adds nothing), then charts
  the latest version against the previous one in `outputs/forecast_comparison/`:
  `forecast_comparison.png` (NEM TWh previous vs latest per scenario, change by FY, medium
  change by region, medium monthly MW, the projects that moved FY27-29 most) and
  `forecast_comparison.xlsx` (every scenario, region and project). "Previous" is the newest
  version from an earlier day, so several regenerations in one session compare against the
  last update rather than the last tweak; `--previous 20261203` (stamp prefix or label)
  picks another. `--label` names the version (e.g. "Q4 2026 review decisions applied").
- `build_scenario_charts.py`: demand by NEM region and scenario
  (`scenario_demand_by_region.html`, `.png`, `.csv`). Each panel compares the model
  (solid) with AEMO's ESOO 2026 data centre projections for that region (dashed, in
  the colour of the paired scenario: Slower Growth with low, Step Change with
  medium, Accelerated Transition with high), read from `--esoo` (default
  `temp_docs/data.xlsx`). ESOO's NEM series equals Oxford Economics' 2026 forecast.
- `build_driver_analysis.py`: demand by pipeline block, the largest projects and
  one-at-a-time sensitivities on medium (`forecast_drivers.xlsx`,
  `forecast_sensitivity.png`).
- `export_assumptions_workbook.py`: a read-only workbook of every assumption
  (`scenario_assumptions.xlsx`): the scenario JSON, rules fixed in code, capacity
  phases and manual project overrides. Edit the source files, not the workbook.
- `check_qed.py`: modelled NSW + VIC load against AEMO Quarterly Energy Dynamics actual
  quarterly load (`python check_qed.py [monthly_totals.csv]`); add new quarters to
  `QED_ACTUALS` as AEMO publishes them (the `benchmark-update` skill).

## Near-term project review

`build_near_term_review.py` builds the quarterly near-term project review list
(`outputs/near_term_review/near_term_review_list.xlsx`). Run it after the forecast; it
reports if `project_month_forecast.csv` is stale.

- **Ranking:** FY27-FY29 exposure = medium demand from capacity first loaded after the
  snapshot date, summed over FY27-FY29 (an extra engine run with that capacity removed;
  fill of capacity already loaded is excluded because the metered fill pace governs it).
  Priority A = first 50% of exposure, B = next 30%, C = rest.
- **Sheets:** "Your actions" (everything needing the user's judgement, ranked), "Timing
  review" (one row per project), "Proposals", "Issues", "Phases", "Existing fleet", "Notes".
- **Inputs it reads (all in `data/`, tracked):** `review_notes.csv` (evidence and next check
  per project), `review_issues.csv` (clean-ups, housekeeping, scheduled and watch items;
  owner You / Claude), `review_proposals.csv` (agent first-pass proposals with source,
  verbatim quote and date; Claude applies decided ones to `capacity_phases.csv`, sets
  `applied_on` and reruns).
- **Deciding in the workbook:** the user picks from the yellow "Your decision" drop-down
  (proposals: agree with Claude / keep model as is / other (see note) / defer; issues: done
  (see note) / drop / defer) and can add "Your note", then saves. `import_review_decisions.py`
  copies changed cells into `decision` / `decision_note` / `decided_on` in the two CSVs. The
  builder runs it first, so a rebuild never loses typed decisions (`--no-import` skips it;
  `python import_review_decisions.py --dry-run` previews). Only cells changed since the build
  or the last import are taken, compared against hidden "(generated ...)" columns and
  `outputs/near_term_review/.decision_import_state.json`, so an old workbook cannot overwrite
  a later decision. Decided rows stay on the sheet as "4 Decided, not yet applied" until
  Claude applies them.

Usage: `python build_near_term_review.py [--as-of YYYY-MM-DD] [--snapshot PATH] [--top-n 30]
[--min-fy28 0.05] [--no-import]`; `python import_review_decisions.py [--dry-run]`.

## Claude Code skills

The recurring work that needs research and judgement has a project skill in
`.claude/skills/`. Claude Code loads them automatically; ask for the task in plain words or
type `/<skill-name>`.

| Skill | Does |
|---|---|
| `quarterly-review` | Regenerate, build the review list, run research agents over the top FY27-29 projects, verify quotes, write proposals with a recommendation, hand over a short ranked decision list |
| `apply-review-decisions` | Import the "Your decision" choices, apply them to the phases / overrides, regenerate, check the steers, report the TWh effect |
| `benchmark-update` | Add a new AEMO QED quarter (and move the scenario pivot dates), or fold in a new ESOO / Oxford release |
| `model-change` | Test a recalibration or new lever on scratch copies, check every steer, present options, apply and record |
| `snapshot-refresh` | Fetch a Renewmap snapshot, compare and report, rebuild the override list, research missing project data, rerun |


## Local data layout

```text
data/
  assumptions.json            scenario assumptions (tracked)
  manual_overrides.csv        project overrides (tracked; UTF-8 BOM, CRLF)
  capacity_phases.csv         build phases (tracked; LF, no BOM)
  review_notes.csv            near-term review: evidence per project (tracked)
  review_proposals.csv        near-term review: agent proposals and decisions (tracked)
  review_issues.csv           near-term review: issues and scheduled items (tracked)
  forecast_history/           one folder per forecast version, written by compare_forecasts.py
                              (tracked: it cannot be regenerated; about 0.2 MB a version)
  renewmap_api_key.txt        private, ignored
  renewmap_projects.json      latest payload, ignored
  renewmap/
    snapshots/                dated raw snapshots, ignored
    comparisons/  reports/    ignored
    renewmap_run_log.jsonl
outputs/                      everything generated (ignored)
  forecast_fy25_fy36/         forecast used by charts, drivers, QED check, review list
  forecast_comparison/        latest vs previous forecast (png, xlsx)
  near_term_review/           review workbook and decision-import state
temp_docs/                    reference PDFs and ESOO exports (ignored)
projects.csv                  filtered data-centre export, rewritten by each fetch (tracked)
```

## Run core checks

The focused checks use mocks and small in-memory payloads; they do not require
the live API or an API key:

```powershell
python -m unittest -q          # test_sources.py, test_review_decisions.py, test_compare_forecasts.py
```

`regenerate_all.py` runs these first and stops if any fail.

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
