# Known issues and potential improvements

Everything still open, in one place (consolidated 4 Dec 2026 from the old `RESEARCH_PLAN.md`,
`SESSION_LOG.md` and `HANDOFF.md`). The live per-project review to-do list stays in
`data/review_issues.csv` (it feeds the review workbook); its open items are summarised in
section 1. When an item is done, delete it here; when a new one appears, add it to the right
section. Current state and user steers: `HANDOFF.md`. Evidence: `EVIDENCE.md`.

Ranked within each section by likely effect on FY27-29.

## 1. Scheduled and review follow-ups (`data/review_issues.csv`)

| Item | What | When |
|---|---|---|
| I004 | AEMO QED Q4 2026: add to `QED_ACTUALS` in `check_qed.py`, refit fill pace if it drifts, then the quarterly review (`benchmark-update`, `quarterly-review` skills) | late Jan 2027 |
| I010 | MEL01C: modelled first load 1 Jan 2027 rests on a year-only tracker. Recheck; if no opening, propose Building C mid-2027 | Jan 2027 |
| I005 | Results season (NEXTDC, Macquarie Technology, Goodman): agent pass on M2, M3, S3, S4, IC3 timing | Feb 2027 |
| I011 | CDC Marsden Park: open the NSW portal amendment documents (two 144 MW buildings? DA-26-00662 lifts MP1 5 -> 12.5 MW) and propose stage MW | next pass |
| I012 | Apollo: Certified Strategic says lodged March 2025 (our override 26 Jul 2024); read the consent for the 135 MW cap and staging (C-01, C-03) | next pass |
| I013 | Project Duke: portal says 90 MVA, our 120 MW is from urbandigest; read the determination and EIS attachments (C-05) | next pass |
| I006 | CLOSED 4 Dec 2026: the "not below Oxford" steer is retired (user: Oxford was a calibration step, not a target). FY30 is now below ESOO in all three scenarios by design; keep reporting the gap | closed |
| I008 | Supernode: blank DA approval date in the snapshot (evidence age only) | low |
| I007 | Many VIC / NEXTDC projects have no network service provider in Renewmap (no model effect) | low |

User's optional items (deferred in the review workbook): Laverton One first-tranche MW (20 MW
placeholder; else Claude backs it out at Infratil FY27 results, May 2027; A-08); Vantage MEL1
contact (B-15).

## 2. Project data gaps

**Near-term (affect FY27-29):**
- **Laverton One** first tranche (live end Oct 2026): MW not published, 20 MW placeholder.
- **NEXTDC M3 expansion** dates: Jemena 66 kV works suspended, Stages 6-7 permit expected
  2027; phased 82.5 (Jan 2028) + 82.5 (Jan 2029), split unsourced.
- **Undated phases:** Brooklyn Two BK3; Equinix SY5 Phase 4 (tracker says Q1 2027).
- **Stage MW splits by building count, not sourced:** AirTrunk MEL2, STACK MEL02, AWS Ferris
  Road, Marsden Park, SYD3, S4, Microsoft Kemps Creek; CDC EC5/EC6 and HU4/HU5 even splits;
  AirTrunk SYD2 shells A/B 25/25.
- **AirTrunk SYD3 third phase:** Jul 2030 per the SSD phasing conflicts with DCD's "completion
  by mid-2028".
- **Marsden Park SSD stage 2** (MP2/MP5) kept under construction: plausible from Infratil's
  NSW figure, unconfirmed.
- **AirTrunk MEL1** final 100 MW phase (dated Feb 2026): completion not confirmed.

**Estimated capacity (no published MW):** AWS Kinloch Court 200, Ferris Road 160 (range
120-200), 171 Leakes Rd 120 (sized from site area), all facility load. PAC1 Leakes Road
(114-146 Leakes Rd) has no MW at all (possibly 2 x 40 MW, unverified).

**Added 4 Dec 2026:**
- **AirTrunk MEL3** (Mickleham) 1,800 MW facility, from an internal source (980 MVA
  initial, 1,200 MVA, 1,800 MVA ultimate). Size-based
  cross-check ~1,700 MW (935,730 m2 GFA x 1.85 MW per 1,000 m2, PGIM Truganina). Open: seven
  equal planned phases, Jan 2030 then every 18 months (sequential "over about 10 years"); the
  building split and dates are ours, and dated phases do not move by scenario. The internal
  source may give stage timing: check it.
- **Microsoft Cawley Road (size-based estimates, user request; facility load, basis
  unpublished; replace when a figure appears):** MEL04 20 MW (6,600 m2 GFA, operating Feb 2025); MEL05 48 MW
  (Building Two, first load Nov 2026); MEL06 48 MW, maturity set to `progressing`. MEL05 and
  MEL06 have no GFA: remaining ~10.75 ha of the 13 ha parcel at ~9 MW/ha, split equally.
  Open: MEL06 may be a Renewmap duplicate of MEL05 (Microsoft describes two buildings; same
  permit PA220411; ask Renewmap); one recruiter page places MEL05 at 385-397 Francis St,
  Brooklyn instead (unconfirmed). Third-party programme figure "324MW ... across MEL04, MEL05
  and MEL11" (Nomad SPS) is a cross-check only.
- **Yallourn Data Centres 1 and 2:** basis now IT load (internal source:
  1,000 MW IT per site). Still `early`, no timing.
- **Julius Avenue:** internal source says 170 MW peak IT (12 halls, six storeys, ~A$2bn); kept at
  the approved 120 MW facility (user, 4 Dec). Watch for a modification lifting the power cap.
- MEL04 sits inside the metered period: QED Q3 2026 fit moved from 710 to 715-717 MW (AEMO
  709). Acceptable; recheck at I004.

**Possibly missing or double-counted projects:**
- Goodman "MEL02 Building A", Truganina (~180 MVA, FID Oct 2026, commissioning Jun 2029): not
  STACK's MEL02 and not in Renewmap; may be a missing project.
- AirTrunk MEL1 quoted at 276 MW+ vs 185 MW recorded: the 91 MW uplift is unexplained.
- Possible campus/building double counts: Microsoft Station Road SYD08 / SYD09; CDC Hume
  Campus Two / H6; AWS Syd5 inside Fujitsu Western Sydney; DC1 Edinburgh Parks / DigiCo ADL1
  (set to 0 MW pending confirmation).
- SkyLab / South East Adelaide (1.2 GW) dropped out of the snapshot.
- CDC Brooklyn: which buildings each Renewmap record covers (Campus One = permit P652/2021,
  Campus Two = P569/2023); BK2/BK3 MW and BK3 timing not found; split is a judgement.

**Operating fleet (lower impact):**
- 31 operating sites with no MW (listed in the override review list; MEL04 and MEL05 sized
  4 Dec 2026). Other Microsoft VIC rows still have none: Woods Road, Garden Drive MEL07,
  "Australia Southeast-Victoria".
- 265 MW of small sites with an inferred IT basis: spot-check the largest (AWS Syd5 16, NEXTDC
  M1 15, MEL10 11.5, DCI SYD01 11 MW).
- DCI SYD01 still has the 1900 placeholder date (DA for extension Sep 2019; Baxtel 2010).
- Recorded MW that looks planned, not built: MEL10 + MEL11 (21.5 vs ~7.5 MW per Linesight),
  NEXTDC S6 (13.5 MW target), Equinix SY9 (14 built, 28+ planned). Consider phase rows.
- NT projects with no network recorded (about 0.2 TWh medium FY36 in the NEM total).
- Southgate Stirling North (SA, 1,500 MW): user says the Firmus/CDC partnership is off but the
  site seems to remain in development; left as Development / early. "Southgate" is ambiguous:
  always name the site.

## 3. Model method: known limitations

- **NGER overshoot, FY25 medium:** NEXTDC 1.17x, AirTrunk 1.27x, CDC 1.35x, Equinix 0.84x.
  Likely capacity basis: AirTrunk quotes IT MW and its SYD3 figures imply PUE ~1.2 vs our 1.35
  (about -16 MW on AirTrunk); CDC's old "built MW" included redundancy. Not resolvable from the
  documents in hand.
- **FY27 scenario spread** is about 1.1 TWh vs ESOO's 2.38. Explained, not a defect: three
  months are metered and half of Oxford's series is its top-down Economic Approach. Matching it
  would need our own top-down series blended 50/50: not recommended, not built.
- **Development timing is our own stand-in** (A7, A8, A10): Renewmap has no start dates for
  Development projects, whereas Oxford uses network-supplied dates.
- **Build time default (A14)** of 2 years has no source; the Construction audit suggests 2-3
  and 2.5 would be better supported (FY36 effect under 1 TWh).
- **ESOO QLD** looks low because it seems to miss existing QLD sites (our FY26 QLD 0.28 vs 0.08).
  Explain; do not tune (user steer).
- **Probability edits of 7 Dec 2026 have no recorded rationale** (commit `8c3ec76`, "changes"): Construction probability 0.90 / 0.95 / 1.0 (was 1.0 in low and medium) and maturity probabilities medium progressing 0.15 / early 0.05 / stalled 0.01, high 0.35 / 0.20 / 0.10 / 0.02. HANDOFF A6 and A9 now show the committed values and flag the gap. Confirm the reasoning with the user, then record it in A6 / A9 and `EVIDENCE.md` section 5. They put medium FY36 at 39.12 TWh (Step Change 33.69; no longer a target).
- **Construction shift (`construction_shift_months`) is our own invention** (A7b) and the -6 months in high is floored at the snapshot month (7 Dec 2026): dated phases between the floor and about 6 months after it bunch onto the snapshot month, and the floor moves with every new snapshot, so high shifts slightly each refresh. Dated phases whose date has already passed (before the snapshot month) are left as dated; none is checked against whether it has actually energised, which is what the quarterly review is for.
- **Two ramp conventions:** future capacity uses a straight line (0% at start, 100% at N years); older and newer capacity use operating-year-average lists (start above zero, 100% at N - 0.5 years), fitted to AEMO metering. A like-for-like comparison of N across them needs care; unifying them would need a QED refit.
- **Snapshot history** starts with our first local snapshot; a project absent from an export is
  not a confirmed cancellation.

## 4. Potential improvements (not started)

- `build_driver_analysis.py`: add FY27 columns (`YEARS = (2026, 2030, 2036)` is hard-coded).
- Sensitivity column in the assumptions workbook mixes vintages (many rows predate the monthly
  engine): rerun all sensitivities on the current base.
- Ask NEXTDC investor relations for metered draw vs billed MW (the most direct utilisation test
  for new capacity).
- NEXTDC S4 EIS Appendix II (Aurecon maximum demand table) probably has another PUE data point;
  the Kurri Kurri (AirTrunk) GHG assessment states peak IT load and PUE.
- `.gitattributes` to fix line endings while keeping the required formats
  (`capacity_phases.csv` LF; `manual_overrides.csv` and `data/review_*.csv` CRLF with BOM).
  Test on a scratch copy first.
- Segment ramps (`ramp_up_by_segment`) are built but dormant (user: hyperscale not slower).

## 5. Parked by the user (do not propose unless they raise it)

- New-capacity utilisation uplift or an AI-workload split (4 Dec 2026: user expects mostly
  inference in Australia). Evidence in `EVIDENCE.md`.
- Rejected outright and dropped ideas are listed in `HANDOFF.md` section 7.

## 6. Housekeeping

- After `monthly-engine-and-scenario-restructure` is fast-forwarded into `main` and pushed,
  delete the branch (local and `origin`).
- The commit message of `8c3ec76` ("changes") is uninformative; the branch is already pushed,
  so leave it. The details are in `HANDOFF.md` "Recent changes".
