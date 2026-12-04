---
name: model-change
description: Test, justify and apply a change to the data centre demand model's assumptions (data/assumptions.json), capacity phases or project overrides - scratch runs first, check every user steer and the metered fit, present options with TWh effects, then apply, regenerate and record the reasoning in the docs. Use for any recalibration, new lever, sensitivity question ("what if...", "why is FY27 below ESOO", "close the gap"), or project data change bigger than a single decided review item.
---

# Model change

Read `HANDOFF.md` sections 3 (how demand is calculated), 4 (assumption register) and 7
(constraints and steers) first. Every lever must be defensible to the user's team: prefer
Oxford-consistent mechanisms (probability x rated MW x ramp x mature load; one start date
and a ramp per project) and say plainly when a lever is our own invention.

## 1. Diagnose before proposing

Find where the gap comes from before reaching for a lever: by region
(`outputs/scenario_demand_by_region.csv`), by pipeline block and top projects
(`outputs/forecast_drivers.xlsx`), by quarter against metering (`python check_qed.py`), and
by first-load timing (`outputs/forecast_fy25_fy36/project_month_forecast.csv`). The
FY27-29 lesson: the gap was in shape and timing (undated Construction defaulting to
snapshot + 1 year; the existing fleet filling faster than the ramps), not in levels.

## 2. Test on copies, never the live files

Copy `data/assumptions.json` (or the phases / overrides CSV) to the session scratchpad,
edit the copy, and run:

```powershell
python renewmap_forecast.py <snapshot> --start-year 2025 --end-year 2036 --assumptions <copy.json> [--phases <copy.csv>] [--overrides <copy.csv>] --output-dir <scratch dir>
```

Always pass `--output-dir` (the default `outputs/forecast` is not the live output folder).
For many variants, call `renewmap_forecast.build_forecast(payload, assumptions, 2025, 2036,
as_of=..., phases_path=...)` in a loop from a scratch script, as `build_driver_analysis.py`
does. In this environment, write scratch Python to a file with the Write tool and run it;
long heredocs with quotes get mangled.

## 3. Check every steer (HANDOFF section 7)

For each variant report medium / low / high FY26-FY30 and FY36 and check:
- **Metered fit:** QED quarters unchanged (rerun `check_qed.py` on the scratch
  `monthly_totals.csv`); FY25/FY26 unchanged. Anything touching utilisation, PUE, the
  older / newer ramps, `ramp_up_new_from` or the metered pace needs a QED refit.
- **FY30** not below Oxford in any scenario (watch low vs Slower Growth: little headroom).
- **FY36** medium near but above Step Change.
- **Ordering** low < medium < high in every year.
- **Rejected or dropped levers** (section 7 list): do not propose them again.

No single lever usually fixes one year without overshooting another; show the trade-off.

## 4. Present, then apply only what the user approves

Give two or three options in a table with TWh effects and a recommendation. Small data
fixes and documented calibrations can be applied directly; ask before anything larger or any
code change. Then apply:

- `assumptions.json`: JSON round trip, `json.dumps(obj, indent=2)` plus a trailing newline
  (reproduces the file byte for byte). New scenario keys must pass `validate_scenario` in
  `renewmap_forecast.py`; add a test in `test_sources.py` for new engine behaviour.
- CSVs with Python's `csv` module, keeping formats: `manual_overrides.csv` and the review
  CSVs are UTF-8 with BOM and CRLF; `capacity_phases.csv` is LF, no BOM. Dates `D/MM/YYYY`
  or `YYYY-MM-DD`.
- `python regenerate_all.py` (all tests must pass).

## 5. Record

- `HANDOFF.md`: results (section 2), assumption register row (section 4), steers (section 7)
  if the user set a new one, "Start here" state.
- `EVIDENCE.md`: the evidence and reasoning (status table near the top and the
  relevant calibration paragraph).
- `export_assumptions_workbook.py` `BASIS` text if the reasoning for a value changed.
- `README.md` "Current settings" if a scenario setting changed.
- `KNOWN_ISSUES.md`: close what is done, add what is left open. Do not commit unless asked.
