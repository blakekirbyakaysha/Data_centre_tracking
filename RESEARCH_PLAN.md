# Desktop research plan: data-centre input data

Prepared December 2026 from the forecast run on snapshot `20261125T051346119885Z`;
results below are updated to snapshot `20261202T223120917703Z` after the 4 Dec 2026 review
decisions. Current state and steers: `HANDOFF.md`; dated history: `SESSION_LOG.md`.

## Where we are against the benchmark

Benchmark: Oxford Economics, *Australia data centre energy demand, 2026 forecast
update* (AEMO 2026 FAU), Step Change, NEM.

| | Oxford Economics | Model (medium) |
|---|---|---|
| FY26 installed IT capacity | 1.4 GW | 1.61 GW IT-equivalent |
| FY26 rated (facility) capacity | 2.2 GW | 2.17 GW facility-equivalent |
| FY26 average demand | ~0.58 GW | 0.56 GW (0.84 before item 2) |
| FY26 consumption | 5.0 TWh | 5.2 TWh (5.0 before the QED calibration; 4.9 before the monthly engine; 7.4 before item 2) |
| FY30 consumption | 15.5 TWh | 16.2 TWh (16.1 before the 4 Dec review decisions; 15.2 before the QED calibration; 15.5 before the undated-Construction dating; 14.1 after the monthly engine, before the medium re-grade; 15.1 before the monthly engine; 17.3 before the 3 Dec Construction audit; 22.4 before item 2; 37.9 before items 4-6, maturity weighting and timing spread) |
| FY36 consumption | 33.7 TWh | 36.0 TWh (35.9 before the 4 Dec review decisions; 36.8 before the undated-Construction dating; 35.1 before the medium re-grade; 35.9 before the monthly engine; 46.4 before the 3 Dec Construction audit and pipeline recalibration; 59.9 before the first FY36 calibration; 100.1 before item 2; 202.8 before items 4-6) |

Installed capacity matches, and since item 2 (mature utilisation 0.75 -> 0.50,
medium) so do FY26 and FY30. The FY36 gap comes from the pipeline (items 4 to 6).

Items are in priority order. If time is limited, do items 1, 2 and 4 first.

## Status and next steps (handover, 3 Dec 2026)

**Done:** items 1, 3, 4, 5, 6 and 2. Item 2 changed
mature `utilization` to low 0.45 / medium 0.50 / high 0.60. Results as at
3 Dec 2026, after the Construction audit and pipeline recalibration (snapshot
20261202T223120917703Z; metered FY25 3.9 TWh, medium 4.0):

| TWh | FY26 | FY27 | FY28 | FY30 | FY36 |
|---|---|---|---|---|---|
| low | 5.2 | 7.1 | 7.7 | 10.7 | 24.7 |
| medium | 5.2 | 7.5 | 10.2 | 16.2 | 36.0 |
| high | 5.2 | 8.2 | 12.6 | 22.2 | 53.8 |
| Oxford Slower Growth | 5.0 | 6.4 | 7.9 | 10.5 | 15.1 |
| Oxford Step Change | 5.0 | 7.7 | 10.1 | 15.5 | 33.7 |
| Oxford Accelerated Transition | 5.0 | 8.8 | 12.3 | 20.1 | 52.5 |

(Updated 4 Dec 2026 after the review decisions (Marsden Park, MEL2 re-timed); 3 Dec night figures were low 7.8 / 10.6, medium 10.1 / 16.1, high 8.1 / 12.4 / 21.9 for the changed cells. Before the QED calibration below: low 4.8 / 11.5 /
24.8, medium 5.0 / 15.2 / 36.0, high 5.2 / 20.6 / 53.8 for FY26 / FY30 / FY36. Before the
monthly engine and scenario restructure: low 4.3 / 12.0 / 27.0, medium 4.9 / 15.1 / 35.9,
high 6.3 / 20.1 / 55.2.)

**Calibration to AEMO metered quarters and scenario levers (3 Dec 2026, night).**
- *Evidence:* AEMO Quarterly Energy Dynamics, actual average data centre load, NSW / VIC:
  Q1 2026 398 / 187 MW, Q2 451 / 204, Q3 (Jul-Sep) 484 / 225; NSW+VIC +47% year on year to
  Q3 2026. AEMO's ESOO explainer shows monthly metering to June 2026 (about 700 MW, NEM);
  Oxford had data to March 2026 and estimated the last quarter of FY26 (report footnote 40).
  NEXTDC FY26: billing utilisation 175 MW (+58%). CDC (Infratil HY27): 350 MW ICT
  generating revenue at 30 Sep 2026, +90 MW in six months.
- *Finding:* the model tracked the metering to Q3 2025 and then fell behind (Q3 2026 613 vs
  709 MW). FY26 matched only because the model was high in H1 and low in H2. A ramp length
  or utilisation change cannot fit the shape; an acceleration of the existing fleet's fill
  from Q4 2025 can.
- *Applied:* fill pace 2.2 from 1 Oct 2025 on capacity first loaded before 1 Jul 2026, the
  same in all scenarios (`ramp_speed_schedule`); newer ramp 6 years in all scenarios.
  `check_qed.py` reports the fit (Q3 2026 710 vs 709 MW).
- *Scenarios from 1 Oct 2026:* fill pace 0.5 / 2.2 / 3.3; dated Construction phases +12 / 0
  / -6 months (`construction_shift_months`); future ramp 7 / 6 / 5 years.
- *FY27 spread (ours 1.06, ESOO 2.38):* Oxford's FY27 is a full year of forecast from March
  2026 data, and half of it is the top-down Economic Approach (GVA by scenario, AI adoption,
  logistic intensity with midpoint 2027 / 2029, Asia-Pacific servicing), not tied to
  energised capacity. Its Project Approach also includes or excludes whole projects by
  scenario. Slower Growth's 6.39 TWh equals the actual Jul-Sep 2026 run rate (729 MW) held
  flat. From FY28 our spread matches ESOO's (4.7 vs 4.4).

**Monthly engine and scenario restructure (3 Dec 2026, later session).**
- *Monthly time step* (the forecast feeds a 3-year medium-term model). Demand is
  calculated by calendar month from each start date. A `ramp_up` entry is the
  average share over an operating year, as in Oxford's annual model, so a linear
  N-year ramp is `(t + 0.5) / N` monthly. An "end of operating year" reading was
  tried first: it made every ramp about half a year slower than the annual model
  and medium FY26 fell to 4.2 TWh, so it was dropped. The old annual engine also
  counted ramp years from 1 July rather than the start month, which ran
  mid-year openings about half a year fast. Removing that is the main reason
  medium FY30 fell from 15.1 to 14.1.
- *Existing-fleet inputs held flat* (FY26 is metered: ESOO has 5.03 in all three
  scenarios, ours was 4.3 / 4.9 / 6.3). PUE 1.35, existing utilisation 0.50 and
  the older ramp are now the same in every scenario. The older ramp was refitted
  with utilisation fixed at 0.50: 8 years gives FY25 4.12 (metered 3.9) and FY26
  4.97 (5.0); 9 years gives 3.93 / 4.79. FY26 was weighted as the latest actual.
- *PUE evidence* (rated facility MW / IT MW, planning documents): Marsden Park
  720/504 = 1.43; IREN Bundey 800/550 = 1.45 (halls don't reconcile; caution);
  Wetherill Park 238/170 = 1.40 (portal description, ambiguous); CDC Kemps
  Creek 1,400/1,008 = 1.39 (news, indicative); Davis Road 180/132 = 1.36;
  AirTrunk SYD3 400/330 = 1.21; Glendenning Rd 235/193.6 = 1.21 (news summary of
  the EIS). Median 1.39, range 1.21-1.45. Annual design PUE commitments (NABERS
  5-star) 1.26-1.35 are a lower bound. The NEXTDC S4 EIS Appendix II (Aurecon
  maximum demand table) probably has another pair but was too large to fetch.
- *Utilisation varies only for new capacity* (`utilization_new`, from 1 Jul 2026,
  i.e. not yet metered): low 0.45 / medium 0.50 / high 0.60. This is our own
  deviation; Oxford holds mature load constant. Reasoning: mature draw ÷ rated
  depends on vacancy, how hard tenants run leased capacity, and rated headroom.
  AI training runs near-flat and is pre-leased in a tight market (EPRI US
  hyperscale 75%, colocation 57%; NEXTDC facility draw ÷ billed 0.61-0.66), which
  supports 0.60 for high. Oversupply, contracted-but-idle capacity and
  inference/enterprise loads support 0.45 for low (Oxford's lowest type, Ireland
  national about 0.44).
- *DA double count fixed.* For Development projects with DA dates, the DA floor
  (approval or submission + 1.5, plus 2 build) now applies after the maturity
  delay as a floor, not before it as a new base. 17 "progressing" projects
  (e.g. Redbank, lodged Nov 2026) move from about May 2031 to Dec 2030.
- *Policy risk on DAs not yet lodged.* Government intervention is most likely to
  hit proposals not yet lodged (user, 3 Dec). The `early` rating (DA Not
  Submitted, plus manual equivalents such as CDC Kemps Creek) carries it through
  `maturity_delay_years.early`: low 3 (tighter approval regime), medium 2, high 1
  (fast-tracking). `early` probability stays 0.03 / 0.054 / 0.09. DAs under
  assessment are left alone.
- *High recalibrated to FY30 Accelerated Transition:* Development first load 2
  years after the snapshot (was 3) plus the early delay above: FY30 20.69 (target
  at least 20.07).
- *Marsden Park:* the uplift to 743.5 MW IT is CDC's separate "Stage 2" SSD,
  pre-lodgement and in community engagement (user, 3 Dec). It is now a planned
  phase with its own `early` rating (new optional `maturity` column in
  `capacity_phases.csv`). 239.5 MW IT at the site's approved ratio 1.43 = 342 MW
  facility; project total 1,072 MW facility. Its probability falls from 0.18
  (it had taken the project's approved rating) to 0.054.
- *Medium re-grade (applied, user approved).* After the monthly engine medium FY30
  was 14.14. Oxford: existing sites and likely expansions are 57% of raw Project
  Approach growth to FY30, so prospective projects about 43%; ours gave Development
  4%, because we delay dates (timing + maturity delay) and also cut probability,
  whereas Oxford uses NSP start dates and puts doubt in probability. Applied to
  medium: Development first load 2 years (DA-approved project + 2-year build, as in
  the build default and the Construction audit's 2-3 years); delays unchanged
  (assessment +1 = remaining approval; not lodged +2 = lodge and approve);
  probabilities advanced 0.28 (Oxford's median progression probability), progressing
  0.10, early 0.04 (Oxford: very early projects most likely withdrawn). Result FY30
  15.47, FY36 36.80. Rejected: no delay for DAs in assessment (undated ones would
  first draw load in Dec 2028, before approval and a build could finish); newer ramp
  5 years (FY26 5.24, breaks the metered fit); undated Construction at 0 years;
  Construction probability 1.0. Context for internal use: ESOO is a 50/50 blend of
  the Project Approach and an Economic Approach, adopted because the pipeline may
  overstate demand; this model is project-only.

**FY36 calibration (3 Dec 2026, revised).** Steer: medium FY36 near, but above,
Oxford's Step Change (33.7). The first attempt (36.9 TWh) used a 6-year
`development_spread`, which is not in Oxford's method and was removed. A second
idea, delaying Development first load to 5-6 years after DA approval, was
rejected as not credible. What was done instead:

- **Construction audit.** Eight large Construction campuses had no stage data,
  so their whole capacity counted as under construction at 0.95. Desktop
  research (3 Dec) found none fully under construction. New rows in
  `data/capacity_phases.csv`: AirTrunk MEL2 118 under construction + 236
  planned; STACK MEL02 126 + 126; AWS Ferris Road 80 + 80; Lanceley Place 90
  under construction (first hall Q2 2028); Southgate Launceston 42 + 42 + 20
  planned; AWS Kinloch Court (200), AWS 171 Leakes Rd (120) and Davis Road (55
  in 2029 + 77 in 2031) all planned (no evidence of works). NEXTDC S4 stages 2-4
  and M3 Stages 6-7 moved from under construction to planned. Stage MW splits
  for MEL2, MEL02 and Ferris Road are by building count (estimates). Planned
  stages take the project's Development maturity probability, as Laverton Two,
  SYD3 stage 3 and Marsden Park stage 3 already did.
- **Development timing** brought one year earlier in every scenario (medium:
  DA-approved first load 3 years after the snapshot, then 0 / 1 / 2 / 3 years'
  maturity delay; low 4, high 3). Three years matches what the audit found: the
  campuses under way take about 2-3 years from construction start to first hall.
- **Development probabilities x0.6** in every scenario (medium 0.18 / 0.108 /
  0.054 / 0.012; low 0.15 / 0.072 / 0.03 / 0; high 0.30 / 0.18 / 0.09 / 0.018).
  Justification: Oxford's 28% is a median by project count. Its Step Change
  totals imply only about 5.8 GW of new rated capacity at full load by FY36
  (rough arithmetic: 33.7 TWh = 3.85 GW average, less about 1.05 GW from the
  existing fleet, at about 48% mature load), against 4.4 GW Renewmap had as
  under construction before the audit. Weighted by MW, Oxford's pipeline
  realisation by FY36 is low; our capacity-weighted Development probability is
  now about 8%.
- **Ramp unchanged** (older / newer 10 / 6 in medium), relabelled as Oxford's
  **median** (6 years), not the mean (7.1). The mean would lower medium FY30 to
  about 13.8.

Result, TWh, FY25 / FY26 / FY30 / FY36: low 3.5 / 4.3 / 12.0 / 27.0, medium
4.0 / 4.9 / 15.1 / 35.9 (6.6% above Step Change), high 5.1 / 6.3 / 20.1 / 55.2
(5% above Accelerated Transition). **Medium FY30 is now 2% below Oxford
(15.13 vs 15.5)**, a deliberate choice: the audit shows the construction
pipeline is slower than previously modelled. Low and high FY30 stay above
Slower Growth and Accelerated Transition. Low and high were changed in step
with medium to keep the ordering; they were not part of the steer.

Open from the audit: the NSW portal gives Davis Road 180 MW power consumption
against the 132 MW IT override; Southgate Stirling North (SA, 1500 MW): the
user confirms (3 Dec) the Firmus/CDC partnership is not going ahead but the
site appears to remain in development, chance unclear; already modelled as
Development, "early" (0.054), so unchanged. Southgate Launceston is not
affected. Marsden Park stage 2 (MP2 + MP5) is
kept under construction (plausible from Infratil's NSW figure, unconfirmed).

**Next, in priority order:**
1. **FY36 pipeline volume: calibrated 3 Dec 2026 (medium 66.6 -> 50.9 TWh vs
   Oxford Step Change 33.7, Accelerated Transition 52.5).** Medium
   `maturity_probability` is now 0.50 / 0.30 / 0.15 / 0.03 (was 0.75 / 0.50 /
   0.25 / 0.05) and `project_probability` 0.5; low is unchanged (same set).
   Basis: Oxford's weighting (section "Probabilistic project weighting"): median
   completion probability 28%, over a third of connection requests withdrawn in
   12 months. Oxford uses AEMO's connection request database, *including
   Proposed*, not a committed/anticipated list; it is unpublished. Findings:
   - FY30 is insensitive to pipeline probability (13.8-14.4 TWh for any value).
   - Our capacity-weighted Development probability fell 0.37 -> 0.22 (Oxford
     median 28%, not strictly comparable). Applying 28% flat gives 55 TWh.
   - **Step Change cannot be reached through probability.** With Development at
     zero, FY36 is still 25.8 TWh (Operating 10.7 + Construction 14.8, about
     4 GW at 0.95, mostly fully ramped). Oxford also allocates projects to
     scenarios by pipeline stage, which we cannot read from the PDF text.
   - Same floor limits low: probabilities of .20/.10/.05/0 only reach 25.4 TWh,
     so low (32.7, ~Step Change) was left as is. Its spread from medium comes from
     utilisation 0.45 vs 0.50 and a 10-year vs 8-year ramp.
   - **High recalibrated (3 Dec 2026):** FY30 41.5 -> 20.3 (Oxford Accelerated
     20.1), FY36 171.1 -> 89.2 (Oxford 52.5; kept as an upside case). Changes:
     maturity 0.70 / 0.45 / 0.25 / 0.05 (was 1.0 / 0.85 / 0.6 / 0.2), ramp 6
     years (Oxford Accelerated mean is about 5.7: Step Change 7.1 x 0.8; was 5),
     Development timing 3 years (was 2), even 25% spread (was 40/30/20/10) and
     early / stalled delays of 1 / 2 years (as medium). Probability cuts alone
     left FY30 at 31 TWh: most of the excess was timing. With Development at
     zero, high FY30 is still 19.4, so FY30 is now set by built and
     under-construction capacity.
   - **Construction weighting: no change.** Probability 0.95 -> 0.75 only removes
     3.3 TWh at FY36 and 1.1 at FY30, and FY30 is already below Oxford
     (14.2 vs 15.5). Moving Construction timing from 1 to 2 years cuts FY30 to
     12.9. Oxford gives no construction-stage probability in text (the
     distribution is a chart), so there is no evidence to cut it.
   - **Ramp:** now Oxford's 2026 ramps (item 2): plain 9 / 7 / 6 years.
2. **Ramp by segment: feature built, defaults revised 3 Dec 2026.** `segment`
   override column (hyperscale / colocation / enterprise), defaulted from the
   operator name via `segment_by_operator`, with per-scenario
   `ramp_up_by_segment` (README, "Market segments and ramp-up"). Projects with no
   segment keep `ramp_up`. **Defaults after review of Oxford's 2025 and 2026
   reports:**
   - Oxford 2025 (Fig. 29, from NSP data) ramp years, mean / median:
     hyperscaler 14 / 15, co-locator 11 / 15, edge-telco-enterprise 10 / 10,
     total 12 / 15 (min 5, max 20). Oxford 2026: total min 5, median 6, mean
     7.1, max 15, no segment split. The 2026 ramps supersede 2025 (about 40%
     shorter), and the 2025 hyperscaler-slowest ordering has no 2026 support.
   - AI points the other way: the 2025 report says rapid AI uptake could
     "compress ramp-up periods", and its Rapid AI sensitivity assumed a
     5-year ramp for projects completed since 2022 and committed projects,
     lifting FY30 from 12.0 to 16.2 TWh. Oxford's 2026 central FY30 (15.5)
     sits near that, i.e. faster ramps are now built into the central case.
   - My first calibration made hyperscale slowest (10 / 7 / 5 years) from the
     2025 ordering and an NGER fit. **Withdrawn:** NGER is FY25 (pre-AI) and
     four operators, and the 2026 evidence does not support the split.
   - **The "AWS paper" figures (hyperscale 15, colocation 9, enterprise 5) that
     earlier versions of this plan quoted have no source.** No such paper is in
     the repo or `temp_docs`; 15 equals the 2025 hyperscaler *median*, the other
     two match nothing in either report. Do not use them.
   - **Applied:** plain `ramp_up` of 9 / 7 / 6 years (low / medium / high; 2026
     mean 7.1 x 1.2 / 1.0 / 0.8), no segment difference in low and medium; high
     gives hyperscale 5 years (AI). Result (TWh, FY26 / FY30 / FY36): low
     4.5 / 11.3 / 36.4, medium 5.2 / 16.1 / 56.1, high 6.5 / 23.4 / 92.8.
     FY30 is above Oxford in every scenario (10.5 / 15.5 / 20.1), as the Dec
     2026 pipeline is more current than Oxford's.
   - **Audit of AirTrunk and CDC phases (3 Dec 2026): the NGER overshoot is
     not mainly a phase-data error.** FY25 modelled vs NGER is NEXTDC 1.29x,
     AirTrunk 1.57x (143.9 vs 91.5 MW), CDC 1.47x (80.5 vs 54.8), Equinix 0.97x.
     - *Mechanics fine:* AirTrunk's 143.9 MW reproduces by hand from the
       phases (SYD1 72.3, MEL1 49.7, SYD2 21.9). Phase totals equal the recorded
       MW for every AirTrunk and CDC project; no `phases_exceed_capacity`. No
       double count: "AWS Syd2" is a separate AirTrunk-owned site 28 km from
       SYD2 and adds 0 MW in FY25.
     - *Dates match their sources.* The least certain inputs are MW splits
       (SYD1 buildings 3-4, MEL1 phases 2-3, SYD2 shells A/B) and the Apr 2019
       dates (AirTrunk timeline, DCD "completed in FY19"). Stress test (FY25
       AirTrunk MW): dating SYD1 3-4 and MEL1 2-3 two years later than sourced
       gives 109; shifting 20 MW of splits later gives 127; both 103. Even that
       leaves it above 91.5. CDC's FY25 MW is mostly Renewmap-sourced mature
       halls (Eastern Creek 1-4, Hume 1, Fyshwick, Hume 2); its phases (BE1,
       BK2, EC5/6, MP1) open after FY25 and add nothing.
     - *Basis, unresolved:* AirTrunk quotes IT MW and its SYD3 figures (400
       facility / 330 IT) imply PUE about 1.2 against the model's 1.35, worth
       about -16 MW on AirTrunk. CDC's "built MW" includes redundancy and losses
       (Infratil), but Infratil switched to leasable ICT MW in Jun 2026, so
       regional MW (NSW 220, ACT 120, VIC 130 at Sep 2026) are not like-for-like
       with our built MW; the size of any CDC basis effect cannot be settled
       from the documents in hand.
     - *Main finding: ramp, by vintage.* Metered NEM consumption was 3.9 TWh in
       FY25 and 5.0 in FY26 (Oxford 2026; AEMO metering, +28%). A uniform
       7-year ramp gives 4.46 / 5.16 TWh (+14% / +3%); a uniform 10-year ramp
       3.68 / 4.33 (-6% / -13%). No single ramp fits both, but a slower ramp for
       older capacity and a faster one for newly commissioned capacity does
       (scratch experiment, not in the model; medium; error vs FY25 3.9 / FY26
       5.0 TWh, then FY30 / FY36 TWh, then AirTrunk and CDC vs NGER):

       | older ramp / newer ramp, cut-off | FY25 | FY26 | FY30 | FY36 | AirT | CDC |
       |---|---|---|---|---|---|---|
       | uniform 7 (current) | +14% | +3% | 16.1 | 56.1 | 1.57 | 1.47 |
       | 10 / 6, from Jul 2022 | +3% | -1% | 17.8 | 59.9 | 1.27 | 1.35 |
       | 12 / 5, from Jul 2022 | 0% | -1% | 20.0 | 63.2 | 1.18 | 1.34 |
       | 9 / 6, from Jul 2025 | 0% | -6% | 17.3 | 59.9 | 1.25 | 1.24 |

       The Jul 2022 cut-off follows Oxford's own 2025 Rapid AI convention
       (projects completed from 2022 ramp faster). It fits the two metered
       points, but two parameters fit to two points is not validation, and FY26
       is partly an estimate. FY30 rises to 17-20 TWh (Oxford 15.5).
     - **Built 3 Dec 2026: ramp by vintage** (`ramp_up_new`, `ramp_up_new_from`;
       README "Ramp by vintage"). Applied, ramp years older / newer from
       1 Jul 2022: low 12 / 7, medium 10 / 6, high 8 / 5 (newer = Oxford 2026
       median 6 x 1.2 / 1.0 / 0.8, not the mean 7.1; older fitted to FY25 and FY26 metered). No
       segment ramps are set (the high hyperscale 5-year override was removed:
       redundant, and it sped up old hyperscale capacity). Results, TWh, FY25 /
       FY26 / FY30 / FY36: low 3.5 / 4.3 / 13.1 / 41.6, medium 4.0 / 4.9 / 17.8 /
       59.9, high 5.1 / 6.3 / 24.0 / 97.1. Medium FY25 +3% and FY26 -1% against
       metered; FY30 above Oxford in all three (10.5 / 15.5 / 20.1). NGER FY25
       (medium): NEXTDC 1.17x, AirTrunk 1.27x, CDC 1.35x, Equinix 0.84x.
3. **Open data items:** the EC5/EC6 and
   HU4/HU5 splits (item 1); AirTrunk and CDC phases are audited (item 2, no
   major data error found; remaining questions are MW basis and PUE); PAC1 Leakes Road (no MW); CDC Brooklyn mapping (item 7); remaining gaps in
   operating sites (item 8).
4. **Housekeeping: done 3 Dec 2026.** `it_load_fraction` removed from
   `assumptions.json` (it was never read). `DEFAULT_ASSUMPTIONS` in
   `renewmap_forecast.py` is now documented as a test fixture only, and a
   missing assumptions file raises an error instead of being recreated from it.

**Working notes:**
- Rerun with `python renewmap_forecast.py data/renewmap/snapshots/20261125T051346119885Z.json --start-year 2026 --end-year 2036`,
  then compare `annual_totals.csv` and `installed_capacity.csv`, which are
  regenerated outputs and gitignored.
- To test assumptions without touching repo outputs, add
  `--assumptions <copy.json> --output-dir <scratch dir>`.
- Running with `--start-year 2025` gives FY25 values for comparison with NGER.
- Run the tests with `python -m unittest -q`.
- Source PDFs (NEXTDC FY26, Infratil HY27) are in `temp_docs/` (gitignored).

## How to record findings

- **Build phases** go in `data/capacity_phases.csv`, one row per phase:
  `project_id, project_name, phase, capacity_mw, first_operation_date, status,
  confidence, source, notes`.
  - `status` is `built`, `under construction` or `planned`. Built phases need a
    date. Undated phases are timed like Construction or Development projects.
  - Phase MW must be in the project's load basis (IT or facility). Any recorded
    MW not covered by phases is added automatically as a planned remainder.
  - If the source gives only a financial year, use 1 January of that FY.
- **Dates, MW, load basis and network** go in `data/manual_overrides.csv`. Dates
  may be `YYYY-MM-DD` or `D/MM/YYYY`.
- Rerun after each batch:
  `python renewmap_forecast.py data/renewmap/snapshots/<latest>.json --start-year 2026 --end-year 2036`
  and compare against `installed_capacity.csv` and `annual_totals.csv`.

---

## FY26: calibrating against Oxford

### 1. CDC operating campuses

**Why:** about 140 MW of FY26 demand. These sites hold 237 of the 289 MW of
operating capacity with no recorded IT or facility basis, and are now the largest
FY26 contributors without phases.

| Project | project_id | Modelled MW | Basis | Date used |
|---|---|---|---|---|
| CDC Fyshwick Campus One | 6dea79b7-a0e8-4572-8295-80904e5112d9 | 45 | Unclassified | 2015-07 |
| CDC Eastern Creek 3 | 58f9b0f3-3ea1-47d9-b7d4-834398f0e81b | 42 | IT load | 2020-12 |
| CDC Eastern Creek 4 | e7cf1648-547a-4e1f-a9b2-20d62e021133 | 78 | Unclassified | 2022-12 |
| CDC Hume Campus One | 785cf4d5-7e74-46ba-9a90-586c950e26b3 | 21 | Unclassified | 2008-07 |
| CDC Hume Campus Two (HU4, HU5) | c963b06a-dc4f-4244-a648-cc3532a550f8 | 51 | Unclassified | 2020-12 |
| CDC Hume Campus Two (H6) | e203dbdf-2a01-4941-a255-5055bb654738 | 20 | Unclassified | 2027-07 (proxy for under construction) |
| CDC Hume Campus Three | e74d4f43-440f-4711-9734-197bb2d9e6b4 | none | | |
| CDC Eastern Creek 1 | 6d9ed0ff-d6d6-43d9-ab99-f9e512cf40a7 | 7 | | |
| CDC Eastern Creek 2 | 2e381768-2a43-4567-b12b-a9538729da35 | 13 | | |

- [x] **Consistency check first.** Infratil reports CDC built operating capacity
  of Canberra 156 MW and Sydney 133 MW at Dec 2025 (Sep 2025: 117 and 123). Add
  up our operating CDC records per region and compare.
  *Done Dec 2026:* Canberra = Hume One 21 + Fyshwick 45 + Hume Two 51 + BE1 39.
  Sydney Sep 2025 = EC1 7 + EC2 20 + EC3 42 + EC4 54 (EC2 and EC4 corrected via
  DCD); +10 to Dec 2025 is Marsden Park MP1. Sydney reached 237 MW by Mar 2026
  (EC5 + EC6, about 104 MW). Infratil "built" MW includes redundancy and losses;
  from Jun 2026 it reports leasable ICT MW (about 0.64x built). All CDC
  operating sites are now tagged facility load.
- [x] For each building, find the go-live date (month and year), MW, and whether
  the MW is IT or facility load. *Done:* phases added for Fyshwick (FY1/FY2), Hume
  Two (HU4/HU5, even split), BE1, EC5, EC6 and MP1. HU2/HU3 dates not found.
- [x] Check whether Eastern Creek 5 (2025) and 6 (2026), listed as operational by
  Baxtel, are in Renewmap. *Done:* yes, as Construction; both live about Apr 2026.
- [x] Check whether Hume Campus Two and H6 double count. *Done:* no. HU6 is a
  separate building, built about May 2026. Hume Campus Three is a proposed site.
- [ ] Open: EC5/EC6 and HU4/HU5 MW splits are even splits (low confidence).

**Sources:** Infratil results, investor-day packs and CDC valuation releases
(ASX: IFT); ACT planning and NSW development applications; Baxtel; DCD.
Baxtel dates EC3 to 2021 and EC4 to 2022.

**Record:** phases file, plus `capacity_basis` in overrides.

### 2. How hard mature capacity actually runs

**Why:** with installed capacity matched, the remaining FY26 gap is about
280 MW. It would close if mature utilisation were about 0.5 instead of 0.75
(medium). This item provides sourced evidence before that assumption changes.

- [x] **NEXTDC FY26 results:** contracted MW and billing MW against built MW, by
  state. Billing ÷ built is a direct utilisation ratio.
  https://announcements.asx.com.au/asxpdf/20260827/pdf/073c08w3kby6d5.pdf
  *Done Dec 2026:* built / contracted MW by state is below. **Billing is given
  only as a group total (175 MW, including international), not by state.**
  Definitions (p16, p18): built = "designed power capacity of the data halls
  fitted out" (IT power); contracted "includes whitespace and rack power
  commitments with deferred start dates or ramp up periods"; billing = "sold
  capacity for which revenue is currently being recognised".
- [x] **Infratil and CDC:** leasable against built capacity (Victoria: 130 of
  181 MW, Sep 2026), and contracted against operating capacity, by region.
  *Done:* see table. Regional figures exist only for operating and under
  construction MW (leasable basis), not revenue-generating MW.
- [x] **Oxford report methodology:** utilisation assumptions by facility age,
  type or operator, and how the 580 MW utilised figure was derived. *Done:*
  580 MW is FY26 metered average facility draw (IT + non-IT), about 27% of
  2.2 GW rated. Mature load ÷ rated is assumed by facility type (51/47/45%),
  with a project-by-project ramp of 5 to 15 years. No age or operator split.
- [x] Any operator disclosure of average load against capacity (sustainability
  reports, NABERS ratings, NGER data centre electricity use). *Done:* NEXTDC
  ESG report and NGER corporate totals (below). NABERS ratings found give no
  energy or IT load. AirTrunk's sustainability report is group-wide (incl.
  Asia), so the NGER figure is used for Australia.

*Evidence (Dec 2026).* S = sourced, I = inference (arithmetic shown).
"Rated" = connection-agreement maximum demand (facility). Billing and
contracted MW are what customers pay for, an **upper bound** on actual draw.
Leasable MW is **not** built MW (Infratil: about 0.64x built). Built MW at
NEXTDC is IT; at CDC (to Mar 2026) it includes redundancy and losses.

| Source | Metric | Value | Basis | Date | URL |
|---|---|---|---|---|---|
| AEMO 2026 ESOO pp35-36 | Fleet demand ÷ max connection capacity | 27% (S), load factor ~90% | Actual draw ÷ rated (facility) | Q1 2026 | [ESOO](https://www.aemo.com.au/-/media/files/electricity/nem/planning_and_forecasting/nem_esoo/2026/2026-electricity-statement-of-opportunities.pdf) |
| AEMO 2026 ESOO | Mature fleet utilisation | 45-51% by type; "around 50%" (S) | Assumption, avg ÷ connection capacity; 5-10 yr maturity | 2026 | as above; [DC overview](https://www.aemo.com.au/-/media/files/electricity/nem/planning_and_forecasting/nem_esoo/2026/2026-esoo-data-centre-forecasting-overview.pdf) |
| Oxford Economics for AEMO s1.2 | FY26 utilised capacity | ~580 MW (S) = 26% of 2.2 GW rated, 41% of 1.4 GW IT (I) | Actual avg draw, IT + facility | FY26 | [Oxford 2026](https://www.oxfordeconomics.com/wp-content/uploads/2026/08/OEA-AEMO-Data-Centre-Report.pdf) |
| Oxford Economics s3.2.2 | Mature load realisation (avg ÷ rated) | Hyperscale 51%, colocation 47%, edge/enterprise 45% (S) | Assumption from AEMO peak vs consumption data and IEA | 2026 | as above |
| Oxford Economics s3.2.2 | Ramp to maturity | min 5, median 6, mean 7.1, max 15 yr (Step Change) (S) | Project-by-project from NSP data | 2026 | as above |
| NEXTDC FY26 p18 | Built / contracted MW | NSW/ACT 119 / 364; VIC 135 / 352; Rest of Aus 24 / 14; Intl 10 / 10; total 288 / 740 (S) | IT; contracted incl. deferred starts | 30 Jun 2026 | [NEXTDC FY26](https://announcements.asx.com.au/asxpdf/20260827/pdf/073c08w3kby6d5.pdf) |
| NEXTDC FY26 p5, p16 | Billing ÷ built | FY25 110.9/208 = 0.53; FY26 175/288 = 0.61 (I). FY21-FY24 ~0.69, 0.64, 0.59, 0.53 (I, from chart % labels) | Billed IT ÷ built IT; not draw | FY21-FY26 | as above |
| NEXTDC FY25 ESG p32-33 | Electricity used | FY25 525,291 MWh (60.0 MW avg); FY24 476,571 (54.4 MW) (S/I); PUE 1.44, 1.42 | Actual facility draw | FY24-FY25 | [NEXTDC ESG FY25](https://nextdc.com/hubfs/ASX%20Announcements/FY25%20Environmental%2c%20Social%20and%20Governance%20Report.pdf) |
| NEXTDC (I) | Draw ÷ capacity, FY25 | Facility draw ÷ avg billing 60.0/98.5 = 0.61; ÷ avg built 0.32. IT draw (÷PUE) ÷ billing 0.42 (FY24: 0.66, 0.36, 0.47) | Actual ÷ billed / built (year-average of 30 Jun values) | FY24-FY25 | as above |
| NGER (CER) | Net energy, FY25 | NEXTDC 547,541 MWh (62.5 MW); AirTrunk Aus 801,852 (91.5 MW); CDC 480,312 (54.8 MW); Equinix Aus 432,599 (49.4 MW) (S; MWh = GJ ÷ 3.6, I) | Actual facility energy, corporate group | FY25 | [CER 2024-25](https://cer.gov.au/document/greenhouse-and-energy-information-registered-corporation-2024-25-0) |
| Infratil HY27 | CDC generating revenue ÷ operating | 350/550 = 0.64 (I) | Billed ICT ÷ leasable ICT (incl. NZ 80) | 30 Sep 2026 | Infratil HY27 results, ASX 18 Nov 2026 |
| Infratil HY27 | CDC operating (leasable) by region | NSW 220, ACT 120, VIC 130, NZ 80 (S, rounded to 10) | Leasable ICT | 30 Sep 2026 | as above |
| Infratil FY26 | CDC generating revenue ÷ operating | 220/671 = 0.33 (I) | Billed ICT ÷ built (incl. redundancy) | 31 Mar 2026 | Infratil FY26 results |
| IEA *Key Questions on Energy and AI* (citing EPRI) | Annual capacity factor | Hyperscale 75%, colocation 57% (S) | Avg ÷ grid-connected capacity (US) | 2026 | [IEA](https://iea.blob.core.windows.net/assets/3179f7f8-01f6-4dd6-bffa-c9f7b73f1dc9/KeyQuestionsonEnergyandAI.pdf) |
| Ireland CSO / EirGrid | National ratio | 7,663 GWh (S) = 875 MW avg ÷ ~2 GW contracted = ~44% (I, upper bound) | Actual ÷ contracted | 2025 | [Irish Times](https://www.irishtimes.com/business/2026/07/07/data-centres-account-for-almost-one-quarter-of-irish-electricity-usage-in-2025/), [EirGrid](https://www.eirgrid.ie/sites/default/files/publications/Data-Centre-Constrained-Area-Overview-May-2026.pdf) |
| UKPN half-hourly (Computer Weekly) | Import ÷ booked capacity | All 96 sites ~20%; EHV (hyperscale/AI) 12%; LV 18% (S) | Actual ÷ booked; young, ramping sites | 2023-Apr 2026 | [Computer Weekly](https://computerweekly.com/news/366642960/Data-dive-Power-grid-data-shows-birth-of-AI-in-UK-datacentres) |

**Model cross-check (I).** A run from FY25 at current medium settings gives
operator demand well above NGER FY25: NEXTDC 113.7 vs 62.5 MW (1.8x), AirTrunk
193.3 vs 91.5 (2.1x), CDC 110.0 vs 54.8 (2.0x), Equinix 69.1 vs 49.4 (1.4x).
At utilisation 0.50 the ratios are 1.2x, 1.4x, 1.3x and 0.9x. Equinix's
portfolio is mostly mature and lands on NGER, which supports about 0.5 as a
*mature* figure. The remaining excess at AirTrunk and CDC sits in recently
built capacity, which points to the ramp (and CDC's built-MW denominator), not
mature utilisation.

**Reading the evidence.** Every direct Australian measure of mature or
whole-fleet draw against rated capacity lands at or below 0.5 (AEMO 27% now,
45-51% mature; Oxford 45-51%; Equinix vs NGER). The billing ratios (NEXTDC
0.53-0.69, CDC 0.64) are not draw: NEXTDC's metered draw is about 0.6 of
billed MW on a facility basis. The only figures above 0.6 are EPRI's US
hyperscale 75% and the 2025 Oxford "realisation" factors (68/55/56%), which
were defined differently (divided by load factor). Oxford's 2026 report
replaces them with 51/47/45%.

*Implemented Dec 2026* in `assumptions.json`: low 0.70 -> 0.45 (AEMO/Oxford
floor, edge/enterprise, Ireland upper bound ~0.44), medium 0.75 -> 0.50 (AEMO
"around 50%"; Oxford's type mix weighted to hyperscale), high 0.85 -> 0.60
(EPRI colocation 57%, NEXTDC facility draw ÷ billed 0.61-0.66). The old
values were above every draw-based source. Effect (TWh, FY26 / FY30 / FY36):
low 6.6 / 16.3 / 51.9 -> 4.2 / 10.5 / 33.4; medium 7.4 / 22.4 / 100.1 ->
4.9 / 15.0 / 66.7; high 9.3 / 59.8 / 237.7 -> 6.6 / 42.2 / 167.8. `it_load_fraction` in
`assumptions.json` is not read by the model (only a test fixture).

**Segments.** Oxford varies mature utilisation by type only 45-51%, so a
segment split adds little. Ramp varies more: Oxford's 2025 report gives
hyperscaler / co-locator / enterprise mean ramps of 14 / 11 / 10 years, but its
2026 report shortens ramps overall (mean 7.1) with no segment split. See item 2
under "Next" for what was applied.

**Outcome:** a sourced mature-utilisation figure for each scenario, entered in
`data/assumptions.json`.

### 3. Low-confidence AirTrunk phases

**Why:** SYD1 is now the single largest FY26 contributor (104 MW), and its
largest phase is dated by inference.

| Project | project_id | Phase to confirm |
|---|---|---|
| AirTrunk SYD1 | 7678a3ce-4d30-4ddc-a31a-8a65989a77a4 | Buildings 3–4: 60 MW, dated 1/01/2020 by inference. Also Phase 2 (10 MW, target mid-2018). |
| AirTrunk MEL1 | 3961f2cf-dfb2-424a-98b3-a359f0b7ca05 | Phases 2–3: 60 MW, dated 1/07/2019 by inference. Final 100 MW: dated 1/01/2026 as built, completion not confirmed. |
| AirTrunk SYD2 | 17b1dbf0-2b67-4e8b-9094-6763be8923d7 | Shell A / Shell B MW split (25/25 assumed). Shell C (40 MW) completion date. |

- [x] Find the opening date and MW of each phase. *Done Dec 2026:* SYD1
  buildings 3-4 and MEL1 phases 2-3 moved to Apr 2019 (AirTrunk timeline, DCD
  "completed in FY19"); MW still inferred. MEL1 final 100 MW moved to Feb 2026;
  no completion announcement found. SYD2 A/B split remains unsourced; Shell C
  still under construction at Apr 2026.
- [x] Confirm whether the MW is IT or facility load (assumed IT). *Done:* IT
  wherever AirTrunk states a basis.
- [x] SYD1 is restated as "121 MW+" in AirTrunk's Dec 2025 release, against
  130 MW recorded. Check which figure is right. *Done:* kept 130. The same
  release lifts SYD3 by 10 MW, keeping the 450 MW Western Sydney total, so this
  looks like a paper reallocation.

**Sources:** AirTrunk's news archive (airtrunk.com), DCD, W.Media, Capacity
Media, and the SSD/DA documents for each building.

---

## FY30 and beyond: the pipeline

### 4. First-stage size and timing of large construction projects

*Figures in this section's tables are from the 1 Dec 2026 run and are superseded;
see the FY36 calibration (3 Dec 2026, revised) and the Construction audit above.*

**Why:** the biggest lever for FY30. These ten projects contribute about 1.25 GW
of FY30 medium demand. Each is modelled as its full campus going live in late
2027 (status assumption or DA-inferred).

| Project | project_id | Modelled MW | Basis | FY30 medium |
|---|---|---|---|---|
| CDC Marsden Park | 209d8c4c-bfcd-4f99-a45c-eaef20b863b9 | 1000 | Facility | 267 MW |
| 171 Leakes Rd Data Centre | fd61f9d6-0038-40e3-b3e7-98d9958045f7 | 488 | Unclassified | 130 MW |
| AirTrunk MEL2 | 4a4d9b7e-4e10-4381-8833-3998de2dfe50 | 354 | IT | 128 MW |
| CDC Laverton Campus Two | 4f8d3f9c-c324-4c0f-aec5-6067f7df00d8 | 300 | IT | 108 MW |
| AirTrunk SYD3 | 0d86a0c6-6a9d-454a-b9a6-72c0a7159120 | 400 | Facility | 107 MW |
| STACK MEL02 | 5bcf946f-09b5-4dd0-9d8c-955a3310a94c | 252 | IT | 91 MW |
| NEXTDC S4 | 9320222e-ff60-48b5-9753-0418917206c8 | 232 | Facility | 62 MW |
| NEXTDC M3 (expansion) | 4da82bea-abc5-4b80-8ed8-7d7ddb15f8ac | 165 | IT | 60 MW |
| CDC Laverton Campus One | c66f8620-310e-432b-8c4d-44b2a7b7d198 | 150 | IT | 54 MW |
| Microsoft Azure (Kemps Creek) | 76601efd-8745-4e27-9912-087fcde94d21 | 190 | Facility | 51 MW |

- [x] For each project, find stage 1 MW and its target date, later stages and
  their timing, and the load basis. *Done Dec 2026 (desktop; per-building MW
  splits are rarely public, so most phase MW are low-confidence splits):*
  - **Marsden Park:** *From the SSD-70889211 assessment report (Nov 2025):*
    720 MW (504 MW IT), six four-storey buildings over 5 years in three
    stages: MP1 + MP4 and substation (18 months), MP2 + MP5 (18 months), MP3 +
    MP6 (24 months). The council-approved 5 MW data centre (DA-24-00542) is
    separate and connects to MP01; it is the 10 MW built tranche (Infratil).
    Phased 10 built + 240 (Jan 2028) + 240 (Jul 2029) + 240 (Jul 2031) + 270
    unapproved uplift to 743.5 MW IT (untimed); 1000 MW facility total kept.
    Building MW is an even split. Infratil HY27 shows NSW 560 MW under
    construction (leasable basis), which suggests the stages may overlap.
  - **AirTrunk SYD3:** kept 400 MW facility (SSD); AirTrunk quotes 330 MW+
    (IT). DCD (Oct 2026, A$4.25bn green loan): completion expected by mid-2028.
    *From the SSD assessment report (Sep 2023):* 400 MW power consumption, built
    in three 24-month phases. *Mod 2 report (Aug 2026):* 10 shells become 5 "through
    the increase in rack density and IT load per shell"; still 400 MW. Phased
    133 (Jul 2027) + 133 (Jul 2028) + 133 (Jul 2030, planned), split even. The
    third date follows the SSD phasing and conflicts with DCD's mid-2028.
  - **NEXTDC S4:** approved SSD-63741210 is 294 MW facility (up from the 232 MW
    EIS); override set to 294. NEXTDC: ~250 MW IT in progress, billing from 1H
    FY28; first slab on ground Aug 2026. *SSD report:* two buildings (AB, CD),
    four stages over ~5 years (54 months): Building C with the substation, then
    D, A, B. Phased 73.5 each: Oct 2027, Oct 2028, Oct 2029, Jul 2030 (later
    dates inferred). The S4 Phase 2 record (134.4 MW facility) is about the
    115 MW IT "in plan".
  - **Microsoft Kemps Creek:** *SSD-10101987 report (Jul 2023, 706-769 Mamre
    Rd):* 190 MW, two buildings, 60 data halls, components SYD05, SYD06 and
    SYD07. Stage 1 builds SYD05 + SYD06 (shell, external works, fit-out);
    stage 2 is SYD07 shell and core only. SYD05 operating by May 2026. Phased
    63.3 each: SYD05 built, SYD06 Jul 2027, SYD07 planned (untimed).
  - **STACK MEL02:** 252 MW IT confirmed (300+ MW is substation capacity).
    Baxtel: MEL02A 2026, MEL02B 2027, split unknown. No phases added.
    **Not STACK:** the federal "MEL02 Building A" project summary (Sep 2026)
    names **Goodman** as proponent on a 36 ha Truganina site (STACK's MEL02 is
    about 14 acres at 411 Palmers Rd). It has about 180 MVA, FID Oct 2026,
    construction from Apr 2027, phases 1-2 commissioning Jun 2029 and
    completion Dec 2030. Renewmap has no Goodman project in Truganina, so this
    may be a missing project.
  - **AirTrunk MEL2:** 354 MW+ "deployable" (IT assumed), multi-phase, up to
    32 data halls. Site is 85-95 Sharps Road, Tullamarine (Hume, not Brimbank
    as Renewmap has it): DFP permit PA2403452 lodged 20 Dec 2024 (matches
    Renewmap), later amended from 8 data-hall buildings to 5. Approval date not
    confirmed. Baxtel: first build 2027, expansions through 2030. Unchanged.
  - **CDC Laverton Two:** no staging found. Infratil HY27 shows VIC 230 MW
    under construction, all at Laverton, so not all 450 MW across both campuses
    can be under construction. Phased 100 under construction + 200 planned.
- [x] **CDC Laverton One:** the first tranche reportedly went live at the end of
  October 2026, but Renewmap still lists it as Construction. Add it as a built
  phase. *Done:* Infratil HY27 confirms the first tranche entered operation at
  the end of Oct 2026. **Tranche MW not found (checked twice): 20 MW is a
  placeholder.** The 130 MW balance is under construction. Infratil switched
  from built MW to leasable capacity from 30 Sep 2026, so later regional MW
  figures are not comparable with the earlier built figures. A planning
  amendment reportedly added a third Laverton building (unverified).
- [x] **171 Leakes Rd:** identify the developer and load basis (both blank in
  Renewmap). *Done 3 Dec 2026:* Renewmap now lists the owner as Amazon Web
  Services (the two earlier DTP permits by the same applicant, PA2403014 and
  PA2403016, are AWS's 80 Kinloch Court, set to 200 MW facility load from
  analyst-supplied secondary sources, and 54-80 Ferris Road, estimated at
  160 MW, the midpoint of the other two, range 120-200, low confidence). No MW is published anywhere. The unsourced 488 MW is replaced by
  **120 MW facility load** (2 buildings x 60 MW; confidence "Assumed (manual)"),
  sized from site area: 11.93 ha developable, about 35% as building footprint
  (~40,000 m2, mostly single storey) at 2.5-3.3 VA/m2 (the upper figure is
  Francis St Brooklyn's 250 MVA over 75,000 m2) gives 100-130 MVA. Plausible
  range 80-160 MW. The footprint is an assumption, not read from drawings
  (the officer report has no floor area). Effect, medium: FY30 -0.6 and FY36
  -1.6 TWh. *Earlier notes:* Victorian DFP permit PA2403416 (applicant Aurecon,
  lodged Dec 2024). One tracker attributes it to AWS, unverified. The 488 MW
  source and basis were not found. **PAC1 Leakes Road (7cc0ed1f) is a
  different site** (Pacific Partnerships, 114-146 Leakes Rd); possibly 80 MW
  (2 x 40 MW per CPB job listings, unverified); still no MW in the model.
  Permit decided about Apr 2025 (amended Aug 2025). AusNet is building a
  220 kV cable along Leakes Road and a new substation for "a data centre in
  Truganina" (customer unnamed), due 2027; possibly this site (unconfirmed).
  *DTP officer report:* two independent buildings (A and B), each with its own
  generators and MV room, on 13.15 ha, served by a new on-site substation. Lodged
  11/12/2024 and approved under delegation 19/03/2025. The same applicant
  holds two earlier DTP data-centre permits (PA2403014 and PA2403016). **No MW
  stated.** The 488 MW looks far too high for two buildings on 13 ha
  (comparable to PAC1's 2 x 40 MW on 13.25 ha); consider overriding it.
- [x] **NEXTDC M3 (expansion):** Renewmap has 133 MW but the model uses 165 MW
  (NEXTDC's FY26 remainder). M3's planned total is now about 225 MW (60 built +
  165). Confirm. *Done:* confirmed (FY26 results: ~225 MW IT, 60 built, 165 in
  progress). Delayed: Jemena 66 kV works suspended, next grid increase in FY28,
  and the Stages 6-7 permit is expected in 2027 (ASX 21 Oct 2026). Phased 82.5
  (Jan 2028) + 82.5 (Jan 2029), split unsourced.

**Sources:** SSD application documents (NSW Planning Portal, Victorian Planning
Permit / Development Facilitation Program), operator and investor releases
(NEXTDC FY26 "in progress" MW, Infratil for CDC), DCD.

**Record:** phases file (`under construction` or `planned` rows, with dates
where known).

### 5. Gigawatt-scale development proposals

*Figures in this section are from the 1 Dec 2026 run (probabilities and timing have
since changed); see the FY36 calibration (3 Dec 2026, revised).*

**Why:** 79 development projects (33.9 GW) produce 1.5 GW of FY30 medium
demand at 0.75 probability. The largest have no DA submitted.

| Project | project_id | Developer | State | MW |
|---|---|---|---|---|
| Victorian AI Hub | 2153362b-5dcc-449f-8e59-94938baf0477 | Syncline Energy | VIC | 2400 |
| Project Southgate Stirling North | 8f877bec-5dce-4da0-abbe-e05732633466 | Firmus | SA | 1500 |
| CDC Wagga Wagga Campus | 6f5ad935-eb6c-4409-a6ab-81c1615cdd7a | CDC | NSW | 1400 |
| CDC Kemps Creek | 7a0be207-c233-4239-b0ca-10b62b593f35 | CDC | NSW | 1400 |
| Project Southgate Tailem Bend | 89bf0cb3-4ef9-476d-9fcd-1d0fc71c0220 | Firmus | SA | 1200 |
| Tungkillo Compute Hub | f5df20c5-6b20-48a7-b1df-c5e46c1cee26 | Quantum DC | SA | 1200 |
| South East Adelaide Co-Development | e5a2ff06-9a48-4832-8a3b-3a3c2b8bad56 | SkyLab Australia | SA | 1200 |
| NEXTDC M5 | c6beb70c-f0a4-4844-bb6e-b1706a732e4f | NEXTDC | VIC | 1200 |
| Hunter Valley AI Training Campus | da683133-6440-4217-aafc-b2ff7de94750 | Voltic DC | NSW | 1000 |
| Mayfield Energy Precinct Data Centre | 15851085-aca1-4dec-8800-390c2ee8d030 | Malabar Resources, Akaysha Energy | NSW | 1000 |

- [x] For each proposal, look for evidence of progress:
  - land secured
  - grid connection enquiry or application with the network operator
  - funding or a named tenant
  - planning pathway started
- [x] Find the proposed first stage (MW and target year).
- [x] Note any that appear stalled or withdrawn.

*Done Dec 2026 (desktop). None was found named in AEMO ESOO 2026 or TCPF
project data. AEMO reports 225 data-centre projects (67 GW) at various
connection stages, and more than 40% have dropped out or regressed since 2025.*

| Project | Land | Grid | Funding / tenant | Planning | First stage | Rating |
|---|---|---|---|---|---|---|
| Victorian AI Hub | 350 ha at Plumpton (tenure not found) | not found | none | not lodged; green-wedge conflict, 3,600-signature petition | not found (scaled back from 3.1 GW) | early |
| Southgate Stirling North | site identified | engaging ElectraNet; no application | Gunvor 600 MW supply deal (first phase, both SA sites); Blackstone facility (corporate) | not lodged; seeking Crown sponsorship | not found | early |
| CDC Wagga Wagga | council sale reported Oct 2026 (unverified) | Transgrid process started (330 kV Wagga) | CDC / Infratil | SSD-144289240 SEARs issued; LEP rezoning needed | aggregator: 2030 (low) | early-progressing |
| CDC Kemps Creek | 117.5 ha Mamre Rd | not found | CDC / Infratil | SSD refiled Nov 2026 as 6 buildings / 1.4 GW (Amend SEARs) | original filing KC1 144 MW, undated | early |
| Southgate Tailem Bend | site identified | engaging ElectraNet; no application | as Stirling North | not lodged | stale report: phased to 2028 | early |
| Tungkillo | 312 Collins Rd (tenure not found) | not found | none | **paused 12 Nov 2026**, no DA this year | stage 1 2028, full 2031 (3 stages) | **stalled** |
| South East Adelaide (SkyLab) | acquired | not found | unnamed operator partner | DA expected within 12 months | Q3 2028, MW not given | early |
| NEXTDC M5 | 169 ha acquired (Lovely Banks) | not found | none contracted; JV capital being evaluated | design and town planning | "initial capacity TBD" | early |
| Hunter Valley (Voltic) | access agreement beside Redbank PS | existing substation on site | not found | not found | 500 MW initial, undated | early |
| Mayfield (Malabar, Akaysha) | Malabar land (inferred) | connection design started | development partners in talks | EIS due H1 2027 | not found | early |

Recorded: Tungkillo only (3 x 400 MW, Jul 2029 / 2030 / 2031, after the
pause). For the rest, either no first-stage MW is published or the
first-stage date falls within the Development timing already used, so no
phases were added.

**Finding on per-project probability:** none of the ten has a lodged and
approved application, a confirmed network connection and a named tenant. They
all sit at the scenario's 0.75 development probability, the same as projects
with consent. A maturity-based probability (e.g. stalled / early / progressing)
looks worthwhile. Phase rows can only move timing, and would need invented
dates to stand in for low maturity.

*Implemented Dec 2026:* Development capacity is now weighted by maturity (see
README, "Development maturity"). Ratings come from the `maturity` override
column, else from DA status. Medium: advanced 0.75, progressing 0.5, early
0.25, stalled 0.05 (judgement; calibrate against AEMO's >40% drop-out). The
ten projects above carry manual ratings: Tungkillo stalled, Wagga progressing,
the other eight early (CDC Kemps Creek is early despite being in assessment:
its SSD was refiled at Amend SEARs). Effect, medium: FY30 36.0 -> 29.1 TWh,
FY36 201.1 -> 122.1 TWh.

*Timing spread (Dec 2026):* undated Development capacity now lands over four
years from its Development timing date (medium and low 25% a year; high
40/30/20/10), with early proposals delayed 1 year and stalled ones 2. Medium:
FY30 29.1 -> 23.5 TWh, FY36 122.1 -> 101.3 TWh.

**What's left at FY36 (medium 101 vs Oxford 33.7 TWh):** it is now mostly
pipeline volume, not timing. Probability-weighted, about 15 GW IT-equivalent
is installed by FY36. Oxford's 33.7 TWh implies about 3.8 GW IT at medium utilisation and PUE. Next levers: the
maturity probabilities themselves (calibrate to AEMO's connection-stage
attrition), and whether mature utilisation (item 2) applies to hyperscale AI
campuses. *Update after item 2 (utilisation 0.50):* medium FY36 is now 66.7
TWh. At 0.50 and PUE 1.35, Oxford's 33.7 TWh implies about 5.7 GW
IT-equivalent fully ramped.

**Sources:** AEMO and network-operator connection and large-load publications
(Transgrid, AusNet, ElectraNet, AEMO Victoria), AEMO 2026 ESOO data-centre
inputs, the Oxford report's methodology (the project list is not published), state
major-project registers, and operator releases.

**Record:** phases file (small dated first stage plus a planned remainder). The
model can't yet set a probability per project; the findings here will show
whether that is worth adding.

### 6. Planned totals larger than recorded

- [x] **AirTrunk MEL1:** now quoted at 276 MW+ against 185 MW recorded. Is the
  uplift a separate Renewmap record? *Brimbank register:* a Dec 2024
  amendment to a data-centre permit at 176 Swann Dr, Derrimut adds 31 Jilly
  Ct and 156 Swann Dr. If 176 Swann Dr is MEL1 (unconfirmed), adjacent land
  was added, which could explain 276 MW. *Done Dec 2026:* not MEL2. AirTrunk's Dec
  2025 release gives MEL1 276 MW+ plus MEL2 354 MW+ = "over 630 MW" Melbourne,
  so they are additive. The 91 MW uplift is unexplained; no link to MEL3 (Hume,
  no MW) was found. Not added. Completion of the final 100 MW phase is still
  unconfirmed.
- [x] **CDC Brooklyn:** the campus is quoted at 350 MW+ against 155 + 200 MW
  recorded across two records. *Done:* already covered (155 + 200 = 355). CDC
  opened the campus with two facilities in Feb 2026; BK3 is planned. Building
  MW and timing are still open (item 7). Stockland's "Brooklyn Data Centre"
  (Hobsons Bay, 250 MW) shows no link to CDC.
- [x] Before adding capacity, check that the uplift isn't already captured in a
  separate expansion record (as M3's is). *Done:* no capacity added.

---

## Data quality (lower impact)

### 7. CDC Brooklyn mapping

| Project | project_id |
|---|---|
| CDC Brooklyn Campus One | c200cd4a-5e0f-4d2e-aa95-bdc6ebd66252 |
| CDC Brooklyn Campus Two | b9b05ef4-acd9-4e11-97f0-b00ba96ca488 |

Renewmap's two records don't match the sources:
- Infratil reports 181 MW built in Melbourne: BK1 34 MW (2024) and BK2 about
  147 MW (Oct–Dec 2025).
- The current phases split is a judgement call: Campus One gets 34 + 121 MW and
  Campus Two gets 26 MW built plus 174 MW under construction.

- [ ] Confirm which buildings each Renewmap record represents, and whether
  Infratil's "built operating capacity" is IT or facility load.
  *Brimbank register:* Campus One matches permit P652/2021 (598 Geelong Rd,
  lodged 15/10/2021, issued 21/06/2022, the Renewmap DA dates). Campus Two
  matches P569/2023 (598B Geelong Rd, "second stage, north side", issued
  20/02/2024). Stockland's Brooklyn Data Centre (413 Francis St, PA2604419)
  is a separate 250 MVA staged two-storey project.
  *Dec 2026 search:* no statement found on the old built-MW basis. Infratil
  now reports leasable capacity, which is closer to ICT. Datacentermap lists
  BK1 at "more than 150 MW" (Jul 2024), which conflicts with Infratil's 34 MW,
  so it is probably a campus figure. BK2 and BK3 MW and BK3 timing not found.

### 8. Remaining gaps in operating sites

- [ ] **32 operating sites with no MW:** probably small, but they leave a known
  gap. They are listed in the override review list (no `capacity_mw`).
- [ ] **265 MW of small sites with inferred IT basis:** spot-check the largest
  (AWS Syd5 16 MW, NEXTDC M1 15 MW, MEL10 11.5 MW, DCI SYD01 11 MW).
- [ ] **DCI SYD01:** still has the 1900 placeholder date. DCI's DA for extension
  was lodged Sep 2019; Baxtel lists 2010.
- [ ] **Possible campus/building double counts:**
  - Microsoft Station Road SYD08 / SYD09
  - CDC Hume Campus Two / H6
  - AWS Syd5 inside Fujitsu Western Sydney
  - DC1 Edinburgh Parks / DigiCo ADL1 (set to 0 MW pending confirmation)
- [ ] **Mature-site MW looks like planned, not built:** MEL10 + MEL11 (21.5 MW
  recorded against about 7.5 MW per Linesight), NEXTDC S6 (13.5 MW target),
  Equinix SY9 (14 MW built, 28 MW+ planned). Consider phase rows.
