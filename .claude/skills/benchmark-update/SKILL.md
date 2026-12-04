---
name: benchmark-update
description: Fold new external benchmark data into the data centre demand model - a new AEMO Quarterly Energy Dynamics (QED) quarter of metered NSW+VIC data centre load, or a new ESOO / Oxford Economics data centre forecast. Extracts the figures from the source, updates check_qed.py or the ESOO file, checks the fit, proposes any refit and moves the scenario pivot dates. Use when a QED report or ESOO/Oxford release comes out (QED about a month after each quarter; ESOO each August), or when issue I004 is due.
---

# Benchmark update

The model's first constraint is the metered fit: all scenarios share the metered history and
diverge only from the first unmetered month. Read `HANDOFF.md` section 7 and section 8
(benchmarks) first. The existing-fleet fill pace (`ramp_speed_schedule`) is an approved,
evidence-based method; never describe it as rejected.

## A. New AEMO QED quarter

1. **Get the figures.** QED PDFs follow
   `https://www.aemo.com.au/-/media/files/major-publications/qed/<year>/qed-q<n>-<year>.pdf`
   (check AEMO's QED page if the URL 404s). Save the PDF to `temp_docs/` and read it with
   `pdftotext`. Find the data centre section: average data centre load in MW for **NSW and
   VIC** for the quarter (QED has no QLD / SA / TAS figures). Quote the sentence(s) and page
   to the user. If QED gives only year-on-year growth, back-calculate as the 2025 rows do and
   say so. Q4 is published in late January.
2. **Add it** to `QED_ACTUALS` in `check_qed.py`: `("Q4 2026", ("2026-10", "2026-11",
   "2026-12"), NSW_MW, VIC_MW)`, in date order. Update the docstring's source list.
3. **Check the fit:** `python check_qed.py`. Errors within about +/-20 MW on recent quarters
   are normal (the existing fit: +5, +19, -6, -10, -11, +1).
4. **The new quarter is now metered, so it should not differ by scenario.** The scenario
   levers start at the first unmetered month (currently `2026-10-01`): the second entry of
   `ramp_speed_schedule` and `construction_shift_from` in every scenario of
   `data/assumptions.json`. Propose moving both forward to the new first unmetered month,
   with the metered pace (first entry) covering the new quarter in every scenario. Consider
   moving `ramp_speed_capacity_before` (capacity first loaded before it gets the metered
   pace) only if capacity energised in the new quarter clearly belongs to the existing fleet;
   say so if you change it.
5. **Refit if needed.** If the recent quarters drift (e.g. errors growing in one direction
   over two quarters), fit the metered pace by scanning values on a scratch copy of
   `assumptions.json` (see the `model-change` skill: scratch runs, never the live file
   first). Fit the most recent four quarters with the most weight. Do not use ramp lengths
   or utilisation to fit the shape: they shift all years together and break FY25/FY26.
6. **Ask the user** before applying a pivot move or refit; give the before/after fit table
   and medium/low/high FY27-FY30 and FY36. Then apply, `python regenerate_all.py`, and run
   the `quarterly-review` skill (the new quarter is its usual trigger).

## B. New ESOO / Oxford Economics release

1. Save the ESOO data export to `temp_docs/` (the current one is `temp_docs/data.xlsx` =
   ESOO 2026; `data (1).xlsx` = ESOO 2025). Rows: filter `SubCategory == "Data Centre"`;
   columns Region, Scenario, Year (financial year), Annual Consumption (TWh). Rename the old
   file rather than overwriting it, and pass the new one with
   `build_scenario_charts.py --esoo <file>` (or update `ESOO_FILE`), and update `ESOO_LABEL`
   and the chart caption text in `build_scenario_charts.py`.
2. Read the Oxford Economics report PDF (also in `temp_docs/`) for: method changes (ramp
   length statistics, mature load realisation by type, probability method, Economic vs
   Project Approach blend), FY-current rated / IT / utilised capacity, and metered actuals.
   Quote and cite page numbers; record what is superseded (see `HANDOFF.md` section 10 for
   past corrections, and do not repeat them).
3. Compare model vs new benchmarks for NEM and by region (FY27-FY30, FY36). Remember the
   user's steers: FY30 not below Oxford in any scenario; medium FY36 near but above Step
   Change; do not tune QLD / SA / TAS to ESOO.
4. Report the gaps to the user with options and a recommendation; recalibrate only once they
   agree (via the `model-change` skill).
5. Update the benchmark tables in `HANDOFF.md` (sections 2, 7, 8), the memory files
   `oxford-economics-benchmarks` / `esoo-regional-benchmarks`, and `RESEARCH_PLAN.md`
   ("Where we are against the benchmark").

## Record

Add a dated entry to `SESSION_LOG.md`; update `HANDOFF.md` "Start here"; close or reschedule
the matching issue in `data/review_issues.csv` (UTF-8 with BOM, CRLF; edit with Python `csv`).
