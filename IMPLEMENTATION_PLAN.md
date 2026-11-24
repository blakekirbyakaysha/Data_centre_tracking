# Data centre pipeline tracker — implementation plan

## Goal

Build a small, repeatable tool that fetches **Renewmap only**, preserves each
successful API response so project changes can be traced over time, and reports
pipeline and location trends. Add electricity-demand forecasting as a separate
scenario layer with explicit low, medium, and high assumptions.

Work through one stage at a time. Keep the tool easy to read and operate as a
small analyst script, not a general-purpose software product.

## Current starting point

- `sources.py` already contains a Renewmap API refresh, API-key lookup, payload
  validation, content hashing, and status reporting.
- That refresh writes `data/renewmap_projects.json` only when content changes;
  it does not retain a distinct record for each successful run.
- The same module also refreshes OpenElectricity and checks Geoscience Australia,
  and reports AEMO inputs. Cut those integrations and their status/reporting
  code out of this module so it is Renewmap-focused, rather than merely leaving
  them unused by one command.
- `data/renewmap_api_key.txt` exists. Keep its contents private; never print,
  commit, or copy the key into generated snapshots or logs.
- Before reuse, verify the paths derived from `ROOT` in `sources.py`: the script
  is at the workspace root, so its current `parent.parent` resolution may point
  outside the workspace.
- Historical full-database backfill is not confirmed. RenewMap's [updates
  page](https://renewmap.com.au/product/updates) describes REST API access;
  its [data page](https://renewmap.com.au/product/data) describes project
  timelines and historical milestones. Neither public page establishes that
  the API can return the entire database as it existed on a past date.

## Design principles

- A run records when it was attempted and when a successful snapshot was taken.
  Failed requests must not replace or masquerade as successful snapshots.
- Preserve the original Renewmap payload as the source of truth. Derive
  normalized records, comparisons, and reports from it so transformations can
  be revised later.
- Treat projects as the same project across runs only when a stable Renewmap
  identifier supports that match. Flag missing/ambiguous identifiers rather
  than silently inventing matches.
- Separate observed API facts from derived interpretations and forecast
  assumptions. Label estimates and unknowns explicitly.
- Keep outputs understandable and reproducible with clear snapshot dates and
  documented forecast assumptions; avoid framework-like versioning unless it
  proves necessary.

## Stages

### 1. Confirm historical access and simplify the source module

**Scope:** Check the authenticated API documentation/account or ask RenewMap
whether it provides (a) historical full-database snapshots or an as-of query,
or (b) per-project change/timeline history with dates and prior values. Confirm
availability, accessible date range, export/API limits, and whether historical
fields are available to this API key. Inspect the existing script's callers,
key handling, payload shape, path resolution, and any tests.

**Deliverable:** Record the backfill answer and limits here. Remove
OpenElectricity, GA, AEMO, and unrelated map-source/status code from
`sources.py`, leaving a readable Renewmap-focused module. Reuse only the
Renewmap key handling and response checks that are useful, and update any
callers affected by the removal.

**Decision:** If RenewMap exposes historical full snapshots, decide a sensible
backfill range and test a small sample before building around it. If it only
exposes project events/timelines, determine whether those events are sufficient
to reconstruct the required measures. If neither is available, be explicit
that complete history starts with the first saved snapshot; use any existing
exports only as a dated baseline, not as invented history.

#### Stage 1 result

- Public Renewmap pages confirm REST API access and describe project timelines,
  but they do not establish that the API provides historical full-database
  snapshots or an as-of query.
- A live, key-authenticated test of `/api/v1/projects` with `fields=all`
  returned 4,027 projects. The test key's account/plan, export limits, and
  historical entitlement could not be established from public API
  documentation; no public OpenAPI document was available at the API root.
- Read-only probes of `as_of`, `date`, and `from` parameters returned the same
  project count and payload hash as a normal request, with no evidence that
  those parameters supported historical access.
- No public documentation or response capability established a per-project
  timeline or change-history API endpoint for this key.
- **Backfill decision:** complete history begins with the first successful
  dated snapshot. No existing export or pre-snapshot project date will be
  treated as earlier observed history. Existing dated exports may be used only
  as explicitly labelled baselines. Historical full snapshots or timeline
  endpoints should be confirmed directly with Renewmap before Stage 2 design
  assumes any earlier data.
- `sources.py` now has a correct workspace-root path (`ROOT = data/` parent),
  uses only the Renewmap key and API, and has no OpenElectricity, Geoscience
  Australia, AEMO, or map-status integration.

### 2. Save each run

**Scope:** Each successful run saves the raw RenewMap response as a dated JSON
file, even if it is unchanged. Use a simple filename and folder structure;
avoid a database or separate run-manifest system unless ordinary files become
awkward. Keep a short, readable log of failed attempts without treating them as
data snapshots.

**Deliverable:** A single command analysts can run to fetch and save current
data. Validate that the response contains project data before saving, and do
not overwrite earlier snapshots on failure.

**Acceptance:** Run it against a mocked response and, when practical, the live
API. Confirm repeated runs retain distinct dated snapshots and failures leave
saved data intact.

#### Stage 2 result

- Each successful API response is saved unchanged in `data/renewmap/snapshots/`
  with a UTC timestamp filename. Repeated runs remain separate even when the
  payload is unchanged.
- `data/renewmap_projects.json` remains as a latest-payload compatibility
  mirror; it is only replaced after a successful validated response.
- `data/renewmap/renewmap_run_log.jsonl` records each attempt as JSON Lines.
  Failed requests are logged but do not create snapshots or replace saved data.
- Mocked tests cover distinct repeated snapshots and failure preservation.
- A live run was attempted. This environment blocked it before the HTTP
  response with an SSL certificate-chain verification error, so it produced
  a failed run-log entry and status update without any snapshot or replacement
  of existing saved data.
- Stage 2 review fix: snapshot writing now prefers the HTTP response text (and
  then response bytes) when supplied, preserving its original JSON representation
  for live responses. Mocked responses fall back to their parsed payload.

### 3. Define project identity and lifecycle comparisons

**Scope:** Inspect actual Renewmap fields and document the fields used for
identity, lifecycle status, capacity, dates, and location. Compare consecutive
successful snapshots and classify additions, removals, changed fields, and
status transitions. Distinguish an observed disappearance from confirmed
cancellation; a project absent from an export is not automatically considered
cancelled.

**Deliverable:** A simple comparison between two dated snapshots, including
clear handling of projects without reliable identifiers.

**Acceptance:** Check representative additions, removals, status transitions,
and field changes using a few small sample files.

#### Stage 3 result

- `renewmap_compare.py` provides `python renewmap_compare.py BEFORE AFTER`
  and writes a JSON comparison under `data/renewmap/comparisons/` by default.
- No successful Renewmap snapshot exists in this workspace, so no real
  account-specific field layout could be inspected. The module therefore uses
  only documented candidate field names and preserves every changed raw field:
  identity: `id`, `project_id`, `renewmap_id`, `uuid`, `_id`; lifecycle:
  `status`, `lifecycle_status`, `project_status`, `phase`, `stage`; capacity:
  `capacity_mw`, `capacityMW`, `capacity`, `megawatts`, `mw`; dates:
  `start_date`, `announced_date`, `commissioning_date`, `operation_date`,
  `completion_date`; location: `state`, `region`, `location`, `lga`,
  `postcode`, `latitude`, `longitude`.
- A project must have one non-empty identifier from the identity precedence
  list to be matched across snapshots. Missing IDs and duplicate ID values are
  reported rather than matched by name or position.
- Absence in the later snapshot is labelled an observed disappearance.
  Cancellation is recorded only when a matched project has an observed status
  transition to an explicit cancellation-like status.
- Focused tests cover additions, removals, status transitions, field changes,
  missing identifiers, duplicate identifiers, and explicit cancellation.

### 4. Produce pipeline and location trend outputs

**Scope:** Define useful measures only after checking available API fields:
project counts by lifecycle/status and geography, proposed/known capacity by
status and region, project movement between stages, and observed entries and
disappearances over time. Handle missing, invalid, and changed location/status
values transparently.

**Deliverable:** A repeatable, analyst-friendly summary (CSV, spreadsheet-ready
output, or a simple report) derived from the snapshots. Document geographic
grouping and avoid implying precision beyond the input data.

**Acceptance:** Check expected totals and trends on a few small examples,
including incomplete location/capacity data.

#### Stage 4 result

- `renewmap_report.py` provides `python renewmap_report.py BEFORE AFTER`
  and writes CSV and JSON reports under `data/renewmap/reports/` by default.
- Reports use separate counts for status and geography (state, region, LGA,
  postcode), known capacity sums by status and geography, status movement,
  additions, observed disappearances, and data-quality counts.
- Missing and invalid status/location values remain explicit `<missing>` and
  `<invalid>` buckets. Numeric MW values are summed; missing, negative,
  non-numeric, and non-finite capacity values are counted rather than inferred.
- Consecutive snapshots are compared for trend counts and status movements.
  Location values are reported as supplied; the report does not geocode or
  infer locations.
- Focused tests cover counts, capacity totals, incomplete locations/capacity,
  additions/disappearances, and status transitions.

### 5. Add a separate scenario-based electricity-demand model

**Scope:** Design this as a separate module and data model, not as fields
overwritten into Renewmap snapshots. First establish which project attributes
can inform demand and what assumptions require user-supplied values: project
capacity versus IT load, utilization/load factor, efficiency (for example
PUE), commissioning schedule, ramp-up, and project probability/inclusion.

**Deliverable:** A small, separate set of editable low, medium, and high
assumptions with documented units. Calculate annual demand by project and year,
plus aggregate totals. Keep assumptions and forecasts separate from the
original RenewMap data.

**Acceptance:** Manually check calculations for a few example projects,
including unit conversions, commissioning timing, and missing inputs.

#### Stage 5 result

- `renewmap_forecast.py` provides a separate forecast module and
  `python renewmap_forecast.py SNAPSHOT --start-year YYYY --end-year YYYY`.
- Low, medium, and high assumptions are editable in
  `data/renewmap/scenarios/assumptions.json`; if absent, the module creates
  that file with clearly labelled planning assumptions.
- The model uses MW capacity and explicit IT-load fields, PUE, utilization,
  commissioning date, ramp-up, and project probability. Annual output is
  recorded in MWh/year and average demand in MW.
- A commissioning month is prorated over the remainder of that year.
  Projects without capacity or commissioning timing are retained with explicit
  issues rather than being assigned invented values.
- Forecast JSON and CSV outputs separate project-by-year and aggregate totals
  from Renewmap snapshots and status/report files.
- Focused tests cover unit conversion, commissioning timing, explicit IT load,
  missing inputs, ramp-up behavior, and aggregate totals.

### 6. Make it usable and maintainable

**Scope:** Add concise run instructions, configuration guidance, and notes on
output limitations. Scheduling is optional and should be considered only if
manual use becomes inconvenient.

**Deliverable:** Clear instructions for fetching, comparing, reporting, and
forecasting; a clear local data layout; and a few focused checks for the core
behavior. Ensure keys and generated/private data are excluded from version
control as appropriate.

**Acceptance:** Another analyst can follow the documented workflow. Core
checks do not require live API access, and a live run reports errors without
destroying saved snapshots.

#### Stage 6 result

- Added `README.md` with setup, credential, fetch, compare, report, forecast,
  test, data-layout, and limitation instructions.
- Added `requirements.txt` for the live HTTP dependencies.
- Added `.gitignore` rules for the Renewmap API key, runtime status/log data,
  and generated snapshots, comparisons, reports, and forecasts.
- Updated the plan with the Stage 5 assumptions and Stage 6 workflow.
- All 13 focused mock/in-memory tests pass; live HTTP remains optional and
  failure-preservation behavior is covered without external access.

## Real-payload findings and corrections (2026-11-24)

First real snapshot: 4,027 projects covering **all** Australian energy
projects (generation, storage, load, hybrid), not only data centres.

- Data centres are `technology == "Data Centre"` (275 projects, all
  `project_type: load`). Compare, report and forecast now filter to these by
  default; `--all-projects` disables the filter.
- Real fields: `id` (UUID), `project_name`, `project_status` (Development,
  Construction, Commissioning, Operating, Abandoned, Decommissioned),
  `project_size_mw` (string; 64 of 275 data centres have none), `state`,
  `council_area`, `network`, `point` ([lon, lat]). Further attributes (AEMO
  sub-region, DA dates, owner) sit in the nested `fields` list keyed by
  `field_key`; report "region" is the AEMO sub-region (26 missing).
- Nested `fields` changes are now compared per `field_key`.
- **No commissioning date exists for data centres.** The forecast derives
  timing from status via editable `status_timing_years` in
  `assumptions.json` (an assumption, flagged `status_assumption` in outputs);
  Abandoned/Decommissioned are excluded. Per-scenario `status_probability`
  sets Operating/Commissioning/Construction probability.
- Whether `project_size_mw` is facility or IT load is unconfirmed; it is
  treated as facility capacity. Known capacity totals ~42 GW and the high
  scenario reaches ~36 GW average demand, so a few very large entries likely
  dominate; check outliers before relying on totals.
- SSL failure cause: `truststore` (in requirements.txt) was not installed.

## Suggested data layout

Confirm names during Stage 1. A simple initial layout:

```text
data/
  renewmap_api_key.txt          # private credential; never commit
  renewmap/
    snapshots/<run-id>.json     # immutable successful raw responses
    comparisons/
    reports/
    scenarios/
```

Keep snapshots as ordinary files; do not add a database or scheduling system
unless actual analyst use demonstrates a need.

## Working cadence

For each stage, work only from its scope, inspect the relevant code and sample
data, implement the deliverable, and run the smallest useful checks. Update
this plan with decisions or changed assumptions before moving on. Defer
later-stage features until their prerequisites are verified.
