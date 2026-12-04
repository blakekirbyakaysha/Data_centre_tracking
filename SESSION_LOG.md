# Session log: data centre demand model

Dated session notes, newest first, moved verbatim out of `HANDOFF.md` on 4 Dec 2026 so
that the handoff holds only the current state. Figures here were correct when written and
are often superseded; for current results, settings and steers read `HANDOFF.md`. The
evidence behind each calibration is in `RESEARCH_PLAN.md`.

Section numbers ("section 7" etc.) refer to the
`HANDOFF.md` of the time, whose structure the current file keeps.

## 4 Dec 2026, evening: forecast history and latest-vs-previous comparison

- New `compare_forecasts.py` (run by `regenerate_all.py` after the forecast): archives each
  new forecast version to `data/forecast_history/` and writes
  `outputs/forecast_comparison/forecast_comparison.png` and `.xlsx` comparing the latest
  version with the previous one (NEM by scenario, change by FY, by region, medium monthly,
  project movers FY27-29). 3 new tests (106 pass).
- Seeded the history with commit 3af7028 rebuilt on the 2 Dec snapshot (scratch worktree),
  so the first comparison is the pilot review decisions: inputs changed
  `capacity_phases.csv` only; medium FY28 +0.09, FY29 +0.17, FY30 +0.21, FY36 +0.05 TWh;
  high FY27 +0.07, FY30 +0.31; low FY30 +0.13. Movers: CDC Marsden Park +0.21 and AirTrunk
  MEL2 +0.04 TWh over FY27-29 (medium). All of it NSW and VIC.

## 4 Dec 2026, late: repo tidy-up, project skills

- Docs: `HANDOFF.md` now holds the current state only (results table refreshed to the
  post-decision run, stale figures in sections 4-7 corrected, section 6 points to the
  `model-change` skill); dated sessions moved verbatim into this file. `README.md` gains a
  documentation map, a quick start, its own near-term review and skills sections, and a
  corrected data layout (assumptions now in `data/`). `RESEARCH_PLAN.md` results updated.
  New `CLAUDE.md` with working rules.
- `regenerate_all.py`: runs tests and every output step in order (latest snapshot by
  default; always `--project-months`). Verified: full run completes, results unchanged.
- `requirements.txt`: added pandas, openpyxl, matplotlib (imported but not listed).
- Deleted `outputs/near_term_review/review_notes.csv` (byte-identical stale copy); issue I003
  closed.
- Project skills in `.claude/skills/`: `quarterly-review`, `apply-review-decisions`,
  `benchmark-update`, `model-change`, `snapshot-refresh`, written from the workflows used in
  the 3-4 Dec sessions.

## 4 Dec 2026 (commits 3af7028, ec84101): TAS vs ESOO, near-term review list, three override fixes

**Pilot decisions DONE (4 Dec, evening; user decided in the workbook, first use of the import).**
11 decisions imported; 9 applied (`applied_on` 2026-12-04), A-08 and B-15 deferred.
- A-14 Marsden Park (user note, CDC's own page https://cdc.com/locations/new-south-wales/marsden-park/:
  "Commissioning & handover: September 2027 – December 2029", approved campus, excl. Stage 2 uplift):
  SSD stage 1 Jan 2028 -> **Sep 2027**, stage 2 Jul 2029 -> **Nov 2028** (mid-window, even spacing is
  our assumption), stage 3 Jul 2031 -> **Dec 2029**.
- A-19 MEL2 Building 1 Dec -> **Oct 2027**. A-21: user checked permit PA2403452, no timing.
- A-04 SYD3 no change; AirTrunk's own release (27 Oct 2026) now cited ("completion expected by
  mid-2028"). A-12 MEL02B stays Jul 2028. A-09, A-10, B-09, B-12 confirmed no change.
- **Effect (TWh, medium):** FY27 0.000, FY28 +0.086 (10.205), FY29 +0.166 (13.043), FY30 +0.207
  (16.247), FY31 +0.262, FY36 +0.049 (35.955). High FY27 +0.075 (-6 month lever pulls Sep/Oct 2027
  into FY27); low FY29 +0.063, **low FY30 10.745 > SG 10.51** (I006 OK). Ordering holds; QED fit
  unchanged (Q3 2026 710 vs 709). Medium FY30 now 0.75 above Oxford 15.5 (was 0.54).


- **TAS vs ESOO explained (no model change).** ESOO TAS FY27-30 (0.32 / 0.51 / 0.54 / 0.57 SC,
  present even in Slower Growth) is reproduced by Firmus Launceston at 104 MW x ~55% from Aug 2026,
  full within 4-12 months, i.e. the Aurora-Firmus retail agreement (media release 25 Mar 2026:
  "ramp up ... from August 2026, increasing to a maximum of 104MW from November 2026"). Oxford's
  stated linear ramp (minimum 5 years) cannot produce it. The schedule has slipped: first 42 MW
  hall only topped out by 7 Oct 2026, so our Jul 2027 first hall stands. FY31+ ESOO growth implies
  about 180 MW effective at George Town (TasNetworks George Town PADR, 29 May 2026: 600 MW Bell Bay
  enquiry, ~300 MW first stage) vs our 288 x 0.28; left alone (user: do not tune TAS to ESOO).
- **Positioning agreed in discussion:** near term (12-24 months) we can beat ESOO on timing
  (metering to Sep 2026, physical milestones, quarterly updates); from FY30 stay anchored to Oxford.
- **Near-term review list:** `build_near_term_review.py` -> `outputs/near_term_review/`. Top 30
  timing-group projects (Construction / Commissioning / Development, plus Operating sites with any
  unbuilt phase) cover 99.9% of FY28 and 89% of FY30 timing growth. Rerun quarterly with QED.
  `data/review_notes.csv` (hand-edited input; moved out of the git-ignored `outputs/`) was
  drafted by an agent from our notes: a starting point, not verified. A stale copy remains at
  `outputs/near_term_review/review_notes.csv` (was open in Excel); delete it once closed.
- **Overrides (user, 4 Dec):** Julius Avenue 169 -> 120 MW facility (NSW assessment report);
  Supernode 800 MW facility load confirmed (old "site power" caveat superseded); NEXTDC M3
  expansion stays 165 MW IT (expansion only; existing M3 is a separate line; ~225 MW total site).
- **Results:** medium FY30 16.04 (was 16.05), FY36 35.91 (was 35.97); low FY30 10.61 still above
  SG 10.51; QED fit unchanged. All outputs regenerated, now with `--project-months` (the monthly
  project file had been stale since 3 Dec 15:34; section 6 now always passes it).
- **Review workflow (later, 4 Dec):** list now ranked by FY27-29 exposure = demand from capacity
  first loaded after the snapshot (extra engine run without it; metered fill excluded), tiers
  A/B/C = 50/30/20% of exposure. New tracked inputs: `data/review_issues.csv` (issues log, owner
  You / Claude) and `data/review_proposals.csv` (agent proposals with source, quote, date, Claude's
  recommendation; user sets `decision`). Workbook opens on "Your actions" (Decide / Optional /
  Confirm no change, then tier, then exposure).
- **Pilot (top 10, two Sonnet agents):** 36 rows; 1 date proposal (MEL2 Dec -> Oct 2027), 9 items
  the agent could not resolve, rest confirmations. Three quotes verified against local PDFs.
  Operators rarely publish dates, so the agent's value is verification and surfacing judgement
  calls, not new dates. Awaiting the user's decisions on A-04, A-12, A-14, A-19; then Claude applies
  accepted changes, reruns, and checks low FY30 vs 10.51 (issue I006).
- **Open from the review list:** Laverton One first-tranche MW placeholder; M3 expansion date
  (Jemena works suspended); MEL01C date passed; Brooklyn Two BK3 and Equinix SY5 Phase 4 are
  undated (SY5 tracker says Q1 2027). Eastern Creek 5/6 and Beard BE1 (stale Renewmap status) are now treated as fill by the review script.

## 3 Dec 2026, night (commit 3af7028): calibrated to AEMO metering to Sep 2026; scenario levers from Oct 2026

**Why.** AEMO Quarterly Energy Dynamics (QED) reports actual data centre load for NSW and VIC
through Q3 2026 (Jul-Sep), three months into FY27 and after ESOO 2026 (Oxford had metering only
to end of March 2026: report footnote 40). The model tracked the metering to Q3 2025, then fell
behind: Q3 2026 NSW+VIC actual 709 MW vs model 613 MW. FY26 still matched (4.98 vs 5.03) only
because the model was high in H1 and low in H2. That start-point error was most of the FY27 gap.

| NSW+VIC avg MW | Q1'25 | Q2'25 | Q3'25 | Q1'26 | Q2'26 | Q3'26 |
|---|---|---|---|---|---|---|
| AEMO QED actual | 433 | 438 | 482 | 585 | 655 | 709 |
| Model now (all scenarios) | 438 | 457 | 476 | 575 | 644 | 710 |

QED sources: `https://www.aemo.com.au/-/media/files/major-publications/qed/2026/qed-q1-2026.pdf`
(q2, q3 likewise). Q1 2026 NSW 398 / VIC 187; Q2 451 / 204; Q3 484 / 225. 2025 quarters are
back-calculated from QED's rounded year-on-year growth. QED has no QLD, SA or TAS figures.

**What was built (approved by the user).**
- **Metered calibration, common to all scenarios:** `ramp_speed_schedule` first entry 2.2 from
  2025-10-01, for capacity first loaded before `ramp_speed_capacity_before` 2026-07-01 (it moves
  along its own ramp 2.2x as fast). Fitted to the six QED quarters; ramp lengths or utilisation
  levels cannot fit the shape (they shift 2025 and 2026 together). `ramp_up_new` is 6 years in
  every scenario again (it was 7 / 6 / 5): metered history is shared.
- **Scenario fill pace from 2026-10-01** (first unmetered month), schedule second entry:
  0.5 / 2.2 / 3.3. Low is our own value (AI fit-outs slow); high is 1.5x medium.
- **Scenario construction timing:** `construction_shift_months` 12 / 0 / -6 with
  `construction_shift_from` 2026-10-01 moves dated under-construction phases (all Construction
  capacity is phased) dated from Oct 2026; none moves before that date. Stands in for Oxford's
  scenario allocation of whole projects and network-supplied start dates.
- `ramp_up_future` 7 / 6 / 5 years for capacity first loaded from 2026-07-01 (unchanged).
- Code: `validate_scenario`, `shift_construction_tranches`, schedule in the monthly loop
  (elapsed = months since start + sum of (pace - 1) x months in each window). 95 tests pass.
- Workbook: Ramp-up sheet pace table; Scenarios sheet rows for both paces, the capacity date
  and the construction shift. Driver analysis rows: metered pace 2.4 / 2.0, scenario pace
  3.3 / 0.5, construction -6 / +12 months (it reports FY26 / FY30 / FY36 only; FY27 columns
  would need a refactor of its hardcoded three-year layout).

| TWh | FY26 | FY27 | FY28 | FY29 | FY30 | FY36 |
|---|---|---|---|---|---|---|
| Low | 5.22 | 7.07 | 7.75 | 8.92 | 10.61 | 24.64 |
| ESOO Slower Growth | 5.03 | 6.39 | 7.93 | 9.35 | 10.51 | 15.14 |
| Medium | 5.22 | 7.50 | 10.12 | 12.88 | 16.05 | 35.97 |
| ESOO Step Change | 5.03 | 7.74 | 10.13 | 12.80 | 15.45 | 33.69 |
| High | 5.22 | 8.13 | 12.43 | 15.85 | 21.93 | 53.84 |
| ESOO Accelerated Transition | 5.03 | 8.77 | 12.30 | 16.36 | 20.07 | 52.45 |

FY26 5.22 vs 5.03: mostly our QLD (0.28 vs ESOO 0.08). FY27 medium by region: NSW 4.64 vs
4.33, VIC 2.43 vs 2.89, TAS 0.00 vs 0.32, QLD 0.28 vs 0.08.

**FY27 spread: why ours (1.06) is narrower than ESOO's (2.38). Explain it this way; do not tune it.**
- Oxford's FY27 is twelve months of forecast from data to March 2026; three months of ours are metered.
- Half of the published series is Oxford's top-down Economic Approach (GVA by scenario, AI
  adoption, logistic intensity with midpoint 2027 in SG / SC and 2029 in AT, Asia-Pacific
  servicing). It is not tied to energised capacity, so scenarios diverge from the first year.
- Project Approach scenarios include or exclude whole projects by status and connection status,
  with network-supplied start dates; ramps ±20%; existing sites ramp faster in AT and slower
  utilisation growth in SG.
- Slower Growth FY27 6.39 TWh = 729 MW average = the actual Jul-Sep 2026 run rate: zero growth
  for the rest of FY27. Our low cannot go below about 7.0 with any lever tested (holding load
  flat from September gives about 6.6 on our basis). High would need about 1,000 MW average to
  reach 8.77, beyond the dated capacity.
- From FY28 the levers replicate ESOO's spread (ours 4.68 vs 4.37 in FY28).
- Replicating the FY27 spread exactly would need our own top-down series blended 50/50, as
  Oxford does. Not recommended; not built.

**Open:** medium FY30 is now 16.05 (above Step Change 15.45), so the earlier "0.2 below" question
is resolved. Low with Construction probability 0.7 would track SG FY28-29 more closely but puts
FY30 below SG (10.19); not applied.

## 3 Dec 2026, evening: FY27-FY29 gap to ESOO, directory clean-up (uncommitted)

- **Clean-up:** `assumptions.json` moved to `data/assumptions.json` (all inputs now in `data/`);
  the forecast's default output is `outputs/forecast` (was `data/renewmap/scenarios`, which held
  stale outputs next to the live input). Deleted: stale forecast outputs, a duplicate snapshot
  (`20261124T005230716453Z`, identical to `...004843...`), and two duplicate PDFs in `temp_docs/`.
  Tests pass (81), and the forecast and assumptions workbook were regenerated with unchanged results.
- **Gap, medium vs Step Change:** FY27 6.22 vs 7.74, FY28 8.23 vs 10.14, FY29 11.48 vs 12.80
  (ex-QLD worse: -1.72 / -2.11 / -1.62). High is also below Step Change in FY27-28.
- **Diagnosis: the gap is in shape, not level.** ESOO grows about 2.4-2.7 TWh every year from FY27; ours grows
  1.25 / 2.0 / 3.25 / 4.0. ESOO's FY27 step (+2.7 TWh, +54%) is 2.5 times metered FY25-26 growth
  (+1.1). Causes: (1) installed probability-weighted capacity rises only 0.2 GW in FY27, then
  2.1 GW in FY28, because the Construction audit dates most first halls Sep 2027 - Jan 2028 (VIC
  above all); Oxford uses NSP ramp-start dates. (2) A linear 6-year ramp gives about 8% of mature load in year 1, including
  for capacity energised in FY26 (MEL1, Brooklyn); Oxford models existing sites from LIL surveys
  and operator interviews. (3) By region: VIC 1.05 of the FY27 gap of 1.52 (already 0.22 short at
  FY26), TAS 0.32 (ESOO has Launceston-scale load at high utilisation from FY27), NSW 0.35; our
  QLD (+0.2) masks it. (4) Half of ESOO is the smooth Economic Approach.
- **Tests (scratch, medium):** no single lever closes FY27 without overshooting FY30: ramp 5 yrs
  FY27 -1.25 / FY30 +1.25; phases 12 months earlier -1.39 / +0.69; front-loaded ramp from Jul
  2025 (30/55/75/90/100%) -1.53 / +3.41 (FY26 drops to 4.83). No change applied; awaiting user.
- **Follow-up (user: "it must be timing"). Two timing errors found:**
  1. About 1 GW of under-construction capacity has no date (phases with blank
     `first_operation_date`: SYD2 Shell C / Phase 5, Laverton One balance, Laverton Two, Brooklyn
     third facility, M2 liquid-to-chip; whole projects MEL01C/D, Vantage MEL1, SYD02, SYD091) and
     defaults to snapshot + 1 yr = 1 Dec 2027. First load by quarter: FY27 195 MW in total, FY28 Q2
     1,285 MW. The default rolls forward with every snapshot.
  2. The ramps fit the FY26 level but not the metered growth: model FY25-26 +0.86 vs metered +1.1.
     Grid fit to both years: older 12 / newer 4 yrs (0.7% error vs 5.6% now); the newer ramp is below Oxford's 5-year minimum.
  - Medium tests: refit only: FY27-30 6.63 / 9.33 / 13.91 / 19.41; + undated Construction at
    snapshot (upper bound): 7.12 / 10.55 / 15.00 / 20.49; + Development back to pre-option-1:
    FY30 18.50. Timing explains most of the FY27-29 gap but pushes FY30 well above ESOO.
  - **Bug (FIXED):** fractional `status_timing_years` (e.g. 0.5) was silently treated as invalid,
    and those projects dropped out of the forecast. Fractions are now allowed (rounded to whole months), and invalid
    values raise an error in `validate_scenario` (2 new tests, 83 pass).
- **Undated construction dated (APPLIED to `data/capacity_phases.csv`, 96 rows; notes start
  "Timing research 3 Dec 2026"):** Laverton = 230 MW across LA1-LA3 (LA1 first tranche Oct 2026, LA1
  balance 57 Apr 2027, LA2 73 Oct 2027, LA3 80 Jan 2028; Campus Two balance 220 planned); Brooklyn
  third facility 174 is NOT under construction -> planned/advanced; M2 60 Apr 2027; SYD2 Shell C
  Jun 2027, Apollo Place Dec 2027; S3 12 Mar 2027; SY5 Ph3 built Jan 2026; Vantage MEL1 32+32 Apr
  2027 / Jan 2028; MEL01C Jan 2027, MEL01D Jul 2027; SYD091 Oct 2027; DCI SYD02 Feb 2028; Equinix SY10 -> planned
  (no works evidence); IC3 Super West 6 Jan 2027 + 13 Jun 2027 + 28 planned; GE1 and SC2 1 MW initial.
  Most dates are low-confidence tracker or press estimates. Effect is small: medium FY27-30 6.26 / 8.35 /
  11.37 / 15.23, FY36 35.97. **Medium FY30 is now 0.2 below ESOO (steer: not below).**
- **User steer (3 Dec, evening):** rejects 12/4 ramp refit. FY27-30 is the most certain period and
  should align best with Oxford; growth should come mainly from Operating, Commissioning and late-stage
  Construction. Not goal-seeking, but "reasonably close".
- **Finding:** FY27 is set by capacity energised by Jun 2026 (2.17 GW rated); ramps for later
  capacity barely move it. Metered FY25/26 pin how fast that fleet filled up to Jun 2026.
  A faster hyperscale segment ramp breaks the metered fit (FY26 5.5-5.9).
- **Existing-fleet fill pace (scratch test, before the QED data):** from 1 Jul 2026, capacity
  energised before then advances along its ramp k times faster. Medium: k 2 -> 6.73 / 9.56 / 12.75 /
  16.06, FY36 35.97; k 2.5 -> 6.95 / 10.02 / 12.90 / 16.06. Superseded by the QED-fitted
  calibration (k 2.2 from Oct 2025; see the top of this file).
- **ESOO 2025 vs 2026 (NEM, Step Change):** ESOO 2025 had FY26 4.69 / FY27 5.94 / FY28 7.69 / FY30
  11.79. Actual FY26 5.03 came in 7% above it, yet ESOO 2026 raised FY27 to 7.74 (+30%) and FY28 to
  10.14 (+32%). Our medium FY27 (6.26) is above ESOO 2025's 5.94. Oxford attributes the upgrade
  partly to method: "a faster expected project ramp" and a logistic electricity-intensity curve
  (Economic Approach, 50% of the published series), plus a larger pipeline. So the FY27 gap is
  mostly Oxford's changed assumptions, not missing capacity.
- **Post-metered utilisation uplift on existing capacity (scratch `util_uplift_test.py`):** medium
  0.55 / 0.60 phased over 24 months: FY27 6.43 / 6.60, FY30 16.10 / 16.98, FY36 36.92 / 37.88. It
  hardly moves FY27 (it scales load still low on its ramp) and lifts the long run permanently.
- **Scenario spread:** existing-fleet utilisation, PUE and older ramp are flat by design, so FY27
  barely differs between scenarios; Oxford varies exactly those (existing ramps faster in AT, "slower
  utilisation growth" in SG). Our FY26 also differs by scenario (4.79-5.24) although it is metered.

## 3 Dec 2026, afternoon: monthly engine and scenario restructure (commit 84d5391, branch monthly-engine-and-scenario-restructure)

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

## Repo state before the 3 Dec restructure (commit cd4893b)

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
