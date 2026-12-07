"""Explain what drives the forecast: demand by pipeline block, largest projects
and one-at-a-time sensitivities.

Runs the real forecast, so every number follows the current assumptions file.
Writes ``forecast_drivers.xlsx`` and ``forecast_sensitivity.png`` to the output
directory. The sensitivities change one assumption of the medium scenario at a
time and report NEM demand in FY26, FY30 and FY36.

    python build_driver_analysis.py SNAPSHOT --output-dir outputs
"""

from __future__ import annotations

import argparse
import copy
import json
from collections import defaultdict
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from manual_overrides import apply_overrides, load_overrides
from renewmap_forecast import (
    ASSUMPTIONS_FILE, build_forecast, load_assumptions, load_snapshot, snapshot_as_of,
    stable_identity,
)

YEARS = (2026, 2030, 2036)
SCENARIOS = ("low", "medium", "high")
BLOCKS = (
    ("Operating", "Operating (existing fleet)"),
    ("Commissioning", "Commissioning"),
    ("Construction", "Construction"),
    ("Development: advanced", "Development: advanced"),
    ("Development: progressing", "Development: progressing"),
    ("Development: early", "Development: early"),
    ("Development: stalled", "Development: stalled"),
)


def case_names(case_name: str) -> tuple[str, str]:
    """Lower and upper case labels; listed names first, else split 'Prefix a / b unit'."""
    if case_name in CASE_NAMES:
        return CASE_NAMES[case_name]
    import re
    match = re.fullmatch(r"(.*?)(\S+) / (\S+)(.*)", case_name)
    if not match:
        return case_name, case_name
    prefix, low, high, unit = match.groups()
    return f"{prefix}{low}{unit}", f"{prefix}{high}{unit}"


CASE_NAMES = {
    "Existing utilisation 45% / 55%": ("Existing utilisation 45%", "Existing utilisation 55%"),
    "New-capacity utilisation 45% / 60%": ("New-capacity utilisation 45%", "New-capacity utilisation 60%"),
    "New-capacity PUE 1.25 / 1.45 (liquid cooling / water-constrained dry cooling)": (
        "New capacity 1.25 (liquid cooling)", "New capacity 1.45 (dry cooling, water limits)"),
    "PUE 1.25 / 1.45 (IT-load capacity only)": ("PUE 1.25", "PUE 1.45"),
    "Newer ramp 5 / 7 years (Oxford mean 7.1)": ("Newer ramp 5 years", "Newer ramp 7 years (Oxford mean 7.1)"),
    "Newer cut-off 1 Jul 2020 / 1 Jul 2025": ("Cut-off 1 Jul 2020", "Cut-off 1 Jul 2025"),
    "Undated Construction starts 0 / 2 years out": ("Starts now (0 years)", "Starts in 2 years"),
    "Construction probability 80% / 100%": ("Probability 80%", "Probability 100%"),
    "Development probabilities x0.5 / x1.5": ("Probabilities x0.5", "Probabilities x1.5"),
    "Development starts 1 year earlier / later": ("1 year earlier", "1 year later"),
    "Maturity delay none / +1 year each": ("No maturity delay", "Delay +1 year each"),
    "Spread over 4 / 6 equal years": ("Spread over 4 years", "Spread over 6 years"),
}


def linear_ramp(years: int) -> list[float]:
    return [round(i / years, 4) for i in range(1, years + 1)]


def block_of(project: dict) -> str:
    status = project["status"]
    if status == "Development":
        return "Development: " + (project.get("maturity") or "unrated")
    return status


def run(payload, assumptions, as_of, overrides=None, phases=None):
    kwargs = {}
    if overrides is not None:
        kwargs["overrides_path"] = overrides
    if phases is not None:
        kwargs["phases_path"] = phases
    return build_forecast(payload, assumptions, min(YEARS), max(YEARS), as_of=as_of, **kwargs)


def nem_twh(forecast, scenario="medium") -> dict[int, float]:
    totals = forecast["annual_totals"][scenario]
    out = {}
    for year in YEARS:
        row = totals.get(year) or totals.get(str(year))
        out[year] = row["annual_demand_mwh"] / 1e6
    return out


def only_medium(assumptions):
    clone = copy.deepcopy(assumptions)
    clone["scenarios"] = {"medium": clone["scenarios"]["medium"]}
    return clone


def sensitivities(base):
    """(group, label, low change, high change) as functions that edit a medium scenario."""
    medium = base["scenarios"]["medium"]
    dev_p = medium["maturity_probability"]

    def setter(key, value):
        def apply(s):
            s[key] = value
        return apply

    def scale_dev(k):
        def apply(s):
            s["maturity_probability"] = {m: min(1.0, v * k) for m, v in dev_p.items()}
        return apply

    def status_prob(name, value):
        def apply(s):
            s["status_probability"] = {**s["status_probability"], name: value}
        return apply

    def timing(name, value):
        def apply(s):
            s["status_timing_years"] = {**s["status_timing_years"], name: value}
        return apply

    def delay(extra):
        def apply(s):
            s["maturity_delay_years"] = {m: max(0, v + extra) for m, v in s["maturity_delay_years"].items()}
        return apply

    def no_delay(s):
        s["maturity_delay_years"] = {m: 0 for m in s["maturity_delay_years"]}

    def ramp_old(years):
        def apply(s):
            s["ramp_up"] = linear_ramp(years)
        return apply

    def ramp_new(years):
        def apply(s):
            s["ramp_up_new"] = linear_ramp(years)
        return apply

    def ramp_future(years):
        def apply(s):
            s.pop("ramp_up_future", None)
            s["ramp_up_future_years"] = years
        return apply

    def pace(index, value):
        """Change entry ``index`` of the fill-pace schedule (0 metered, 1 scenario)."""
        def apply(s):
            schedule = [list(entry) for entry in s["ramp_speed_schedule"]]
            schedule[index][1] = value
            s["ramp_speed_schedule"] = schedule
        return apply

    def construction_shift(months):
        def apply(s):
            s["construction_shift_months"] = months
            s["construction_shift_from"] = s.get("construction_shift_from") or "2026-10-01"
        return apply

    def new_pue(value):
        def apply(s):
            s["pue_new"] = value
            s["pue_new_from"] = s.get("utilization_new_from") or "2026-07-01"
        return apply

    def spread(weights):
        def apply(s):
            s["development_spread"] = weights
        return apply

    util, pue = medium["utilization"], medium["pue"]
    util_new = medium.get("utilization_new", util)
    older = len(medium["ramp_up"])
    return [
        ("Demand per MW", f"Existing-capacity utilisation {util:.0%} (base)",
         "Existing utilisation 45% / 55%",
         setter("utilization", 0.45), setter("utilization", 0.55)),
        ("Demand per MW", f"New-capacity utilisation {util_new:.0%} (base)",
         "New-capacity utilisation 45% / 60%",
         setter("utilization_new", 0.45), setter("utilization_new", 0.60)),
        ("Demand per MW", f"PUE {pue} (base)", "PUE 1.25 / 1.45 (IT-load capacity only)",
         setter("pue", 1.25), setter("pue", 1.45)),
        ("Demand per MW", f"New-capacity PUE {pue} (base)",
         "New-capacity PUE 1.25 / 1.45 (liquid cooling / water-constrained dry cooling)",
         new_pue(1.25), new_pue(1.45)),
        ("Ramp-up", f"Older capacity {older} years (base)",
         f"Older ramp {older - 1} / {older + 1} years",
         ramp_old(older - 1), ramp_old(older + 1)),
        ("Ramp-up", f"Newer capacity (FY23-26) {len(medium['ramp_up_new'])} years (base)",
         "Newer ramp 5 / 7 years (FY23-26 capacity)",
         ramp_new(5), ramp_new(7)),
        ("Ramp-up", f"Future capacity (from FY27) {medium.get('ramp_up_future_years') or len(medium['ramp_up_new']):g} years (base)",
         "Future ramp 5 / 7 years (Oxford mean 7.1)",
         ramp_future(5), ramp_future(7)),
        ("Ramp-up", f"Metered fill pace {medium['ramp_speed_schedule'][0][1]} from Oct 2025 (base)",
         "Metered fill pace (AEMO QED fit range) 2.4 / 2.0",
         pace(0, 2.4), pace(0, 2.0)),
        ("Ramp-up", f"Fill pace from Oct 2026 {medium['ramp_speed_schedule'][1][1]} (base)",
         "Fill pace from Oct 2026 (high, low values) 3.3 / 0.5",
         pace(1, 3.3), pace(1, 0.5)),
        ("Construction block", "Dated Construction phases as recorded (base)",
         "Dated Construction phases moved by months -6 / +12",
         construction_shift(-6), construction_shift(12)),
        ("Ramp-up", f"Newer-capacity cut-off {medium['ramp_up_new_from']} (base)", "Newer cut-off 1 Jul 2020 / 1 Jul 2025",
         setter("ramp_up_new_from", "2020-07-01"), setter("ramp_up_new_from", "2025-07-01")),
        ("Construction block", f"Construction timing {medium['status_timing_years']['Construction']} yr (base)",
         "Undated Construction starts 0 / 2 years out", timing("Construction", 0), timing("Construction", 2)),
        ("Construction block", f"Construction probability {medium['status_probability']['Construction']:.0%} (base)",
         "Construction probability 80% / 100%", status_prob("Construction", 0.8), status_prob("Construction", 1.0)),
        ("Development block", "Development probabilities (base)", "Development probabilities x0.5 / x1.5",
         scale_dev(0.5), scale_dev(1.5)),
        ("Development block", f"Development timing {medium['status_timing_years']['Development']} yrs (base)",
         "Development starts 1 year earlier / later",
         timing("Development", medium["status_timing_years"]["Development"] - 1),
         timing("Development", medium["status_timing_years"]["Development"] + 1)),
        ("Development block", "Maturity delay 0/1/2/3 yrs (base)", "Maturity delay none / +1 year each",
         no_delay, delay(1)),
        ("Development block", "Spread off (base)", "Spread over 4 / 6 equal years",
         spread([0.25] * 4), spread([1 / 6] * 6)),
    ]


# ---------------------------------------------------------------- Excel helpers
FONT = "Arial"
BODY = Font(name=FONT, size=10)
BOLD = Font(name=FONT, size=10, bold=True)
TITLE = Font(name=FONT, size=14, bold=True)
MUTED = Font(name=FONT, size=10, italic=True, color="7F7F7F")
HEAD = Font(name=FONT, size=10, bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", start_color="1F3864")
BASE_FILL = PatternFill("solid", start_color="D9E2F3")
FLAG_FILL = PatternFill("solid", start_color="FFF2CC")
THIN = Side(style="thin", color="D9D9D9")
BOX = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="top")
TWH = "0.0"
TWH2 = "0.00"
PCT = "0%"
SIGNED = '+0.0;-0.0;0.0'
SIGNED_PCT = '+0%;-0%;0%'


def put(ws, ref, value, font=BODY, fmt=None, fill=None, align=None):
    cell = ws[ref]
    cell.value = value
    cell.font = font
    cell.border = BOX
    if fmt:
        cell.number_format = fmt
    if fill:
        cell.fill = fill
    if align:
        cell.alignment = align
    return cell


def head(ws, row, labels, col=1):
    for i, label in enumerate(labels):
        c = ws.cell(row=row, column=col + i, value=label)
        c.font, c.fill, c.border = HEAD, HEAD_FILL, BOX
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="left" if i == 0 else "center")


def widths(ws, values):
    for i, w in enumerate(values, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def fy(year):
    return f"FY{str(year)[-2:]}"


def build_workbook(path, blocks, top, sens, base_nem, snapshot_name, assumptions_name):
    wb = Workbook()

    # ---- What drives it
    ws = wb.active
    ws.title = "What drives it"
    ws["A1"].value = "What drives the forecast: demand by pipeline block"
    ws["A1"].font = TITLE
    ws["A2"].value = (f"TWh per financial year, NEM, from snapshot {snapshot_name}. Operating is the existing fleet still ramping; "
                      "Construction and Commissioning are dated by status; Development is weighted by maturity probability.")
    ws["A2"].font = MUTED
    row = 4
    for scenario in SCENARIOS:
        ws[f"A{row}"].value = scenario.capitalize()
        ws[f"A{row}"].font = BOLD
        head(ws, row + 1, ["Block"] + [fy(y) for y in YEARS] + [f"Share of {fy(YEARS[1])}", f"Share of {fy(YEARS[2])}"])
        first = row + 2
        last = first + len(BLOCKS) - 1
        total_row = last + 1
        for i, (key, label) in enumerate(BLOCKS):
            r = first + i
            put(ws, f"A{r}", label)
            for j, year in enumerate(YEARS):
                put(ws, f"{'BCD'[j]}{r}", round(blocks[scenario][key][year], 4), BODY, TWH2, align=CENTER)
            put(ws, f"E{r}", f"=IF(C${total_row}=0,0,C{r}/C${total_row})", BODY, PCT, align=CENTER)
            put(ws, f"F{r}", f"=IF(D${total_row}=0,0,D{r}/D${total_row})", BODY, PCT, align=CENTER)
        put(ws, f"A{total_row}", "Total", BOLD, fill=BASE_FILL)
        for col in "BCD":
            put(ws, f"{col}{total_row}", f"=SUM({col}{first}:{col}{last})", BOLD, TWH2, BASE_FILL, CENTER)
        put(ws, f"E{total_row}", f"=SUM(E{first}:E{last})", BOLD, PCT, BASE_FILL, CENTER)
        put(ws, f"F{total_row}", f"=SUM(F{first}:F{last})", BOLD, PCT, BASE_FILL, CENTER)
        row = total_row + 3
    widths(ws, [32, 11, 11, 11, 14, 14])

    # ---- Top projects
    ws = wb.create_sheet("Top projects")
    ws["A1"].value = "Largest projects in the medium scenario"
    ws["A1"].font = TITLE
    ws["A2"].value = "Ranked by FY36 demand. Probability is the weight applied (1.0 for built projects)."
    ws["A2"].font = MUTED
    head(ws, 4, ["Rank", "Project", "State", "Status", "Maturity", "Capacity (MW)", "Probability",
                 "FY26 (TWh)", "FY30 (TWh)", "FY36 (TWh)", "Share of NEM FY36", "Cumulative share"])
    first = 5
    last = first + len(top["rows"]) - 1
    for i, p in enumerate(top["rows"]):
        r = first + i
        put(ws, f"A{r}", i + 1, BODY, align=CENTER)
        put(ws, f"B{r}", p["name"])
        put(ws, f"C{r}", p["state"], align=CENTER)
        put(ws, f"D{r}", p["status"])
        put(ws, f"E{r}", p["maturity"] or "", align=CENTER)
        put(ws, f"F{r}", round(p["mw"], 1), BODY, "#,##0", align=CENTER)
        put(ws, f"G{r}", p["probability"], BODY, "0.00", align=CENTER)
        for col, year in zip("HIJ", YEARS):
            put(ws, f"{col}{r}", round(p["twh"][year], 3), BODY, TWH2, align=CENTER)
        put(ws, f"K{r}", f"=J{r}/$J${last + 2}", BODY, PCT, align=CENTER)
        put(ws, f"L{r}", f"=SUM(J${first}:J{r})/$J${last + 2}", BODY, PCT, align=CENTER)
    put(ws, f"B{last + 2}", "NEM total (all projects)", BOLD, fill=BASE_FILL)
    for col, year in zip("HIJ", YEARS):
        put(ws, f"{col}{last + 2}", round(top["total"][year], 3), BOLD, TWH2, BASE_FILL, CENTER)
    widths(ws, [7, 40, 8, 15, 12, 14, 12, 11, 11, 11, 14, 14])
    ws.freeze_panes = "C5"

    # ---- Sensitivities
    ws = wb.create_sheet("Sensitivities", 0)
    ws["A1"].value = "Sensitivities: what moves the medium forecast"
    ws["A1"].font = TITLE
    ws["A2"].value = ("Each row changes one assumption of the medium scenario and re-runs the forecast; everything else stays at the base. "
                      "NEM TWh. Rows are sorted by FY36 swing within each group. Yellow means FY26 moves by more than 5%: "
                      "metered data pins that input, so it cannot move freely without a refit.")
    ws["A2"].font = MUTED
    ws["A2"].alignment = WRAP
    ws.merge_cells("A2:K2")
    ws.row_dimensions[2].height = 42
    head(ws, 4, ["Group", "Change", "Case", fy(YEARS[0]), fy(YEARS[1]), fy(YEARS[2]),
                 f"{fy(YEARS[0])} change", f"{fy(YEARS[1])} change", f"{fy(YEARS[2])} change", f"{fy(YEARS[2])} change %"])
    put(ws, "A5", "Base", BOLD, fill=BASE_FILL)
    put(ws, "B5", "Current assumptions", BOLD, fill=BASE_FILL)
    put(ws, "C5", "Base", BOLD, fill=BASE_FILL, align=CENTER)
    for col, year in zip("DEF", YEARS):
        put(ws, f"{col}5", round(base_nem[year], 3), BOLD, TWH, BASE_FILL, CENTER)
    for col in "GHIJ":
        put(ws, f"{col}5", None, fill=BASE_FILL)
    r = 6
    for entry in sens:
        for case in ("down", "up"):
            res = entry[case]
            pinned = abs(res[YEARS[0]] / base_nem[YEARS[0]] - 1) > 0.05
            fill = FLAG_FILL if pinned else None
            put(ws, f"A{r}", entry["group"], fill=fill)
            put(ws, f"B{r}", entry["label"], fill=fill, align=WRAP)
            put(ws, f"C{r}", entry[f"{case}_name"], fill=fill, align=WRAP)
            for col, year in zip("DEF", YEARS):
                put(ws, f"{col}{r}", round(res[year], 3), BODY, TWH, fill, CENTER)
            for col, src in zip("GHI", "DEF"):
                put(ws, f"{col}{r}", f"={src}{r}-{src}$5", BODY, SIGNED, fill, CENTER)
            put(ws, f"J{r}", f"=I{r}/F$5", BODY, SIGNED_PCT, fill, CENTER)
            r += 1
    widths(ws, [20, 44, 38, 9, 9, 9, 12, 12, 12, 14])
    ws.freeze_panes = "D5"

    # ---- Notes
    ws = wb.create_sheet("Notes")
    ws["A1"].value = "Notes"
    ws["A1"].font = TITLE
    notes = [
        ("Source", f"Snapshot {snapshot_name}; assumptions {assumptions_name}; exported {date.today().isoformat()}."),
        ("What is run", "The real forecast (renewmap_forecast.build_forecast), unchanged, once for the base and once per sensitivity. Only the medium scenario is varied."),
        ("Oxford's method", "Probability x rated MW x ramp x mature load. One rated capacity per project, a single ramp from the start date, no phases and no spread. Our Construction timing, Development timing and maturity delay stand in for start dates Renewmap does not hold."),
        ("Ramp labels", "Newer-capacity ramps are linear over the stated number of years. The base uses 6 years, which is Oxford's median ramp; Oxford's mean is 7.1 years because some ramps run to 15 years."),
        ("Monthly engine", "Demand is calculated by month from each start date; financial years are sums of months. A ramp list gives the average share in each operating year (as in Oxford's annual model), so a linear N-year ramp reaches mature load N - 0.5 years after the start."),
        ("Reading the table", "A large FY36 swing with a small FY26 change means an input that the metered FY25 and FY26 data cannot constrain. Those are the assumptions to defend with evidence other than the fit."),
        ("Limits", "Changes are one at a time, so effects are not additive. Sensitivities show how much each input matters, not how likely it is to be wrong."),
    ]
    for i, (k, v) in enumerate(notes, start=3):
        put(ws, f"A{i}", k, BOLD, align=WRAP)
        put(ws, f"B{i}", v, BODY, align=WRAP)
    widths(ws, [22, 110])
    wb.save(path)


def build_chart(path, base_nem, sens):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    last = YEARS[2]
    order = sorted(sens, key=lambda e: abs(e["up"][last] - e["down"][last]))
    ink, soft, grid = "#191919", "#666666", "#ebebeb"
    fig, axes = plt.subplots(1, 2, figsize=(14, 0.55 * len(order) + 2.4), dpi=150, sharey=True)
    for ax, year in zip(axes, (YEARS[1], last)):
        base = base_nem[year]
        for i, entry in enumerate(order):
            lo, hi = sorted((entry["down"][year], entry["up"][year]))
            if hi - lo < 0.05:
                ax.plot([base], [i], "o", color="#257de0", ms=5)
                ax.text(base + 0.5, i, "no effect", va="center", ha="left", fontsize=8.5, color=soft)
                continue
            ax.barh(i, hi - lo, left=lo, height=0.5, color="#257de0")
            ax.text(lo - 0.3, i, f"{lo:.1f}", va="center", ha="right", fontsize=8.5, color=ink)
            ax.text(hi + 0.3, i, f"{hi:.1f}", va="center", ha="left", fontsize=8.5, color=ink)
        ax.axvline(base, color=ink, lw=1)
        ax.set_title(f"{fy(year)} (base {base:.1f} TWh)", loc="left", fontsize=11, fontweight="bold", color=ink)
        ax.tick_params(axis="x", labelsize=9, labelcolor=soft, length=0)
        ax.tick_params(axis="y", length=0)
        ax.grid(axis="x", color=grid, lw=1)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color("#cfcfcf")
        spans = [v for e in order for v in (e["down"][year], e["up"][year])] + [base]
        ax.set_xlim(min(spans) - 2.5, max(spans) + 2.5)
    axes[0].set_yticks(range(len(order)))
    axes[0].set_yticklabels([f"{e['group']}: {e['short']}" for e in order], fontsize=9, color=ink)
    fig.suptitle("What moves medium NEM demand (TWh)", x=0.01, ha="left", fontsize=14, fontweight="bold", color=ink)
    fig.text(0.01, 0.925, "One assumption changed at a time; each bar spans the lower and upper case. "
             "A dot means the change has no effect in that year.", fontsize=10, color=soft)
    fig.subplots_adjust(left=0.30, right=0.99, top=0.86, bottom=0.07, wspace=0.08)
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--assumptions", type=Path, default=Path(ASSUMPTIONS_FILE))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    args = parser.parse_args()

    payload = load_snapshot(args.snapshot, True)
    assumptions = load_assumptions(args.assumptions)
    as_of = snapshot_as_of(args.snapshot) or date.today()

    full = run(payload, assumptions, as_of)
    state_of = {
        stable_identity(p): (p.get("state") or "").upper()
        for p in apply_overrides(payload, load_overrides())["projects"]
        if isinstance(p, dict)
    }

    blocks = {s: defaultdict(lambda: defaultdict(float)) for s in SCENARIOS}
    per_project = defaultdict(lambda: {"twh": defaultdict(float)})
    for project in full["projects"]:
        scenario = project["scenario"]
        key = block_of(project)
        for row in project["annual"]:
            year = row["year"]
            if year in YEARS:
                twh = row["annual_demand_mwh"] / 1e6
                blocks[scenario][key][year] += twh
                if scenario == "medium":
                    entry = per_project[project["identity"]]
                    entry["twh"][year] += twh
        if scenario == "medium":
            entry = per_project[project["identity"]]
            state = state_of.get(project["identity"], "")
            entry.update(name=project["name"], status=project["status"], maturity=project.get("maturity"),
                         mw=project["capacity_mw"] or 0.0, probability=project["project_probability"],
                         state="NSW" if state == "ACT" else state)
    ranked = sorted(per_project.values(), key=lambda p: -p["twh"][YEARS[2]])
    total = {y: sum(p["twh"][y] for p in per_project.values()) for y in YEARS}
    top = {"rows": ranked[:25], "total": total}

    medium_base = only_medium(assumptions)
    base_nem = nem_twh(run(payload, medium_base, as_of))
    sens = []
    for group, label, case_name, down, up in sensitivities(medium_base):
        entry = {"group": group, "label": label, "short": case_name}
        entry["down_name"], entry["up_name"] = case_names(case_name)
        for case, edit in (("down", down), ("up", up)):
            trial = copy.deepcopy(medium_base)
            edit(trial["scenarios"]["medium"])
            entry[case] = nem_twh(run(payload, trial, as_of))
        sens.append(entry)
        print(f"{case_name:55s} FY36 {entry['down'][YEARS[2]]:5.1f} / {entry['up'][YEARS[2]]:5.1f}  (base {base_nem[YEARS[2]]:.1f})")

    # sort within groups by FY36 swing, keeping the group order of first appearance
    order = list(dict.fromkeys(e["group"] for e in sens))
    sens.sort(key=lambda e: (order.index(e["group"]),
                             -abs(e["up"][YEARS[2]] - e["down"][YEARS[2]])))

    args.output_dir.mkdir(parents=True, exist_ok=True)
    build_workbook(args.output_dir / "forecast_drivers.xlsx", blocks, top, sens, base_nem,
                   args.snapshot.name, args.assumptions.name)
    build_chart(args.output_dir / "forecast_sensitivity.png", base_nem, sens)
    print(f"Wrote {args.output_dir / 'forecast_drivers.xlsx'}")


if __name__ == "__main__":
    main()
