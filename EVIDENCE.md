# Evidence behind the assumptions

Sourced evidence for each calibration and the main project data decisions, as at 7 Dec 2026.
S = sourced, I = inference (arithmetic shown). Current values and the assumption register are in
`HANDOFF.md` sections 3-4; what is still open is in `KNOWN_ISSUES.md`. Per-project sources also
sit in the `source` / `notes` columns of `data/capacity_phases.csv`, `data/manual_overrides.csv`
and `data/review_notes.csv`. Superseded calibration history (the old `RESEARCH_PLAN.md`
and `SESSION_LOG.md`) is in git history: last version at commit `812e9ea`.

## 1. Metering (pins the existing fleet: A1-A5, A4c)

- **AEMO Quarterly Energy Dynamics**, actual average data centre load, NSW / VIC: Q1 2026
  398 / 187 MW, Q2 451 / 204, Q3 (Jul-Sep) 484 / 225; NSW+VIC +47% year on year to Q3 2026
  (S). 2025 quarters back-calculated from QED's rounded year-on-year growth (I). Sources:
  `https://www.aemo.com.au/-/media/files/major-publications/qed/2026/qed-q1-2026.pdf` (q2, q3
  likewise). No QLD, SA or TAS figures. Fit: `python check_qed.py`.
- **Annual NEM metered** (Oxford 2026 from AEMO metering): FY25 3.9, FY26 5.0 TWh (S). Oxford
  had metering to March 2026 and estimated the last quarter (report footnote 40).
- **Why a fill-pace acceleration, not a ramp or utilisation change:** the model tracked QED to
  Q3 2025 then fell behind (Q3 2026 613 vs 709 MW) while FY26 still matched; only faster fill of
  the existing fleet from Q4 2025 fits the shape (I). Corroborated by NEXTDC FY26 billing 175 MW
  (+58%) and CDC 350 MW ICT generating revenue at 30 Sep 2026, +90 MW in six months (S).
- **Older ramp** refit with utilisation fixed at 0.50: 8 years gives FY25 4.12 / FY26 4.97 vs
  metered 3.9 / 5.0; 9 years gives 3.93 / 4.79 (I). Ramp by vintage (slower for capacity before
  Jul 2022) follows Oxford's 2025 Rapid AI convention; a uniform ramp cannot fit both FY25 and
  FY26 (uniform 7 yrs +14% / +3%; uniform 10 yrs -6% / -13%) (I).

## 2. Oxford Economics method (benchmark, ESOO 2026 data centre series)

From *Australia data centre energy demand, 2026 forecast update* (`temp_docs/`; S):
- Final forecast = average of a bottom-up Project Approach (led by AEMO) and a top-down Economic
  Approach. ESOO "Committed & Anticipated" = Step Change; "High Data Centre Sensitivity" =
  Accelerated Transition.
- Per project: probability (logistic on connection status, median 28% by count; over a third of
  connection requests withdrawn within 12 months) x rated MW x ramp (network-supplied start;
  min 5 / median 6 / mean 7.1 / max 15 years; Slower Growth 20% slower, Accelerated 20% faster)
  x mature load realisation. No phases, no spread.
- **Future-capacity ramp (user-set 4 Dec 2026):** a straight line, 7.5 / 6 / 4.5 years low / medium / high (first set 8 / 6.5 / 5, revised the same day), for capacity first loaded from 1 Jul 2026: 0% at the start, k/N after k years, 100% at N years. Oxford's median is 6 (min 5, max 15); the user set medium at Oxford's median of 6, low 1.5 years slower and high 1.5 years faster. A user judgement, not a refit: it applies only to unmetered capacity, so the QED fit and FY25-26 are unchanged (I). The older and newer ramps remain operating-year-average lists fitted to metering, so the model now has two ramp conventions.
- **Medium timing (user-set 4 Dec 2026):** undated Construction 1.5 years and Development 2.5 years from the snapshot (was 1 and 2), to separate medium from high (1 / 2, unchanged); low stays 2 / 4. Our own planning assumption (I); the Construction audit suggested 2-3 years from construction start to first hall.
- **Oxford is a benchmark, not a target (user, 4 Dec 2026):** Oxford calibrated the early scenarios; it is no longer something the forecast must stay above.
- Mature load realisation (average ÷ rated capacity): hyperscaler 51%, co-locator 47%,
  edge/telco/enterprise/other 45%; load factor (average ÷ peak) 0.75 / 0.85 / 0.80. Based on
  AEMO peak vs consumption data and the IEA *Energy and AI* base case; flat across scenarios.
- FY26: 2.2 GW rated, 1.4 GW IT installed, ~580 MW average utilised (26% of rated) (S/I).
- Existing and likely expansions are 57% of raw Project Approach growth to FY30 (S); used for
  the medium re-grade of Development probabilities.
- Step Change FY36 33.7 TWh implies about 5.8 GW of new rated capacity at full load (33.7 TWh =
  3.85 GW average, less ~1.05 GW existing, at ~48% mature load) (I). Basis for A9.

## 3. Mature utilisation (A1, A1b)

Definition: long-run average facility draw ÷ rated facility capacity (grid connection / maximum
demand ≈ IT x design PUE). Billing and contracted MW are an upper bound on draw; operator
"utilisation" (NEXTDC, CDC) means capacity sold, not power drawn.

| Source | Value | Basis | Date |
|---|---|---|---|
| AEMO 2026 ESOO pp35-36 | 27% now (load factor ~90%); mature fleet 45-51% by type, "around 50%" (S) | Draw ÷ max connection; the mature figure is an IEA-informed assumption, operators gave only a 5-10 yr ramp | 2026 |
| Oxford 2026 s3.2.2 | 51 / 47 / 45% by type (S) | Assumption | 2026 |
| NGER FY25 (CER) | NEXTDC 62.5, AirTrunk 91.5, CDC 54.8, Equinix 49.4 MW average (S/I) | Actual facility energy | FY25 |
| Model vs NGER at 0.50 | Equinix 0.9x (mature fleet lands on NGER); excess elsewhere sits in recent capacity (ramp, CDC built-MW basis) (I) | | FY25 |
| NEXTDC FY25 ESG + FY26 results | Facility draw ÷ average billing 0.61; ÷ built 0.32; billing ÷ built 0.53-0.69 FY21-FY26 (I) | Billing is not draw | FY24-26 |
| Infratil HY27 | CDC generating revenue ÷ leasable 350/550 = 0.64 (I) | Billed ICT | Sep 2026 |
| EPRI *Powering Intelligence* 2026 | Hyperscale 75%, colocation 57% average ÷ nameplate; peaks 62-80% of nameplate (S) | US, one hyperscale site, small sample | Feb 2026 |
| IEA *Energy and AI* Annex A.1 | Hyperscale load factor 53% (2024) -> 51% (2030); colocation 48 -> 47% (S) | TWh ÷ installed capacity; flat despite AI | Apr 2025 |
| LBNL 2024 US Data Center Energy Usage Report | Training GPUs average 74% of rated TDP, model uses 70%; training 80% of time, inference 40%; idle 20% (S). IT average ÷ nameplate: training ~0.60, inference ~0.40 (I) | Server power ÷ rated | Dec 2024 |
| Ireland CSO / EirGrid | 7,663 GWh ÷ ~2 GW contracted = ~44% (I) | Includes ramping sites | 2025 |
| UKPN half-hourly (Computer Weekly) | ~20% of booked capacity; EHV (hyperscale/AI) 12% (S) | Young, ramping sites | to Apr 2026 |
| Firmus submission no. 120, Tasmanian inquiry into AI data centres | "total contracted load of 444 MW ... expected 377 MW information technology (IT) load ... expected operational capacity of 85% ... approximately 3.3 TWh of consumption annually" (S): 3.3 TWh ÷ (444 x 8.76) = 0.85 (I) | Developer's stated plan, AI only | Sep 2026 |
| NSW EIS greenhouse chapters (Macquarie IC3, SSD-24299707) | Energy "based on the maximum power usage for the facility operating at 100%, 365 days a year" (S) | Ceiling, not a plan | 2022 |

**Reading (4 Dec 2026 research pass):** best estimates of mature draw ÷ rated: AI training
~0.62 (0.55-0.75), hyperscale cloud / inference ~0.55 (0.50-0.65), colocation ~0.50
(0.45-0.57) (I). Only Firmus states a higher plan. The user expects Australia to host mostly
inference, so the current 0.45 / 0.50 / 0.60 for new capacity stands (uplift parked).

## 4. PUE (A2): rated facility MW ÷ IT MW, planning documents

Marsden Park 720/504 = 1.43; IREN Bundey 800/550 = 1.45 (halls don't reconcile); Wetherill Park
238/170 = 1.40 (ambiguous); CDC Kemps Creek 1,400/1,008 = 1.39 (news); Davis Road 180/132 =
1.36; AirTrunk SYD3 400/330 = 1.21; Glendenning Rd 235/193.6 = 1.21 (news summary of EIS);
Macquarie IC3 49.4/38 = 1.30. Median 1.39, range 1.21-1.45 (I). NABERS 5-star annual design PUE
commitments 1.26-1.35 are a lower bound.

## 5. Pipeline probability and timing (A6-A10)

- Development probabilities: medium advanced 0.28 = Oxford's median progression probability.
  Low keeps the 3 Dec set calibrated by MW-weighted realisation (section 2). Medium
  progressing / early / stalled (0.15 / 0.05 / 0.01) and all of high (0.35 / 0.20 / 0.10 /
  0.02) were raised by direct edit on 7 Dec 2026 with no recorded evidence; Construction
  probability 0.90 / 0.95 / 1.0 likewise. Open: `KNOWN_ISSUES.md` section 3.
- Development timing: the Construction audit found campuses under way take about 2-3 years from
  construction start to first hall. User rejected 5-6 years after DA approval as not credible.
- AEMO reports 225 data centre projects (67 GW) at connection stages, over 40% dropped out or
  regressed since 2025 (S, ESOO 2026).
- `early` delay carries policy risk: intervention most likely hits proposals not yet lodged
  (user, 3 Dec 2026).

## 6. Construction audit (3 Dec 2026, desktop, mostly aggregator sources)

None of the eight large Construction campuses without stage data was fully under construction.
Phases now in `data/capacity_phases.csv`: AirTrunk MEL2 118 (Dec 2027) + 2 x 118 planned;
STACK MEL02 126 (Sep 2027) + 126 planned (252 MW IT confirmed; 300+ is substation); AWS Ferris
Road 80 + 80; Lanceley Place 90 (Jul 2028); Southgate Launceston 42 + 42 + 20; AWS Kinloch
Court 200 and 171 Leakes Rd 120 planned (no evidence of works); Davis Road 55 (2029) + 77
(2031); NEXTDC S4 stages 2-4 and M3 Stages 6-7 planned.

Key project sources:
- **Marsden Park** SSD-70889211 assessment report (Nov 2025): 720 MW (504 MW IT), six buildings
  in three stages; CDC "Commissioning & handover: September 2027 - December 2029" (stages Sep
  2027, Nov 2028, Dec 2029; review A-14). CDC's separate "Stage 2" SSD (to 743.5 MW IT) is
  pre-lodgement: planned phase rated `early`, 342 MW facility.
- **AirTrunk SYD3** SSD report (Sep 2023): 400 MW, three 24-month phases; Mod 2 (Aug 2026)
  10 shells -> 5, still 400 MW; DCD (Oct 2026) completion mid-2028.
- **NEXTDC S4** SSD-63741210: 294 MW facility; four stages over ~54 months; NEXTDC billing from
  1H FY28.
- **Microsoft Kemps Creek** SSD-10101987 (Jul 2023): 190 MW, SYD05 / SYD06 / SYD07.
- **NEXTDC M3:** ~225 MW IT site (60 built + 165 expansion); Jemena works suspended, next grid
  increase FY28 (ASX 21 Oct 2026).
- **CDC Laverton One:** first tranche live end Oct 2026 (Infratil HY27). Infratil reports
  leasable ICT MW from Sep 2026 (about 0.64x the old built MW).
- **171 Leakes Rd** (AWS; DTP officer report: two buildings on 13.15 ha, no MW): 120 MW facility
  sized from site area at 2.5-3.3 VA/m2 (I).
- **AirTrunk MEL3** (45 Donnybrook Rd, Mickleham): 1,800 MVA ultimate campus capacity, 980 MVA
  initial, expansion to 1,200 MVA (internal source). Public: 7 buildings, up to 4 storeys, 935,730 m2 GFA, 67.1 ha (The Urban Developer,
  5 Aug 2026); "each built and commissioned before work starts on the next, over about 10
  years", A$4.3bn, Donnybrook terminal station 132 kV (Certified Strategic, 6 Nov 2026, from
  EPBC 2023/09568 documents); "ultimate capacity exceeding one gigawatt" (Real Estate Source,
  23 Sep 2026).
- **Yallourn Energy Security Precinct** (VIC): 1,000 MW proposed IT load for each of two sites
  (internal source).
- **Julius Avenue** (Macquarie Park): internal source, 170 MW peak IT, 12 data halls, six storeys,
  132 kV switching station, ~A$2bn; NSW assessment report (Oct 2026) reduced total power
  consumption from 169 to 120 MW, which the model keeps.
- **Floor-area density benchmarks:** PGIM Truganina (1 Oroya Dr), eight levels, 80 MW in
  43,357 m2 = 1.85 MW per 1,000 m2 (Real Estate Source, 23 Sep 2026; basis unstated). Low-rise:
  2.5-3.3 per 1,000 m2 (171 Leakes Rd method).
- **Microsoft Cawley Road** (20-28 Cawley Rd, Yarraville/Brooklyn): 130,000 m2 parcel; MEL4 on
  22,500 m2, ~5,000 m2 data and plant + 1,200 office + 400 circulation, two storeys; MEL5
  "larger" (The Urban Developer, 22 Mar 2022). Building One operational Feb 2025; Building Two
  generator commissioning 14 Oct 2026 (local.microsoft.com Cawley Road construction overview).
  No MW published; MEL04 20 / MEL05 48 / MEL06 48 MW are our size-based estimates (I).
- **CDC operating campuses:** Infratil Canberra 156 / Sydney 133 MW built at Dec 2025 reconcile
  with our records (Hume One 21 + Fyshwick 45 + Hume Two 51 + BE1 39; EC1-EC4 plus MP1).
- **AirTrunk SYD1 / MEL1:** buildings 3-4 and phases 2-3 dated Apr 2019 (AirTrunk timeline, DCD
  "completed in FY19"); MW inferred. IT basis wherever AirTrunk states one.
- **Davis Road:** NSW portal 180 MW power consumption and 132 MW IT are consistent (ratio 1.36).

## 7. Gigawatt-scale proposals (Dec 2026 desktop check)

None has a lodged and approved application, a confirmed connection and a named tenant; all are
rated `early` except Tungkillo (stalled: paused 12 Nov 2026; phased 3 x 400 MW from Jul 2029)
and CDC Wagga (SEARs issued; Transgrid process started). Others checked: Victorian AI Hub
(2.4 GW, not lodged, green-wedge conflict), Southgate Stirling North and Tailem Bend (engaging
ElectraNet, no application), CDC Kemps Creek (SSD refiled Nov 2026, 1.4 GW), SkyLab South East
Adelaide, NEXTDC M5 (169 ha acquired), Hunter Valley (Voltic), Mayfield (Malabar, Akaysha; EIS
due H1 2027).

## 8. Tasmania

Firmus Launceston retail agreement with Aurora (media release 25 Mar 2026): "ramp up ... from
August 2026, increasing to a maximum of 104MW from November 2026" (S). The schedule slipped:
first 42 MW hall only topped out by 7 Oct 2026, so the Jul 2027 first hall stands. TasNetworks
George Town PADR (29 May 2026): 600 MW Bell Bay enquiry, ~300 MW first stage (S). Not tuned to
ESOO (user steer).
