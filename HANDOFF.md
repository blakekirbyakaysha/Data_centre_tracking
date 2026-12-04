# Handoff: data centre demand model (4 Dec 2026, end of day)

## START HERE (next session)

**State.** Branch `monthly-engine-and-scenario-restructure`, all work committed (not pushed).
Commit `3af7028` (4 Dec) holds the QED calibration, scenario levers, the first review list and
the three override fixes. Commit `ec84101` (4 Dec, evening) holds the review workflow (FY27-29
ranking, `data/review_issues.csv`, `data/review_proposals.csv`, "Your actions" sheet,
recommendations), the workbook decision import (`import_review_decisions.py`,
`test_review_decisions.py`), the pilot decisions applied to `capacity_phases.csv`, the Davis
Road note fix and README / HANDOFF updates. Do not commit unprompted. 103 tests pass; outputs
are current (full regeneration 4 Dec evening; outputs/ is git-ignored).

**Read in this order:** this section, then "4 Dec 2026 session" below, then section 7
(constraints). Older context: "LATEST (3 Dec)" and section 4 (assumption register).

**Quick health check:**
```powershell
python -m unittest -q
python check_qed.py                  # Q3 2026 NSW+VIC: model 710 vs AEMO 709
python build_near_term_review.py     # rebuilds outputs/near_term_review/near_term_review_list.xlsx
```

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

**How the user wants to work (important):** the user found three files confusing. They read only
the workbook's **"Your actions"** sheet (or Claude's chat summary). Since 4 Dec (evening) they
record decisions **in the workbook** (yellow "Your decision" drop-down + "Your note"), or in chat.
They never edit the CSVs; Claude maintains them. Keep asks short, ranked, with a recommendation.
When the user says decisions are in: `python import_review_decisions.py` (or just run the builder,
which imports first), read the `decision` / `decision_note` columns, apply, set `applied_on`
(proposals) or close the issue, then regenerate. "agree with Claude" = apply
`claude_recommendation`; "keep model as is" = no change (still set `applied_on`); "other (see
note)" = follow the note; "defer" = leave open. 103 tests pass (8 new in `test_review_decisions.py`).
- `outputs/near_term_review/near_term_review_list.xlsx`: generated report, read only (outputs/ is
  git-ignored). Sheets: Your actions, Timing review, Proposals, Issues, Phases, Existing fleet, Notes.
- `data/review_proposals.csv`: agent findings per project (change, link, quote, date, Claude's
  recommendation, user's decision).
- `data/review_issues.csv`: Claude's and the user's to-do list (clean-ups, scheduled, watch items).
- `data/review_notes.csv`: per-project evidence summary and next check.

**Open items after the decisions, in priority:**
1. Claude's open issues (see `data/review_issues.csv`): I011 open the NSW portal amendment
   documents for Marsden Park (stage MW; two 144 MW buildings? MP1 5 -> 12.5 MW); I009 draft
   review notes for Apollo, SYD01 (Huntingwood), Project Duke; I010 recheck MEL01C in Jan 2027.
2. User's optional items: Laverton One first-tranche MW (else Claude backs it out at Infratil FY27
   results, May 2027; deferred A-08); Vantage MEL1 contact (deferred B-15); delete stale `outputs/near_term_review/review_notes.csv` (I003).
3. Scheduled: AEMO QED Q4 2026 (late Jan 2027) -> add to `QED_ACTUALS` in `check_qed.py`, refit
   `ramp_speed_schedule[0]` if needed, then run the quarterly review cycle (I004). Feb 2027 results
   season (NEXTDC, Macquarie Technology, Goodman) -> agent pass on affected projects (I005).
4. Optional: FY27 columns in `build_driver_analysis.py` (`YEARS = (2026, 2030, 2036)` hardcoded).

**Quarterly review cycle (agreed 4 Dec):** regenerate -> `build_near_term_review.py` -> agent
first pass on the top ~10 by FY27-29 exposure (Sonnet agents, research only, write proposals with
URL + verbatim quote + source date; Claude spot-checks quotes and adds a recommendation per row)
-> user decides in chat -> Claude applies and reruns. Lesson from the pilot: operators rarely
publish energisation dates; the agent's value is verification and surfacing judgement calls.

**User steers worth remembering:** FY27-FY29 are the priority years and should be defensible
against AEMO metering and Oxford; near term we aim to beat ESOO on timing, from FY30 stay
anchored to Oxford; do not tune QLD / SA / TAS to ESOO (TAS gap explained: ESOO used the
Aurora-Firmus contract ramp for Launceston, which has slipped); the existing-fleet fill pace is an
accepted method; say plainly when a lever is our own; never print the API key; the user often has
files open in Excel (never kill Excel; copy rather than move locked files).

## 4 Dec 2026 session (first part in commit 3af7028; review workflow uncommitted): TAS vs ESOO, near-term review list, three override fixes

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

## LATEST (3 Dec 2026, night; committed in 3af7028): calibrated to AEMO metering to Sep 2026; scenario levers from Oct 2026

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

## 00. Session 3 Dec 2026 (evening): FY27-FY29 gap to ESOO, directory clean-up (uncommitted)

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
| Low | 4.12 | 5.22 | 10.61 | 24.64 |
| Medium | 4.12 | 5.22 | 16.05 | 35.97 |
| High | 4.12 | 5.22 | 21.93 | 53.84 |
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

All scenario values are in `data/assumptions.json` (low / medium /
high). Sensitivities are one-at-a-time on medium, NEM TWh, from
`outputs/forecast_drivers.xlsx` (base FY26 4.97, FY30 14.14, FY36 35.08). Sensitivity figures in the table below are from before the later session's restructure (section 0); current ones are in the workbook.

| # | Assumption | Low / Medium / High | JSON key | Basis | Medium sensitivity (FY26 / FY30 / FY36) | Pinned by |
|---|---|---|---|---|---|---|
| A1 | Mature utilisation, existing capacity | 0.50 all | `utilization` | AEMO 'around 50%', Oxford 51/47/45%, Equinix vs NGER. Flat: metering pins it | | Metered FY25/26 |
| A1b | Mature utilisation, capacity from 1 Jul 2026 | 0.45 / 0.50 / 0.60 | `utilization_new`, `utilization_new_from` | Our deviation (Oxford holds it flat). High: AI training near-flat, pre-leased (EPRI 75% / 57%, NEXTDC 0.61-0.66). Low: oversupply, idle contracted (Oxford 45%, Ireland ~44%) | 45% / 60%: FY36 32.5 / 40.2 | |
| A2 | PUE = rated facility MW / IT MW (IT-load capacity only) | 1.35 all | `pue` | Planning documents: 1.21-1.45, median 1.39 (7 sites, RESEARCH_PLAN). Not a scenario driver. Old low 1.5 / high 1.25 ran against the scenarios | 1.25 / 1.45: FY36 33.9 / 36.3 | Metered FY25/26 |
| A3 | Ramp, older capacity (before cut-off, and undated Operating) | 8 yrs all | `ramp_up` | Refit with utilisation fixed at 0.50 under the monthly engine: FY25 4.12 / FY26 4.97 (metered 3.9 / 5.0) | 7 / 9 yrs: FY26 5.13 / 4.79 | Metered FY25/26 |
| A4 | Ramp, newer capacity (first loaded 1 Jul 2022 to 30 Jun 2026) | 6 yrs all | `ramp_up_new` | Oxford 2026 **median** 6 yrs (mean 7.1). Same in every scenario: in metering to Sep 2026 | see workbook | Metered (QED) |
| A4b | Ramp, future capacity (first loaded from 1 Jul 2026) | 7 / 6 / 5 yrs | `ramp_up_future`, `ramp_up_future_from` | Oxford median 6 yrs, ±20% by scenario | 5 / 7 yrs: FY30 17.35 / 15.13, FY36 36.30 / 34.91 | |
| A4c | Fill pace, metered period (capacity first loaded before 1 Jul 2026) | 2.2 from 1 Oct 2025, all | `ramp_speed_schedule[0]`, `ramp_speed_capacity_before` | Fitted to AEMO QED actual NSW+VIC load Q1 2025 - Q3 2026 (709 MW, model 710) | 2.4 / 2.0: FY26 5.26 / 5.18; FY30, FY36 unchanged | Metered (QED) |
| A4d | Fill pace from 1 Oct 2026 (same capacity) | 0.5 / 2.2 / 3.3 | `ramp_speed_schedule[1]` | Medium: observed pace continues. Low our own (AI fit-outs slow; Oxford 'slower utilisation growth'). High 1.5x (Oxford: existing ramps faster in AT) | 3.3 / 0.5: FY30 16.06 / 14.80; FY36 unchanged | |
| A7b | Construction timing (dated phases from 1 Oct 2026) | +12 / 0 / -6 months | `construction_shift_months`, `construction_shift_from` | Stand-in for Oxford's scenario allocation of whole projects and network-supplied start dates. 1.4 GW of phases dated in FY28 | -6 / +12 months: FY30 16.89 / 14.35; FY36 unchanged | |
| A5 | Newer-ramp cut-off date | 1 Jul 2022 (all) | `ramp_up_new_from` | Oxford 2025 Rapid AI convention | 2020: 5.20 / 15.15 / 35.91; 2025: 4.42 / 14.38 / 35.91 (pre-restructure) | Metered |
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
workbook move FY26 by more than 5%: metered data pins those (A1-A5, A4c), so changing one needs
a refit against the QED quarters (`python check_qed.py`: model NSW+VIC quarterly average MW vs
QED). Add each new QED quarter to `QED_ACTUALS` in that script when AEMO publishes it.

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
   is `outputs/forecast`; always pass one. For many variants, a small Python loop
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
   python renewmap_forecast.py $S --start-year 2025 --end-year 2036 --output-dir outputs/forecast_fy25_fy36 --project-months   # always pass --project-months, or project_month_forecast.csv goes stale
   python build_scenario_charts.py $S outputs/forecast_fy25_fy36 --output-dir outputs   # charts + ESOO comparison
   python build_driver_analysis.py $S                                                  # blocks, top projects, sensitivities (~10 s)
   python export_assumptions_workbook.py                                               # fails if the xlsx is open in Excel
   python check_qed.py                                                                 # fit to AEMO metered quarters
   python build_near_term_review.py                                                    # near-term review list; flags a stale project_month_forecast.csv
   ```
5. **Record it:** update `RESEARCH_PLAN.md` (the "FY36 calibration (3 Dec 2026, revised)"
   paragraph and the status table near the top), this file, and the `BASIS` text in
   `export_assumptions_workbook.py` if the reasoning for a value changes.

## 7. Constraints and user steers (check every change against these)

- **Metered fit (primary):** AEMO QED quarterly NSW+VIC actual load to Q3 2026 (table at the
  top of this file; rerun `python check_qed.py`); all scenarios identical through Sep 2026
  except up to 2 MW from capacity first loaded Jul-Sep 2026. Annual: FY25 4.12 vs metered 3.9 (2025 quarters fit; difference
  is mainly our larger QLD), FY26 5.22 vs ESOO 5.03 (QLD 0.28 vs 0.08). Moving A1-A5 or A4c
  breaks the fit unless refitted to QED. A1, A2 and A3 are flat across scenarios.
- **FY30:** the steer is "not below Oxford in any scenario". Now low 10.61 vs 10.51 (only just),
  medium 16.05 vs 15.45, high 21.93 vs 20.07.
- **FY36:** medium near, but above, Step Change 33.69 (now 36.80, +9.2%: accepted as the cost
  of matching FY30). Low and high were
  moved in step with medium to keep the ordering; the user has not set targets for them.
- **Ordering** low < medium < high in every year.
- **Structure:** prefer Oxford-consistent mechanisms (probability x rated MW x ramp x mature
  load; one start date and a ramp per project). Every lever must be defensible to the user's
  team; say plainly when a lever is our own invention.
- **Rejected, do not propose again:** Development spread; Development first load 5-6 years
  after DA approval; 12-year older / 4-year newer ramp refit.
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
