"""Export every model assumption to an Excel workbook for review.

Covers the scenario assumptions JSON, the rules fixed in code, the capacity
phases file and the manual project overrides. The workbook is a read-only
view: change the numbers in ``data/assumptions.json``,
``data/capacity_phases.csv`` or ``data/manual_overrides.csv`` and run this
again. Values are
copied straight from the JSON; a few cells (years to full ramp, spread totals)
are formulas so they stay consistent with the numbers beside them.

    python export_assumptions_workbook.py --output outputs/scenario_assumptions.xlsx
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import subprocess
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ASSUMPTIONS = Path("data/assumptions.json")
PHASES = Path("data/capacity_phases.csv")
OVERRIDES = Path("data/manual_overrides.csv")
SCENARIOS = ("low", "medium", "high")
LABELS = {"low": "Low", "medium": "Medium", "high": "High"}
MATURITY = ("advanced", "progressing", "early", "stalled")

FONT = "Arial"
INPUT = Font(name=FONT, size=10, color="0000FF")          # values copied from the JSON
FORMULA = Font(name=FONT, size=10, color="000000")
CROSS = Font(name=FONT, size=10, color="008000")          # links to another sheet
BODY = Font(name=FONT, size=10)
MUTED = Font(name=FONT, size=10, italic=True, color="7F7F7F")
BOLD = Font(name=FONT, size=10, bold=True)
TITLE = Font(name=FONT, size=14, bold=True)
HEAD = Font(name=FONT, size=10, bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", start_color="1F3864")
SECTION_FILL = PatternFill("solid", start_color="D9E2F3")
FLAG_FILL = PatternFill("solid", start_color="FFF2CC")
THIN = Side(style="thin", color="D9D9D9")
BOX = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="top")

PCT = "0%"
PCT1 = "0.0%"
RATIO = "0.00"
YEARS = '[=1]0" yr";General" yrs"'
INT_YEARS = YEARS

# What each parameter means and where its number came from. Basis text restates
# what EVIDENCE.md and HANDOFF.md record; it is not new evidence.
BASIS = {
    "utilization": "AEMO ESOO 2026 'around 50%'; Oxford 2026 mature load 51/47/45% by type; Equinix's mature fleet lands on NGER at 0.5. Same in every scenario because it applies to capacity already in metered data (FY25 3.9, FY26 5.0 TWh). EVIDENCE.md section 3.",
    "utilization_new": "Our own deviation from Oxford, which holds mature load constant. Only capacity not yet metered. Low 45%: Oxford's lowest type, Ireland national ~44%, oversupply and contracted-but-idle capacity. High 60%: AI training runs near-flat (EPRI US hyperscale 75%, colocation 57%; NEXTDC facility draw / billed 0.61-0.66), pre-leased capacity in a tight market.",
    "pue": "Rated facility MW / IT MW from Australian planning documents: Marsden Park 1.43, IREN Bundey 1.45, Wetherill Park 1.40, Kemps Creek 1.39, Davis Road 1.36, AirTrunk SYD3 1.21, Glendenning Rd 1.21 (median 1.39). Same in every scenario: it converts capacity, it is not a scenario driver.",
    "ramp_old_years": "Older capacity (commissioned before the cut-off, and undated Operating projects). Same in every scenario. Fitted to metered data with utilisation fixed at 50%: 8 years gives FY25 4.12 (metered 3.9) and FY26 4.97 (5.0); FY26 weighted as the latest actual.",
    "ramp_new_years": "Capacity first loaded 1 Jul 2022 to 30 Jun 2026. Oxford Economics 2026 median ramp of 6 years. Same in every scenario: this capacity is in AEMO metering to Sep 2026, which all scenarios share.",
    "ramp_new_from": "Follows Oxford's 2025 Rapid AI convention: capacity from 1 Jul 2022 ramps faster.",
    "ramp_future_years": "Capacity first loaded from 1 Jul 2026. User-set 4 Dec 2026: 7.5 / 6 / 4.5 years (low / medium / high), a straight line from 0% at the start date to 100% exactly that many years later (k/N after k years). Oxford's median is 6 years, 20% slower in Slower Growth and 20% faster in Accelerated Transition; Oxford is a reference, not a target.",
    "ramp_future_from": "First month after the last metered financial year (FY26).",
    "ramp_speed_metered": "Fitted to AEMO Quarterly Energy Dynamics actual data centre load (NSW + VIC average MW, Q1 2025 - Q3 2026): load tracked an 8 / 6-year linear fill to Q3 2025, then accelerated (+47% year on year to Q3 2026, 709 MW). 2.2x from Oct 2025 fits every 2026 quarter within 11 MW and Q3 2026 within 1 MW; ramp lengths or utilisation levels cannot fit the shape. Same in every scenario because it is metered. 2025 quarters are back-calculated from AEMO's rounded year-on-year growth; QED does not report QLD, SA or TAS.",
    "ramp_speed_scenario": "From 1 Oct 2026 (first month without metering). Medium 2.2: the observed pace continues. Low 0.5: AI fit-outs slow and contracted capacity sits idle (Oxford's 'slower utilisation growth' in Slower Growth); our own value. High 3.3 (1.5x medium): existing facilities ramp faster, as in Oxford's Accelerated Transition. Mature load is unchanged, so FY33 onwards is unaffected once halls are full.",
    "construction_shift": "Our stand-in for Oxford's scenario allocation (whole projects in or out by status and connection status) and network-supplied start dates. Moves dated under-construction phases dated from 1 Oct 2026: 12 months later in low, 6 months earlier in high (not earlier than 1 Oct 2026, nor earlier than the snapshot month). 1.4 GW of such phases are dated in FY28, so it mainly moves FY28-FY30.",
    "status_probability": "Planning assumption: the share of capacity at this status that is built.",
    "project_probability": "Used only for a project whose status is not listed above and that has no maturity rating.",
    "status_timing": "Years after the snapshot date that capacity at this status is assumed to start. Development is then moved by the maturity delay (see Development sheet). Development first draws load 2.5 years out in medium, 2 in high and 4 in low (a 2-3 year build, as in the DA build default and the Construction audit's 2-3 years); Construction 1.5 / 1 / 2 years (medium / high / low). Set 4 Dec 2026 to separate medium from high.",
    "da_defaults": "Not set in the JSON; the forecast uses these defaults. Used only where a Development project has a DA date: the earliest feasible date is a floor on the maturity-delayed date, not added to it (fixed 3 Dec 2026; it used to count the approval wait twice).",
}


def git_info(path: Path) -> str:
    try:
        commit = subprocess.run(
            ["git", "log", "-1", "--format=%h %cs", "--", str(path)],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--", str(path)],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        return commit + (" (file has uncommitted changes)" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "git information not available"


def put(ws, ref, value, font=BODY, fmt=None, fill=None, align=None, border=True):
    cell = ws[ref]
    cell.value = value
    cell.font = font
    if fmt:
        cell.number_format = fmt
    if fill:
        cell.fill = fill
    if align:
        cell.alignment = align
    if border:
        cell.border = BOX
    return cell


def header(ws, row, labels, start_col=1):
    for offset, label in enumerate(labels):
        cell = ws.cell(row=row, column=start_col + offset, value=label)
        cell.font = HEAD
        cell.fill = HEAD_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center" if offset else "left")
        cell.border = BOX


def section(ws, row, label, last_col):
    for col in range(1, last_col + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = SECTION_FILL
        cell.border = BOX
    ws.cell(row=row, column=1, value=label).font = BOLD
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)


def widths(ws, values):
    for index, width in enumerate(values, start=1):
        ws.column_dimensions[get_column_letter(index)].width = width


def as_date(value) -> date | str:
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except ValueError:
        return str(value)


def build_overview(wb, assumptions, source: Path):
    ws = wb.active
    ws.title = "Overview"
    ws.sheet_view.showGridLines = False
    widths(ws, [30, 90])
    ws["A1"].value = "Data centre demand model: scenario assumptions"
    ws["A1"].font = TITLE
    rows = [
        ("Source file", str(source)),
        ("Last committed", git_info(source)),
        ("Exported", date.today().isoformat()),
        ("Version", str(assumptions.get("version", ""))),
        ("Purpose", "Read-only view of the assumptions JSON. To change a number, edit the JSON and export again; edits made here do not feed the model."),
        ("Model note", assumptions.get("notes", "")),
    ]
    for offset, (label, value) in enumerate(rows, start=3):
        put(ws, f"A{offset}", label, BOLD, align=WRAP)
        put(ws, f"B{offset}", value, BODY, align=WRAP)
    row = 3 + len(rows) + 1
    ws[f"A{row}"].value = "Sheets"
    ws[f"A{row}"].font = BOLD
    guide = [
        ("Scenarios", "Side by side: utilisation, PUE, probabilities by status, timing and ramp length for low, medium and high."),
        ("Ramp-up", "The year-by-year share of mature load reached after a project starts, for older and newer capacity."),
        ("Development", "How undated Development projects are weighted and timed: maturity probability, delay and the spread across years."),
        ("Operator segments", "Operator name to market segment. No scenario uses segment ramps yet, so this has no effect on the numbers."),
        ("Capacity phases", "Every build phase in data/capacity_phases.csv, including the 3 Dec 2026 Construction audit, with how each is weighted and timed."),
        ("Project overrides", "Every project with a manual override (capacity, basis, dates, maturity, segment, network), with notes and evidence."),
        ("Glossary", "Each JSON parameter in plain words."),
    ]
    for offset, (name, text) in enumerate(guide, start=row + 1):
        put(ws, f"A{offset}", name, BODY)
        put(ws, f"B{offset}", text, BODY, align=WRAP)
    row = row + len(guide) + 2
    ws[f"A{row}"].value = "Colour key"
    ws[f"A{row}"].font = BOLD
    put(ws, f"A{row + 1}", "Blue text", INPUT)
    put(ws, f"B{row + 1}", "A value copied from the JSON.", BODY)
    put(ws, f"A{row + 2}", "Black text", FORMULA)
    put(ws, f"B{row + 2}", "A formula in this workbook (for example years to full ramp).", BODY)
    put(ws, f"A{row + 3}", "Green text", CROSS)
    put(ws, f"B{row + 3}", "A link to a number on another sheet.", BODY)
    put(ws, f"A{row + 4}", "Yellow fill", BODY, fill=FLAG_FILL)
    put(ws, f"B{row + 4}", "A default the forecast applies that is not in the JSON, or a value the forecast does not read.", BODY)
    for r in range(3, row + 5):
        ws.row_dimensions[r].height = None


def build_ramp(wb, assumptions):
    ws = wb.create_sheet("Ramp-up")
    scenarios = assumptions["scenarios"]
    def straight_line_averages(years):
        """Average share in each operating year of a straight-line ramp (0% -> 100% over ``years``)."""
        def integral(t):
            return t * t / (2 * years) if t <= years else years / 2 + (t - years)
        return [integral(k) - integral(k - 1) for k in range(1, math.ceil(years) + 1)]

    longest = max(
        max(len(s["ramp_up"]), len(s.get("ramp_up_new") or []), len(s.get("ramp_up_future") or []),
            len(straight_line_averages(s["ramp_up_future_years"])) if s.get("ramp_up_future_years") else 0)
        for s in scenarios.values()
    )
    ws["A1"].value = "Ramp-up: share of mature load reached in each financial year after a project starts"
    ws["A1"].font = TITLE
    ws["A2"].value = ("Each year column is the average share of mature load over that operating year (year 1 = the first 12 "
                      "months after the start date). Future capacity is a straight line: 0% at the start, 100% exactly N years "
                      "later, so it is k/N at the end of year k (shown here as yearly averages). After the last year the final "
                      "value holds. Mature load is utilisation x rated capacity.")
    ws["A2"].font = MUTED
    header(ws, 4, ["Scenario", "Capacity", "Years to full"] + [f"Year {i}" for i in range(1, longest + 1)])
    refs: dict[tuple[str, str], str] = {}
    row = 5
    for name in SCENARIOS:
        scenario = scenarios[name]
        for kind, key in (("Older capacity", "ramp_up"), ("Newer capacity", "ramp_up_new"),
                          ("Future capacity", "ramp_up_future")):
            ramp = scenario.get(key)
            straight = key == "ramp_up_future" and scenario.get("ramp_up_future_years")
            if straight:
                put(ws, f"A{row}", LABELS[name], BOLD)
                put(ws, f"B{row}", kind + " (straight line)", BODY)
                put(ws, f"C{row}", scenario["ramp_up_future_years"], INPUT, INT_YEARS, align=CENTER)
                for offset, value in enumerate(straight_line_averages(scenario["ramp_up_future_years"])):
                    put(ws, f"{get_column_letter(4 + offset)}{row}", value, FORMULA, PCT, align=CENTER)
                refs[(name, key)] = f"'Ramp-up'!$C${row}"
                row += 1
                continue
            if not ramp:
                continue
            put(ws, f"A{row}", LABELS[name], BOLD)
            put(ws, f"B{row}", kind, BODY)
            last = get_column_letter(3 + len(ramp))
            put(ws, f"C{row}", f"=COUNT(D{row}:{last}{row})", FORMULA, INT_YEARS, align=CENTER)
            for offset, value in enumerate(ramp):
                put(ws, f"{get_column_letter(4 + offset)}{row}", value, INPUT, PCT, align=CENTER)
            refs[(name, key)] = f"'Ramp-up'!$C${row}"
            row += 1
    row += 1
    windows = max(len(s.get("ramp_speed_schedule") or []) for s in scenarios.values())
    speed_head = []
    for i in range(1, windows + 1):
        speed_head += [f"Pace {i} from", f"Pace {i}"]
    header(ws, row, ["Scenario", "Newer from", "Future from", "Pace: capacity before"] + speed_head)
    for offset, name in enumerate(SCENARIOS, start=1):
        scenario = scenarios[name]
        r = row + offset
        put(ws, f"A{r}", LABELS[name], BODY)
        for col, key in (("B", "ramp_up_new_from"), ("C", "ramp_up_future_from"), ("D", "ramp_speed_capacity_before")):
            if scenario.get(key):
                put(ws, f"{col}{r}", as_date(scenario[key]), INPUT, "d mmm yyyy", align=CENTER)
        for i, (start, speed) in enumerate(scenario.get("ramp_speed_schedule") or []):
            put(ws, f"{get_column_letter(5 + 2 * i)}{r}", as_date(start), INPUT, "d mmm yyyy", align=CENTER)
            put(ws, f"{get_column_letter(6 + 2 * i)}{r}", speed, INPUT, RATIO, align=CENTER)
    ws[f"A{row + 5}"].value = ("Each tranche uses the ramp for its first-load date: future from its date, else newer, else older. "
                               "Older capacity also covers Operating projects with no commissioning date. "
                               "Fill pace: capacity first loaded before the 'capacity before' date moves along its own ramp at each "
                               "pace from that pace's date until the next one (elapsed time = time since start + (pace - 1) x time "
                               "in each window); mature load is unchanged. Pace 1 is fitted to AEMO metered load and is the same in "
                               "every scenario; pace 2 is the scenario's.")
    ws[f"A{row + 5}"].font = MUTED
    widths(ws, [14, 16, 14] + [9] * longest)
    ws.freeze_panes = "D5"
    return refs


def build_development(wb, assumptions):
    ws = wb.create_sheet("Development")
    scenarios = assumptions["scenarios"]
    ws["A1"].value = "Development-stage projects: probability, delay and spread"
    ws["A1"].font = TITLE
    ws["A2"].value = ("A Development project is built with the probability for its maturity rating. Its start is the "
                      "Development timing (Scenarios sheet) plus the delay for its rating. The spread is off ([1.0]: all "
                      "capacity starts in one year, as in Oxford's method); the ramp is the only build-out mechanism. "
                      "Maturity comes from the manual override, else from the DA status. Planned phases of "
                      "Construction campuses (Capacity phases sheet) use the same probabilities and, if undated, timing.")
    ws["A2"].font = MUTED
    widths(ws, [26, 14, 14, 14, 14, 14, 14, 14])

    row = 4
    section(ws, row, "DA status maps to maturity rating", 4)
    header(ws, row + 1, ["DA status", "Maturity"])
    row += 2
    for status, rating in assumptions["da_status_maturity"].items():
        put(ws, f"A{row}", status, BODY)
        put(ws, f"B{row}", rating, INPUT)
        row += 1

    row += 1
    section(ws, row, "Probability the project is built", 4)
    header(ws, row + 1, ["Maturity", *(LABELS[n] for n in SCENARIOS)])
    row += 2
    for rating in MATURITY:
        put(ws, f"A{row}", rating.capitalize(), BODY)
        for col, name in zip("BCD", SCENARIOS):
            put(ws, f"{col}{row}", scenarios[name]["maturity_probability"][rating], INPUT, PCT, align=CENTER)
        row += 1
    ws[f"A{row}"].value = ("Oxford Economics' median completion for connection requests is 28%; "
                           "'advanced' sits close to it in medium.")
    ws[f"A{row}"].font = MUTED
    row += 1

    row += 1
    section(ws, row, "Extra delay after the Development timing (years)", 4)
    header(ws, row + 1, ["Maturity", *(LABELS[n] for n in SCENARIOS)])
    row += 2
    for rating in MATURITY:
        put(ws, f"A{row}", rating.capitalize(), BODY)
        for col, name in zip("BCD", SCENARIOS):
            put(ws, f"{col}{row}", scenarios[name]["maturity_delay_years"][rating], INPUT, INT_YEARS, align=CENTER)
        row += 1

    row += 1
    longest = max(len(s["development_spread"]) for s in scenarios.values())
    section(ws, row, "Spread (off; kept for reference): share of capacity landing in each year after its start", 3 + longest)
    header(ws, row + 1, ["Scenario", "Total (check)", *[f"Year {i}" for i in range(longest)]])
    row += 2
    for name in SCENARIOS:
        weights = scenarios[name]["development_spread"]
        put(ws, f"A{row}", LABELS[name], BOLD)
        last = get_column_letter(2 + len(weights))
        put(ws, f"B{row}", f"=SUM(C{row}:{last}{row})", FORMULA, PCT1, align=CENTER)
        for offset, weight in enumerate(weights):
            put(ws, f"{get_column_letter(3 + offset)}{row}", weight, INPUT, PCT1, align=CENTER)
        row += 1
    ws[f"A{row}"].value = ("Weights are per project, not for the whole pipeline. 'Year 0' is the start year after delay. "
                           "Totals are normalised by the model, so they need not be exactly 100%.")
    ws[f"A{row}"].font = MUTED
    ws.freeze_panes = "A4"


def build_scenarios(wb, assumptions, ramp_refs):
    ws = wb.create_sheet("Scenarios", 1)
    scenarios = assumptions["scenarios"]
    ws["A1"].value = "Scenario assumptions"
    ws["A1"].font = TITLE
    ws["A2"].value = "Blue values are copied from the JSON. Meaning and basis are on the right."
    ws["A2"].font = MUTED
    header(ws, 4, ["Parameter", "JSON key", "Low", "Medium", "High", "Meaning", "Basis"])
    last_col = 7
    row = 5

    def line(label, key, values, fmt, meaning="", basis="", fonts=None, fill=None):
        nonlocal row
        put(ws, f"A{row}", label, BODY, fill=fill, align=WRAP)
        put(ws, f"B{row}", key, MUTED, fill=fill, align=WRAP)
        for index, (col, value) in enumerate(zip("CDE", values)):
            font = fonts[index] if fonts else INPUT
            put(ws, f"{col}{row}", value, font, fmt, fill=fill, align=CENTER)
        put(ws, f"F{row}", meaning, BODY, fill=fill, align=WRAP)
        put(ws, f"G{row}", basis, BODY, fill=fill, align=WRAP)
        row += 1

    units = assumptions.get("units", {})
    section(ws, row, "Demand per MW of capacity", last_col)
    row += 1
    line("Utilisation, existing capacity", "utilization", [scenarios[n]["utilization"] for n in SCENARIOS], PCT,
         units.get("utilization", ""), BASIS["utilization"])
    line("Utilisation, new capacity", "utilization_new",
         [scenarios[n].get("utilization_new", scenarios[n]["utilization"]) for n in SCENARIOS], PCT,
         units.get("utilization_new", ""), BASIS["utilization_new"])
    line("New-capacity utilisation from", "utilization_new_from",
         [as_date(scenarios[n].get("utilization_new_from", "")) for n in SCENARIOS], "d mmm yyyy",
         units.get("utilization_new_from", ""), "First month after the last metered financial year (FY26).")
    line("PUE", "pue", [scenarios[n]["pue"] for n in SCENARIOS], RATIO, units.get("pue", ""), BASIS["pue"])

    section(ws, row, "Ramp-up (how fast new load builds to mature load)", last_col)
    row += 1
    line("Older capacity: years to full", "ramp_up (length)",
         [f"={ramp_refs[(n, 'ramp_up')]}" for n in SCENARIOS], INT_YEARS,
         "Number of years in the ramp. Each share is the average over an operating year from the start date; monthly, a linear N-year ramp reaches full load N - 0.5 years in. The shares are on the Ramp-up sheet.",
         BASIS["ramp_old_years"], fonts=[CROSS] * 3)
    line("Newer capacity: years to full", "ramp_up_new (length)",
         [f"={ramp_refs[(n, 'ramp_up_new')]}" for n in SCENARIOS], INT_YEARS,
         "Used for capacity commissioned on or after the date below.", BASIS["ramp_new_years"], fonts=[CROSS] * 3)
    line("Newer capacity starts from", "ramp_up_new_from",
         [as_date(scenarios[n].get("ramp_up_new_from", "")) for n in SCENARIOS], "d mmm yyyy",
         units.get("ramp_up_new_from", ""), BASIS["ramp_new_from"])
    line("Future capacity: years to full", "ramp_up_future_years",
         [f"={ramp_refs[(n, 'ramp_up_future')]}" if (n, 'ramp_up_future') in ramp_refs else "not set"
          for n in SCENARIOS], INT_YEARS,
         "Used for capacity commissioned on or after the date below (takes precedence over the newer ramp).",
         BASIS["ramp_future_years"], fonts=[CROSS] * 3)
    line("Future capacity starts from", "ramp_up_future_from",
         [as_date(scenarios[n].get("ramp_up_future_from", "")) for n in SCENARIOS], "d mmm yyyy",
         units.get("ramp_up_future_from", ""), BASIS["ramp_future_from"])
    def pace(n, i):
        schedule = scenarios[n].get("ramp_speed_schedule") or []
        return schedule[i] if i < len(schedule) else ["", 1.0]

    line("Fill pace, metered period (capacity already loaded)", "ramp_speed_schedule[0]",
         [pace(n, 0)[1] for n in SCENARIOS], RATIO,
         units.get("ramp_speed_schedule", ""), BASIS["ramp_speed_metered"])
    line("Metered pace applies from", "ramp_speed_schedule[0] date",
         [as_date(pace(n, 0)[0]) for n in SCENARIOS], "d mmm yyyy", "", BASIS["ramp_speed_metered"])
    line("Fill pace, scenario (capacity already loaded)", "ramp_speed_schedule[1]",
         [pace(n, 1)[1] for n in SCENARIOS], RATIO, "", BASIS["ramp_speed_scenario"])
    line("Scenario pace applies from", "ramp_speed_schedule[1] date",
         [as_date(pace(n, 1)[0]) for n in SCENARIOS], "d mmm yyyy", "", BASIS["ramp_speed_scenario"])
    line("Fill pace covers capacity first loaded before", "ramp_speed_capacity_before",
         [as_date(scenarios[n].get("ramp_speed_capacity_before", "")) for n in SCENARIOS], "d mmm yyyy",
         units.get("ramp_speed_capacity_before", ""), "")
    line("Ramp by segment", "ramp_up_by_segment",
         [", ".join(sorted(scenarios[n].get("ramp_up_by_segment") or {})) or "not set" for n in SCENARIOS], None,
         units.get("ramp_up_by_segment", ""), "Built but dormant: no scenario sets it, so segments do not change demand.",
         fonts=[MUTED] * 3, fill=FLAG_FILL)

    section(ws, row, "Probability the capacity is built, by status", last_col)
    row += 1
    for status in ("Operating", "Commissioning", "Construction"):
        line(status, f"status_probability.{status}",
             [scenarios[n]["status_probability"][status] for n in SCENARIOS], PCT,
             "", BASIS["status_probability"] if status == "Construction" else "")
    line("Any other status", "project_probability", [scenarios[n]["project_probability"] for n in SCENARIOS], PCT,
         "Fallback probability.", BASIS["project_probability"])
    line("Development", "maturity_probability", ["Development sheet"] * 3, None,
         "Weighted by maturity rating instead of a single number. Planned phases of Construction campuses use these too.", "Low and high: x0.6 of the earlier set (3 Dec 2026, after the Construction audit). Medium re-graded 3 Dec 2026 (later): advanced 0.28 = Oxford 2026 median progression probability; in assessment 0.10; not lodged 0.04 (Oxford: very early projects most likely withdrawn; also carries policy risk). Medium FY30 15.47 (ESOO Step Change 15.45), FY36 36.8.",
         fonts=[MUTED] * 3)

    section(ws, row, "Timing (years after the snapshot date)", last_col)
    row += 1

    def timing(status):
        out = []
        for n in SCENARIOS:
            value = scenarios[n]["status_timing_years"][status]
            out.append("already running" if value == "operating" else "excluded" if value is None else value)
        return out

    for status, basis in (("Operating", ""), ("Commissioning", ""), ("Construction", ""),
                          ("Development", BASIS["status_timing"]),
                          ("Abandoned", "Excluded from the forecast."),
                          ("Decommissioned", "Excluded from the forecast.")):
        values = timing(status)
        cell_fmt = INT_YEARS
        line(status, f"status_timing_years.{status}", values, cell_fmt, "", basis)
    line("Dated Construction phases moved by (months)", "construction_shift_months",
         [scenarios[n].get("construction_shift_months", 0) for n in SCENARIOS], "0",
         units.get("construction_shift_months", ""), BASIS["construction_shift"])
    line("Only phases dated from", "construction_shift_from",
         [as_date(scenarios[n].get("construction_shift_from", "")) for n in SCENARIOS], "d mmm yyyy",
         units.get("construction_shift_from", ""), "")
    line("DA approval time (default)", "da_approval_years", [1.5] * 3, YEARS,
         "Years from DA submission to approval, when only a submission date is known.", BASIS["da_defaults"],
         fonts=[MUTED] * 3, fill=FLAG_FILL)
    line("Build time (default)", "build_years", [2] * 3, YEARS,
         "Years from DA approval to commissioning.", "", fonts=[MUTED] * 3, fill=FLAG_FILL)

    section(ws, row, "Rules fixed in code (not in the JSON)", last_col)
    row += 1
    fixed = [
        ("Time step", "monthly", "calendar month", None,
         "Demand is calculated for each month from each start date; MWh = average MW x hours in the month (leap years included). A financial year is the sum of its months.",
         "monthly_totals.csv gives NEM and each region by month and scenario, for the 3-year medium-term model."),
        ("IT-load capacity", "capacity basis", "x PUE", None,
         "Capacity recorded as IT load is multiplied by PUE to give facility load; facility-load capacity is used as is.",
         "Basis per project comes from capacity_basis in the overrides (see Project overrides), else Renewmap fields."),
        ("Unknown capacity basis", "capacity basis", "facility", None,
         "Capacity with no recorded basis is treated as facility load and flagged for review.", ""),
        ("Average demand", "formula", "MW x util x ramp x prob", None,
         "Facility MW x utilisation x ramp share x probability = average MW in a month.", ""),
        ("Phases", "capacity_phases.csv", "per phase", None,
         "Each phase ramps from its own date. Built = Operating; under construction = Construction probability and timing; planned = Development maturity probability and, if undated, Development timing. A planned phase's own maturity (e.g. an expansion not yet lodged) replaces the project's. MW not covered by phases becomes a planned remainder.",
         "See the Capacity phases sheet."),
        ("Project status", "manual_overrides.csv", "not overridable", None,
         "project_status in the overrides file is context only. To treat a Construction project as Development, add an undated planned phase for its capacity.", ""),
    ]
    for label, key, value, fmt, meaning, basis in fixed:
        line(label, key, [value] * 3, fmt, meaning, basis, fonts=[MUTED] * 3, fill=FLAG_FILL)

    widths(ws, [32, 30, 18, 18, 18, 52, 60])
    ws.freeze_panes = "C5"
    for r in range(5, row):
        ws.row_dimensions[r].height = None


def build_segments(wb, assumptions):
    ws = wb.create_sheet("Operator segments")
    ws["A1"].value = "Operator to market segment"
    ws["A1"].font = TITLE
    ws["A2"].value = assumptions.get("units", {}).get("segment_by_operator", "")
    ws["A2"].font = MUTED
    ws["A2"].alignment = WRAP
    ws.merge_cells("A2:C2")
    ws.row_dimensions[2].height = 55
    ws["A3"].value = ("No scenario sets ramp_up_by_segment, so a segment does not change demand today. "
                      "It is reported per project in forecast.json.")
    ws["A3"].font = MUTED
    header(ws, 5, ["Order", "Operator phrase", "Segment"])
    for index, (phrase, segment) in enumerate(assumptions["segment_by_operator"].items(), start=1):
        put(ws, f"A{5 + index}", index, BODY, align=CENTER)
        put(ws, f"B{5 + index}", phrase, INPUT)
        put(ws, f"C{5 + index}", segment, INPUT)
    widths(ws, [10, 30, 16])
    ws.freeze_panes = "A6"
    ws.auto_filter.ref = f"A5:C{5 + len(assumptions['segment_by_operator'])}"


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def table_sheet(wb, name, title, note, columns, rows, col_widths, wrap_cols=()):
    """A plain filterable table: columns is [(header, key, font, number format)]."""
    ws = wb.create_sheet(name)
    ws["A1"].value = title
    ws["A1"].font = TITLE
    ws["A2"].value = note
    ws["A2"].font = MUTED
    ws["A2"].alignment = WRAP
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=min(len(columns), 8))
    ws.row_dimensions[2].height = 45
    header(ws, 4, [c[0] for c in columns])
    for r, record in enumerate(rows, start=5):
        for c, (_, key, font, fmt) in enumerate(columns, start=1):
            value = record.get(key, "")
            if fmt and value not in ("", None):
                try:
                    value = float(value)
                except ValueError:
                    pass
            put(ws, f"{get_column_letter(c)}{r}", value, font, fmt, align=WRAP if key in wrap_cols else None)
    widths(ws, col_widths)
    ws.freeze_panes = "B5"
    ws.auto_filter.ref = f"A4:{get_column_letter(len(columns))}{4 + len(rows)}"
    return ws


PHASE_WEIGHTING = {"built": "Operating (1.0)", "under construction": "Construction probability",
                   "planned": "Development maturity probability"}


def build_phases(wb, path: Path):
    rows = read_csv(path)
    for row in rows:
        status = (row.get("status") or "").casefold()
        row["weighted_as"] = PHASE_WEIGHTING.get(status, "")
        if row.get("maturity"):
            row["weighted_as"] += f" (own rating: {row['maturity']})"
        row["timing"] = row.get("first_operation_date") or (
            "Development timing" if status == "planned" else "Construction timing")
    columns = [
        ("Project", "project_name", BODY, None), ("Phase", "phase", INPUT, None),
        ("MW", "capacity_mw", INPUT, "0.0"), ("First operation", "first_operation_date", INPUT, None),
        ("Status", "status", INPUT, None), ("Maturity", "maturity", INPUT, None),
        ("Weighted as", "weighted_as", FORMULA, None),
        ("Timed from", "timing", FORMULA, None), ("Confidence", "confidence", INPUT, None),
        ("Source", "source", BODY, None), ("Notes", "notes", BODY, None), ("Project ID", "project_id", MUTED, None),
    ]
    table_sheet(wb, "Capacity phases", f"Capacity phases ({path}; last commit {git_info(path)})",
                "One row per build phase; phase MW are in the project's load basis (IT or facility). Rows from the "
                "3 Dec 2026 Construction audit say so in Notes. 'Weighted as' and 'Timed from' restate the rule in "
                "code; they are not inputs.",
                columns, rows, [34, 30, 9, 14, 18, 11, 30, 20, 11, 40, 90, 38], wrap_cols=("notes", "source"))


def build_overrides(wb, path: Path):
    from manual_overrides import OVERRIDE_FIELDS

    rows = [r for r in read_csv(path) if any((r.get(k) or "").strip() for k in OVERRIDE_FIELDS)]
    keys = [k for k in OVERRIDE_FIELDS if any((r.get(k) or "").strip() for r in rows)]
    columns = [("Project", "project_name", BODY, None), ("Renewmap status", "project_status", MUTED, None),
               ("DA status", "da_status", MUTED, None)]
    columns += [(k, k, INPUT, "0.0" if k == "capacity_mw" else None) for k in keys]
    columns += [("Notes", "notes", BODY, None), ("Basis confidence", "basis_confidence", BODY, None),
                ("Basis evidence", "basis_evidence", BODY, None), ("Project ID", "project_id", MUTED, None)]
    table_sheet(wb, "Project overrides", f"Manual project overrides ({path}; last commit {git_info(path)})",
                f"{len(rows)} projects with at least one applied override value (blue columns). Renewmap status and "
                "DA status are context only and are not applied. Basis confidence and evidence are recorded, never applied.",
                columns, rows, [34, 14, 13] + [14] * len(keys) + [70, 14, 70, 38],
                wrap_cols=("notes", "basis_evidence"))


def build_glossary(wb, assumptions):
    ws = wb.create_sheet("Glossary")
    ws["A1"].value = "Glossary of JSON parameters"
    ws["A1"].font = TITLE
    header(ws, 3, ["JSON key", "Meaning"])
    for index, (key, text) in enumerate(assumptions.get("units", {}).items(), start=4):
        put(ws, f"A{index}", key, BOLD, align=WRAP)
        put(ws, f"B{index}", text, BODY, align=WRAP)
    widths(ws, [28, 110])
    ws.freeze_panes = "A4"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--assumptions", type=Path, default=ASSUMPTIONS)
    parser.add_argument("--output", type=Path, default=Path("outputs/scenario_assumptions.xlsx"))
    args = parser.parse_args()
    assumptions = json.loads(args.assumptions.read_text(encoding="utf-8"))
    wb = Workbook()
    build_overview(wb, assumptions, args.assumptions)
    refs = build_ramp(wb, assumptions)
    build_development(wb, assumptions)
    build_scenarios(wb, assumptions, refs)
    build_segments(wb, assumptions)
    build_phases(wb, PHASES)
    build_overrides(wb, OVERRIDES)
    build_glossary(wb, assumptions)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    wb.save(args.output)
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
