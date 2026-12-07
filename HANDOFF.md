# Handoff: data centre demand model (current state, 4 Dec 2026)

This file holds the **current** state only. Everything still open is in `KNOWN_ISSUES.md`;
the evidence behind each calibration is in `EVIDENCE.md`; how to run each script is in
`README.md`. History is in git (commit messages; the old `SESSION_LOG.md` and
`RESEARCH_PLAN.md` are at commit `812e9ea`).

## START HERE (next session)

**Latest change (7 Dec 2026, user-approved):** the high scenario's -6 month construction shift can no longer start a phase before the snapshot month. `shift_construction_tranches` now takes `as_of`: floor = later of `construction_shift_from` and the first day of the snapshot month; a phase already dated before the floor is left alone (an earlier shift never delays). Effect on the 2 Dec snapshot: six high-scenario phases (216 MW: CDC Laverton LA1, MEL01C Building C, NEXTDC GE1 / M2 / S3, Vantage MEL1) start Dec 2026 instead of Oct 2026; high FY27 -0.04, FY28-30 -0.06 TWh; low, medium, FY36 and the QED fit unchanged; 111 tests pass. The floor moves with each snapshot date. `build_near_term_review.py`'s patched call was updated for the new signature. `outputs/scenario_assumptions.xlsx` was locked in Excel: current workbook is `outputs/scenario_assumptions_new.xlsx`.

**Earlier change (4 Dec 2026, user-set):** (1) future-capacity ramp is now a straight line, `ramp_up_future_years` 7.5 / 6 / 4.5 (low / medium / high; first set 8 / 6.5 / 5, changed the same day by the user): 0% at the start date rising evenly by month to 100% exactly N years later (k/N after k years); new `LinearRamp` in `renewmap_forecast.py`, the older and newer ramps are unchanged (they are fitted to metering). (2) Medium timing: Development 2 -> 2.5 years, undated Construction 1 -> 1.5 years from the snapshot (high stays 2 / 1, low stays 4 / 2) to separate medium from high. (3) **Oxford is a benchmark, no longer a target** (section 7). QED fit unchanged; 108 tests pass. `outputs/scenario_assumptions.xlsx` was open in Excel and not refreshed: the current one is `outputs/scenario_assumptions_new.xlsx`; rerun `python export_assumptions_workbook.py` once the old one is closed.

**State.** Branch `monthly-engine-and-scenario-restructure`, pushed to GitHub, not yet
merged to `main` (a fast-forward: `main` has not moved). Docs consolidated 4 Dec 2026 into
`README.md`, this file, `KNOWN_ISSUES.md` and `EVIDENCE.md`. Do not commit unprompted. 106
tests pass; all outputs regenerated 4 Dec (`outputs/` is git-ignored).

**Read in this order:** this section, section 7 (constraints and steers), then the skill for
the task at hand (below). Sections 3-5 explain the model; section 8 the benchmarks.

**Quick health check:**
```powershell
python regenerate_all.py      # tests, forecast, charts, drivers, workbook, QED fit, review list
python check_qed.py           # alone: Q3 2026 NSW+VIC model 714 (medium) vs AEMO 709 MW
```

**Project skills (`.claude/skills/`) for the recurring, judgement-heavy work:**

| Skill | Use when |
|---|---|
| `quarterly-review` | Quarterly near-term review: agent research pass on the top FY27-29 projects, verified proposals, ranked asks for the user |
| `apply-review-decisions` | The user says their workbook (or chat) decisions are in |
| `benchmark-update` | A new AEMO QED quarter, or a new ESOO / Oxford release |
| `model-change` | Any recalibration, new lever, sensitivity or "why is X below ESOO" question |
| `snapshot-refresh` | New Renewmap snapshot, monthly report, override research |

**How the user wants to work (important).** The user reads only the review workbook's
**"Your actions"** sheet (`outputs/near_term_review/near_term_review_list.xlsx`) or Claude's
chat summary, and records decisions in the workbook's yellow "Your decision" drop-down and
"Your note" (or in chat). They never edit the CSVs; Claude maintains them. Keep asks short,
ranked by FY27-29 effect, each with a recommendation; route anything an agent can do to
Claude's own list. Decision meanings: "agree with Claude" = apply `claude_recommendation`;
"keep model as is" = no change (still set `applied_on`); "other (see note)" = follow the
note; "defer" = leave open.

Review files: `data/review_proposals.csv` (agent findings with source, verbatim quote, date,
Claude's recommendation, the user's decision), `data/review_issues.csv` (to-do list, owner
You / Claude), `data/review_notes.csv` (per-project evidence summary and next check).

**Open items:** all in `KNOWN_ISSUES.md` (section 1 = scheduled and review follow-ups,
mirrored from `data/review_issues.csv`). Next due: AEMO QED Q4 2026 (late Jan 2027; I004) ->
`benchmark-update` then `quarterly-review`. Cycle C (4 Dec, Apollo, SYD01 Huntingwood, Project
Duke; proposals C-01 to C-06): no dated evidence for any, status defaults kept, review notes
written, no model change; one optional user item (C-01, Apollo 130 -> 135 MW, negligible).

**Quarterly review cycle (agreed 4 Dec):** regenerate -> `build_near_term_review.py` -> agent
first pass on the top ~10 by FY27-29 exposure (research only; proposals with URL + verbatim
quote + source date; Claude spot-checks quotes and adds a recommendation per row) -> user
decides in the workbook -> Claude applies and reruns. Operators rarely publish energisation
dates; the agent's value is verification and surfacing judgement calls. Details: the
`quarterly-review` skill.

**User steers worth remembering:** FY27-FY29 are the priority years and should be defensible
against AEMO metering and Oxford; near term we aim to beat ESOO on timing (metering to Sep
2026, physical milestones, quarterly updates), Oxford / ESOO are reference benchmarks, not targets (user, 4 Dec); do not tune
QLD / SA / TAS to ESOO; the existing-fleet fill pace is an accepted method; say plainly when
a lever is our own; never print the API key; the user often has files open in Excel (never
kill Excel; copy rather than move locked files). Full list: section 7.

## 1. State of the repo

- Snapshot in use: `data/renewmap/snapshots/20261202T223120917703Z.json` (as-of 2 Dec 2026),
  the newest saved snapshot (the default for `regenerate_all.py` and the review builder).
- Inputs (all tracked, in `data/`): `assumptions.json` (scenarios), `capacity_phases.csv`
  (96 phase rows), `manual_overrides.csv` (project overrides), the three review CSVs, and
  `placeholder_research_2026-12.csv` (Dec 2026 research record for 19 operating sites, now
  folded into the overrides; kept for its sources, not read by any script).
- Outputs (git-ignored): `outputs/forecast_fy25_fy36/` (forecast), `outputs/*.xlsx|png|html`
  (charts, drivers, assumptions workbook), `outputs/near_term_review/` (review workbook),
  `outputs/forecast_comparison/` (latest forecast vs previous: png + xlsx).
- Forecast history (not ignored, untracked until committed): `data/forecast_history/`, one
  folder per forecast version, written by `compare_forecasts.py` inside `regenerate_all.py`.
  Two versions so far: `20261204T001043Z` (commit 3af7028 rebuilt on the 2 Dec snapshot,
  before the pilot review decisions) and `20261204T020952Z` (pilot decisions applied). When
  a run marks a real update (review decisions applied, new snapshot, recalibration), give it
  a label: `python compare_forecasts.py --label "..."` right after regenerating (the label
  applies only when the version is new, so pass it on the run that creates it, or edit that
  version's `meta.json`).
- Reference documents (git-ignored): `temp_docs/` (Oxford reports, ESOO exports, planning
  PDFs, QED source quotes).

## 2. Results now (NEM, TWh per financial year)

| | FY25 | FY26 | FY27 | FY28 | FY29 | FY30 | FY36 |
|---|---|---|---|---|---|---|---|
| Low | 4.12 | 5.25 | 7.10 | 7.76 | 8.61 | 10.10 | 23.76 |
| ESOO 2026 Slower Growth | | 5.03 | 6.39 | 7.93 | 9.35 | 10.51 | 15.14 |
| Medium | 4.12 | 5.25 | 7.49 | 9.73 | 11.95 | 14.37 | 39.12 |
| ESOO 2026 Step Change | | 5.03 | 7.74 | 10.13 | 12.80 | 15.45 | 33.69 |
| High | 4.12 | 5.25 | 7.86 | 11.67 | 15.12 | 20.63 | 59.18 |
| ESOO 2026 Accelerated Transition | | 5.03 | 8.77 | 12.30 | 16.36 | 20.07 | 52.45 |
| Metered (AEMO, via Oxford) | 3.9 | 5.0 | | | | | |

Figures above regenerated 7 Dec 2026 (after the construction-shift floor in A7b, which changes only high; low and medium are identical before and after it; the table is lower than the 4 Dec one for other reasons, since last regenerated, including the uncommitted Construction probability 0.90 / 0.95 / 1.0 in `assumptions.json`, register row A6). Earlier text: regenerated 4 Dec 2026 after the straight-line future ramp (7.5 / 6 / 4.5 yrs) and the medium timing change (Development 2.5, Construction 1.5 yrs), on top of the uncommitted `maturity_probability` edits in `assumptions.json` (medium progressing 0.15, early 0.05, stalled 0.01; high 0.35 / 0.20 / 0.10 / 0.02), which are higher than register row A9 below. Against ESOO 2026, FY30 is below Slower Growth (low 10.25 vs 10.51) and Step Change (medium 14.56 vs 15.45) but above Accelerated Transition (high 20.69 vs 20.07); the gap is reported, Oxford is no longer a target.

ESOO 2026 data centre series = Oxford Economics' 2026 forecast. FY26 5.25 vs 5.03 is mostly
our QLD (0.28 vs ESOO 0.08; ESOO appears to miss existing QLD sites).

AEMO QED fit, NSW+VIC average MW (all scenarios identical to Sep 2026, bar up to 2 MW):

| | Q1'25 | Q2'25 | Q3'25 | Q1'26 | Q2'26 | Q3'26 |
|---|---|---|---|---|---|---|
| AEMO QED actual | 433 | 438 | 482 | 585 | 655 | 709 |
| Model (medium) | 439 | 459 | 478 | 579 | 648 | 714 |

QED sources: `https://www.aemo.com.au/-/media/files/major-publications/qed/2026/qed-q1-2026.pdf`
(q2, q3 likewise). Q1 2026 NSW 398 / VIC 187; Q2 451 / 204; Q3 484 / 225. 2025 quarters are
back-calculated from QED's rounded year-on-year growth. QED has no QLD, SA or TAS figures.

Medium by pipeline block and region: `outputs/forecast_drivers.xlsx` and
`outputs/scenario_demand_by_region.csv`. FY30 is set mostly by existing and
under-construction capacity; FY36 is roughly a third each of existing, Construction and
Development. Top 10 projects are about a third of medium FY36 (CDC Marsden Park leads). The
NEM total also includes NT (about 0.2 TWh medium FY36: projects with no network recorded).

**FY27 spread: why ours (about 1.1 TWh) is narrower than ESOO's (2.38). Explain it this way;
do not tune it.** Oxford's FY27 is twelve months of forecast from data to March 2026; three
months of ours are metered. Half of the published series is Oxford's top-down Economic
Approach, not tied to energised capacity, so its scenarios diverge from the first year.
Slower Growth FY27 6.39 TWh = 729 MW average = the actual Jul-Sep 2026 run rate, i.e. zero
growth for the rest of FY27; our low cannot go below about 7.0 with any lever tested. From
FY28 our levers replicate ESOO's spread. Replicating FY27 exactly would need our own
top-down series blended 50/50, as Oxford does: not recommended, not built.

## 3. How demand is calculated

Per project (or per phase, where `capacity_phases.csv` has rows):

`average MW = facility MW x utilisation x ramp share x probability`, **calculated for each
calendar month**; MWh = average MW x hours in the month, and a financial year is the sum
of its months. Facility MW = IT MW x PUE where capacity is recorded as IT load; facility
load is used as is; unknown basis is treated as facility load. Utilisation is
`utilization_new` for capacity commissioned from 1 Jul 2026, else `utilization`. The
ramp share starts from the commissioning month (phase date, override date, or the status
timing assumption plus maturity delay, with any DA-derived date as a floor) and follows
the ramp: older and newer capacity follow a list of operating-year averages ((t + 0.5) / N for a linear N-year list), future capacity (first loaded from 1 Jul 2026) a straight line, t / N, reaching 100% exactly N years after the start. Probability depends on
status (Operating / Commissioning / Construction) or, for Development, on the maturity
rating (manual override, else from DA status).

## 4. Assumption register

All scenario values are in `data/assumptions.json` (low / medium / high); every assumption
is also listed in `outputs/scenario_assumptions.xlsx`. Sensitivities are one-at-a-time on
medium, NEM TWh. **The sensitivity column mixes vintages** (many rows predate the 3 Dec
monthly engine and QED calibration, when the base was FY26 4.97, FY30 14.14, FY36 35.08):
use it for direction and rough size only, and take current figures from
`outputs/forecast_drivers.xlsx`.

| # | Assumption | Low / Medium / High | JSON key | Basis | Medium sensitivity (FY26 / FY30 / FY36) | Pinned by |
|---|---|---|---|---|---|---|
| A1 | Mature utilisation, existing capacity | 0.50 all | `utilization` | AEMO 'around 50%', Oxford 51/47/45%, Equinix vs NGER. Flat: metering pins it | | Metered FY25/26 |
| A1b | Mature utilisation, capacity from 1 Jul 2026 | 0.45 / 0.50 / 0.60 | `utilization_new`, `utilization_new_from` | Our deviation (Oxford holds it flat). High: AI training near-flat, pre-leased (EPRI 75% / 57%, NEXTDC 0.61-0.66). Low: oversupply, idle contracted (Oxford 45%, Ireland ~44%) | 45% / 60%: FY36 32.5 / 40.2 | |
| A2 | PUE = rated facility MW / IT MW (IT-load capacity only) | 1.35 all | `pue` | Planning documents: 1.21-1.45, median 1.39 (EVIDENCE.md section 4). Not a scenario driver. Old low 1.5 / high 1.25 ran against the scenarios | 1.25 / 1.45: FY36 33.9 / 36.3 | Metered FY25/26 |
| A3 | Ramp, older capacity (before cut-off, and undated Operating) | 8 yrs all | `ramp_up` | Refit with utilisation fixed at 0.50 under the monthly engine: FY25 4.12 / FY26 4.97 (metered 3.9 / 5.0) | 7 / 9 yrs: FY26 5.13 / 4.79 | Metered FY25/26 |
| A4 | Ramp, newer capacity (first loaded 1 Jul 2022 to 30 Jun 2026) | 6 yrs all | `ramp_up_new` | Oxford 2026 **median** 6 yrs (mean 7.1). Same in every scenario: in metering to Sep 2026 | see workbook | Metered (QED) |
| A4b | Ramp, future capacity (first loaded from 1 Jul 2026), **straight line** | 7.5 / 6 / 4.5 yrs | `ramp_up_future_years`, `ramp_up_future_from` | User-set 4 Dec 2026 (was 7 / 6 / 5 as operating-year-average lists: Oxford median 6 yrs, ±20%). Share = months since start / (12 x N): 0% at the start, k/N after k years, 100% at N years. Our own definition; the older and newer ramps (A3, A4) stay as operating-year-average lists fitted to metering. Versus the earlier operating-year-average lists (7 / 6 / 5), FY30: low -0.67, medium -2.08 (with the medium timing change), high -2.43 | |
| A4c | Fill pace, metered period (capacity first loaded before 1 Jul 2026) | 2.2 from 1 Oct 2025, all | `ramp_speed_schedule[0]`, `ramp_speed_capacity_before` | Fitted to AEMO QED actual NSW+VIC load Q1 2025 - Q3 2026 (709 MW, model 710) | 2.4 / 2.0: FY26 5.26 / 5.18; FY30, FY36 unchanged | Metered (QED) |
| A4d | Fill pace from 1 Oct 2026 (same capacity) | 0.5 / 2.2 / 3.3 | `ramp_speed_schedule[1]` | Medium: observed pace continues. Low our own (AI fit-outs slow; Oxford 'slower utilisation growth'). High 1.5x (Oxford: existing ramps faster in AT) | 3.3 / 0.5: FY30 16.06 / 14.80; FY36 unchanged | |
| A7b | Construction timing (dated phases from 1 Oct 2026) | +12 / 0 / -6 months | `construction_shift_months`, `construction_shift_from` | Our own stand-in for Oxford's scenario allocation of whole projects and network-supplied start dates. 1.4 GW of phases dated in FY28. Floor (7 Dec 2026): an earlier shift cannot start a phase before the snapshot month (code: `shift_construction_tranches(..., as_of)`), and never delays a phase already dated before it; with the 2 Dec snapshot, six high-scenario phases (216 MW) start 1 Dec 2026 instead of 1 Oct, high FY27 -0.04, FY28-30 -0.06 TWh | -6 / +12 months: FY30 16.89 / 14.35; FY36 unchanged | |
| A5 | Newer-ramp cut-off date | 1 Jul 2022 (all) | `ramp_up_new_from` | Oxford 2025 Rapid AI convention | 2020: 5.20 / 15.15 / 35.91; 2025: 4.42 / 14.38 / 35.91 (pre-restructure) | Metered |
| A6 | Construction probability | 0.90 / 0.95 / 1.0 | `status_probability.Construction` | Planning assumption; Oxford gives no construction-stage figure in text | 80%: 4.93 / 14.32 / 34.14; 100%: 4.93 / 15.40 / 36.51 | |
| A7 | Construction timing (undated) | 2 / 1.5 / 1 yrs | `status_timing_years.Construction` | Planning assumption; most big campuses now have dated phases. Medium 1 -> 1.5 on 4 Dec 2026 (user) to separate medium from high | 0 yrs: FY30 15.85; 2 yrs: FY30 14.35; FY36 unchanged (earlier vintage) | |
| A8 | Development timing (first load, years after snapshot, before maturity delay) | 4 / 2.5 / 2 yrs (4 Dec 2026: medium 2 -> 2.5 on user instruction to separate medium from high; earlier session: high 3 -> 2 to reach Accelerated FY30; medium 3 -> 2 with re-graded probabilities to reach Step Change FY30) | `status_timing_years.Development` | Audit: campuses under way take 2-3 yrs from construction start to first hall. User rejected 5-6 yrs as not credible | 1 yr earlier: 4.93 / 15.96 / 36.67; 1 yr later: 4.93 / 14.84 / 34.08 | |
| A9 | Maturity probability (advanced / progressing / early / stalled) | L 0.15 / 0.072 / 0.03 / 0; M 0.28 / 0.10 / 0.04 / 0.012 (re-graded later session: advanced = Oxford median 28%); H 0.30 / 0.18 / 0.09 / 0.018 | `maturity_probability` | x0.6 of the earlier set, calibrated so medium FY36 sits just above Step Change. Argued by MW-weighted realisation (Oxford Step Change implies about 5.8 GW of new rated capacity at full load by FY36), not Oxford's 28% count median | x0.5: 4.93 / 14.91 / 28.77; x1.5: 4.93 / 15.35 / 43.06 | FY36 steer |
| A10 | Maturity delay (advanced / progressing / early / stalled) | 0 / 1 / 2 / 3 yrs, except early: low 3 / medium 2 / high 1 | `maturity_delay_years` | Our own stand-in for NSP start dates. `early` (DA not lodged) also carries policy risk: tighter approvals in low, fast-tracking in high (user: intervention most likely hits unlodged DAs) | none: FY36 36.7; +1 each: 33.0 | |
| A11 | DA status to maturity | Approved advanced, Assessment progressing, Not Submitted early, Not Approved / Withdrawn stalled | `da_status_maturity` | Judgement; overridden per project by `maturity` in overrides | | |
| A12 | Development spread | [1.0] (off) | `development_spread` | Off: not in Oxford's method and double-counts with the ramp. **User rejected spread** | 4 yrs: FY36 32.79; 6 yrs: FY36 30.35 | |
| A13 | Fallback probability (other statuses, no maturity) | 0.5 / 0.5 / 0.7 | `project_probability` | Rarely used | | |
| A14 | DA timing defaults | 1.5 yrs approval, 2 yrs build | not in JSON (code defaults; per-scenario keys `da_approval_years`, `build_years` work) | Only for Development projects with DA dates; now a floor on the maturity-delayed date, not added to it (double count fixed). Build 2 yrs has no source: Construction audit suggests 2-3; 2.5 would be better supported (FY36 effect under 1 TWh) | | |
| A15 | Segment ramps | not set | `ramp_up_by_segment` | Built but dormant; user steer: hyperscale not slower | | |
| A16 | Planned phases of Construction campuses | Development maturity probability; undated ones use Development timing | rule in code | Construction audit 3 Dec | see section 5 | |

The sensitivity chart is `outputs/forecast_sensitivity.png`. Rows marked yellow in the
workbook move FY26 by more than 5%: metered data pins those (A1-A5, A4c), so changing one needs
a refit against the QED quarters (`python check_qed.py`: model NSW+VIC quarterly average MW vs
QED). Add each new QED quarter to `QED_ACTUALS` in that script when AEMO publishes it.

## 5. Project-level assumptions (judgement calls worth interrogating)

In `data/capacity_phases.csv` (96 rows) and `data/manual_overrides.csv` (180 projects with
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
- **Marsden Park:** SSD stage 1 Sep 2027, stage 2 Nov 2028, stage 3 Dec 2029 (re-timed 4 Dec from
  CDC's "Commissioning & handover: September 2027 - December 2029"; review A-14). SSD stage 2 (MP2/MP5, within the approved 720 MW / 504 MW
  IT SSD) stays under construction, unconfirmed. CDC's separate "Stage 2" SSD, the uplift to
  743.5 MW IT, is pre-lodgement and in community engagement (user, 3 Dec): planned phase rated
  `early`, 342 MW facility (239.5 MW IT x 1.43, the approved SSD's ratio); project total
  1,072 MW facility.
- **Added 4 Dec 2026 (no MW in Renewmap):** AirTrunk MEL3 1,800 MW facility from an internal
  source (980 MVA initial, 1,200, 1,800 MVA ultimate), seven equal planned
  phases Jan 2030 to Jan 2039 (split and dates ours). Microsoft Cawley Road sized from floor and
  land area at the user's request: MEL04 20 MW (operating Feb 2025), MEL05 48 MW (Nov 2026),
  MEL06 48 MW (`progressing`; may duplicate MEL05). Medium effect: FY27 +0.07, FY30 +0.22,
  FY36 +0.64 TWh; QED Q3 2026 710 -> 716 MW. Details in `KNOWN_ISSUES.md` section 2.
- **Yallourn Data Centres 1 and 2 (YESP):** basis changed to IT load, 1,000 MW IT per site
  (internal source), so 1,350 MW facility each; still `early`. FY36
  +0.03 / +0.12 / +0.33 TWh. **Julius Avenue:** an internal source gives 170 MW peak IT; user
  (4 Dec) kept 120 MW facility (approved DA cap; 170 matches the pre-reduction 169 MW).
- **Other project data:** user is content to leave the remaining items until review or the
  next Renewmap update.
- **Southgate:** "Southgate" is ambiguous (Firmus uses it for Launceston, George Town,
  Wesley Vale, Stirling North and Tailem Bend); name the site. **Stirling North** (SA,
  1500 MW): user says the Firmus/CDC partnership is not going ahead but the site seems to
  remain in development, chance unclear; it is already Development / early (0.054, 0.30 TWh
  medium FY36), unchanged. Launceston (TAS, 104 MW) stays as audited.

## 6. How to test and apply a change

The full procedure is the `model-change` skill (`.claude/skills/model-change/SKILL.md`). In
short:

1. **Try it on a copy first** (session scratchpad), always passing `--output-dir`:
   ```powershell
   python renewmap_forecast.py data/renewmap/snapshots/20261202T223120917703Z.json --start-year 2025 --end-year 2036 --assumptions <copy.json> [--phases <copy.csv>] [--overrides <copy.csv>] --output-dir <scratch dir>
   ```
   For many variants, loop over `build_forecast(payload, assumptions, 2025, 2036, as_of=...,
   phases_path=...)` as `build_driver_analysis.py` does.
2. **Check the constraints in section 7.**
3. **Apply.** `assumptions.json` by JSON round trip (`json.dumps(obj, indent=2)` plus the
   trailing newline reproduces it byte for byte). CSVs with Python's `csv` module, keeping
   encoding and line endings: `manual_overrides.csv` and the review CSVs have a BOM and CRLF;
   `capacity_phases.csv` is LF, no BOM. `project_status` in the overrides file is context
   only and never applied: to treat a Construction project as Development, add an undated
   `planned` phase covering its capacity.
4. **Regenerate everything:** `python regenerate_all.py` (tests; forecast with
   `--project-months` into `outputs/forecast_fy25_fy36`; charts; drivers; assumptions
   workbook; QED fit; review list). A step that fails because its workbook is open in Excel
   is reported at the end; close the file and rerun.
5. **Record it:** this file (sections 2, 4, 7 and "Start here"), `EVIDENCE.md` (new
   sources), the `BASIS` text in `export_assumptions_workbook.py` if the reasoning for a value
   changes, and `KNOWN_ISSUES.md` (close what is done, add what is left open). The commit
   message is the dated record.

## 7. Constraints and user steers (check every change against these)

- **Metered fit (primary):** AEMO QED quarterly NSW+VIC actual load to Q3 2026 (table in
  section 2; rerun `python check_qed.py`); all scenarios identical through Sep 2026
  except up to 2 MW from capacity first loaded Jul-Sep 2026. Annual: FY25 4.12 vs metered 3.9 (2025 quarters fit; difference
  is mainly our larger QLD), FY26 5.25 vs ESOO 5.03 (QLD 0.28 vs 0.08). Moving A1-A5 or A4c
  breaks the fit unless refitted to QED. A1, A2 and A3 are flat across scenarios.
- **Oxford is a benchmark, not a target (user, 4 Dec 2026):** "we are no longer fixated on Oxford's projections, it was just a calibration step to begin with". The old steers "FY30 not below Oxford in any scenario" and "medium FY36 near but above Step Change" are retired. Now FY30 low 10.25 / medium 14.56 / high 20.69 vs ESOO 10.51 / 15.45 / 20.07; FY36 medium 39.66 vs Step Change 33.69. Still report the gap to ESOO after each change. The metered fit (AEMO QED) remains the primary constraint.
- **FY36:** no target now (see above). Low and high keep the ordering low < medium < high; the user has not set targets for them.
- **Ordering** low < medium < high in every year.
- **Structure:** prefer Oxford-consistent mechanisms (probability x rated MW x ramp x mature
  load; one start date and a ramp per project). Every lever must be defensible to the user's
  team; say plainly when a lever is our own invention.
- **Rejected, do not propose again:** Development spread; Development first load 5-6 years
  after DA approval; 12-year older / 4-year newer ramp refit.
- **Dropped by the user:** existing-fleet missing-sites refit; tuning QLD / SA / TAS to ESOO.
- Hyperscale should not be assumed slower to ramp.
- **New-capacity utilisation uplift parked (4 Dec 2026):** the user expects Australia to host
  mostly AI inference, not training, so do not propose raising `utilization_new` or an AI
  workload split unless they raise it. Research pass that day: AI training ~0.62 of rated
  capacity, cloud/inference ~0.55, colocation ~0.50 (LBNL 2024, EPRI 2026, IEA); Firmus
  Tasmania submission 85% of 444 MW contracted; EIS greenhouse chapters assume 100%.
- **FY27-FY29 are the priority years**, defensible against AEMO metering and Oxford; growth
  should come mainly from Operating, Commissioning and late-stage Construction. Near term we
  aim to beat ESOO on timing. FY27 scenario spread: explain
  it (section 2), do not tune it.
- The existing-fleet fill pace (`ramp_speed_schedule`) is an approved, QED-fitted method;
  never describe it as rejected.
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

## 9. Other open items

Moved to `KNOWN_ISSUES.md` (4 Dec 2026).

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
- Research agents for the review and override passes: `general-purpose` subagents (Sonnet
  is enough), research only, never editing repo files; Claude verifies quotes before anything
  reaches the model. Prompts and output columns are in the `quarterly-review` and
  `snapshot-refresh` skills.
- Claude's user-level memory for this project holds the benchmarks and steers
  (`oxford-economics-benchmarks`, `esoo-regional-benchmarks`, `review-decisions-in-chat`,
  `fill-acceleration-approved`); this file is the fuller record.
