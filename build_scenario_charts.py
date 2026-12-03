"""Chart data centre demand by NEM region for the low, medium and high scenarios.

Reads a forecast output directory (``project_year_forecast.csv``) and the
Renewmap snapshot it was built from, maps each project to a region using the
same manual overrides the forecast applied, and writes:

* ``scenario_demand_by_region.html``: interactive small multiples (hover,
  table view, light/dark)
* ``scenario_demand_by_region.png``: the same charts as a static image
* ``scenario_demand_by_region.csv``: the plotted numbers

Regions are NEM regions: NSW (including ACT), VIC, QLD, SA and TAS. Projects in
other states stay in the NEM total and are listed in the notes (the forecast
keeps projects whose network is not recorded).

Every panel is compared with AEMO's ESOO 2026 data centre projections for the
same region (``--esoo``, default ``temp_docs/data.xlsx``; SubCategory "Data
Centre"), drawn dashed in the colour of the paired model scenario: Slower
Growth with low, Step Change with medium, Accelerated Transition with high.
ESOO's NEM series equals Oxford Economics' 2026 forecast. If the file is
missing, the charts are drawn without it.

    python renewmap_forecast.py SNAPSHOT --start-year 2025 --end-year 2036 --output-dir DIR
    python build_scenario_charts.py SNAPSHOT DIR --output-dir outputs
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from manual_overrides import apply_overrides, load_overrides
from renewmap_forecast import stable_identity

SCENARIOS = ("low", "medium", "high")
SCENARIO_LABELS = {"low": "Low", "medium": "Medium", "high": "High"}
REGIONS = ("NSW", "VIC", "QLD", "SA", "TAS")
REGION_OF_STATE = {"ACT": "NSW"}
# Colours: reference palette slots 1 to 3 in order (blue, orange, aqua), the
# first three being the set that holds up for small multiples.
COLOURS = {
    "light": {"medium": "#257de0", "high": "#f47230", "low": "#00b894"},
    "dark": {"medium": "#338ced", "high": "#e76624", "low": "#00a888"},
}
# Metered NEM data centre consumption, TWh: AEMO site metering as reported in
# Oxford Economics' 2026 forecast update (AEMO 2026 FAU).
METERED = {2025: 3.9, 2026: 5.0}
# AEMO ESOO 2026 data export (Publication ESOO 2026, version 2026-08-20).
ESOO_FILE = Path("temp_docs/data.xlsx")
ESOO_LABEL = "ESOO 2026"
ESOO_SCENARIO = {"low": "Slower Growth", "medium": "Step Change", "high": "Accelerated Transition"}
ESOO_REGION = {"New South Wales": "NSW", "Victoria": "VIC", "Queensland": "QLD",
               "South Australia": "SA", "Tasmania": "TAS", "NEM": "NEM"}


def load_esoo(path: Path, years: list[int]):
    """Return {region: {scenario: [TWh or None per year]}} from the ESOO export, or None."""
    if not path.exists():
        print(f"ESOO file not found ({path}); charts drawn without it.")
        return None
    import warnings

    from openpyxl import load_workbook

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = load_workbook(path, read_only=True, data_only=True)
    rows = wb.worksheets[0].iter_rows(values_only=True)
    head = list(next(rows))
    col = {name: head.index(name) for name in ("SubCategory", "Region", "Scenario", "Year",
                                                "Annual Consumption (TWh)")}
    wanted = {v: k for k, v in ESOO_SCENARIO.items()}
    found: dict[str, dict[str, dict[int, float]]] = defaultdict(lambda: defaultdict(dict))
    width = max(col.values()) + 1
    for row in rows:
        if len(row) < width or row[col["SubCategory"]] != "Data Centre":  # skips the export's footer
            continue
        region = ESOO_REGION.get(row[col["Region"]])
        scenario = wanted.get(row[col["Scenario"]])
        if region and scenario and row[col["Year"]] is not None:
            found[region][scenario][int(row[col["Year"]])] = float(row[col["Annual Consumption (TWh)"]])
    wb.close()
    if not found:
        print(f"No Data Centre rows in {path}; charts drawn without ESOO.")
        return None
    return {region: {s: [round(found[region][s][y], 3) if y in found[region][s] else None for y in years]
                     for s in SCENARIOS} for region in found}


def regional_demand(snapshot: Path, forecast_dir: Path):
    """Return ({region: {scenario: {year: TWh}}}, {state: TWh at last year}, years)."""
    payload = apply_overrides(json.loads(snapshot.read_text(encoding="utf-8")), load_overrides())
    state_of = {
        stable_identity(p): (p.get("state") or "").strip().upper()
        for p in payload["projects"]
        if isinstance(p, dict)
    }
    totals: dict[str, dict[str, dict[int, float]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(float))
    )
    other_states: dict[str, float] = defaultdict(float)
    years: set[int] = set()
    path = forecast_dir / "project_year_forecast.csv"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            year = int(row["year"])
            years.add(year)
            twh = float(row["annual_demand_mwh"]) / 1e6
            scenario = row["scenario"]
            state = state_of.get(row["identity"], "")
            region = REGION_OF_STATE.get(state, state)
            totals["NEM"][scenario][year] += twh
            if region in REGIONS:
                totals[region][scenario][year] += twh
            else:
                other_states[(region or "unknown") + "|" + scenario + "|" + str(year)] += twh
    last = max(years)
    leftover = {
        key.split("|")[0]: round(value, 2)
        for key, value in other_states.items()
        if key.endswith(f"|medium|{last}")
    }
    return totals, leftover, sorted(years)


def check_totals(totals, forecast_dir: Path) -> None:
    """The NEM line must equal annual_totals.csv, so no project is lost in mapping."""
    with (forecast_dir / "annual_totals.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        want = float(row["annual_demand_mwh"]) / 1e6
        got = totals["NEM"][row["scenario"]][int(row["year"])]
        if abs(want - got) > 1e-6 * max(1.0, want):
            raise SystemExit(
                f"NEM total mismatch for {row['scenario']} {row['year']}: {got} vs {want}"
            )


def build_payload(totals, years, leftover, esoo=None) -> dict:
    panels = []
    for region in ("NEM", *REGIONS):
        panels.append({
            "region": region,
            "title": "NEM total" if region == "NEM" else region,
            "series": {
                s: [round(totals[region][s][y], 3) for y in years] for s in SCENARIOS
            },
            "esoo": (esoo or {}).get(region),
        })
    return {
        "years": years,
        "panels": panels,
        "scenarios": list(SCENARIOS),
        "labels": SCENARIO_LABELS,
        "colours": COLOURS,
        "esoo_label": ESOO_LABEL if esoo else None,
        "esoo_names": ESOO_SCENARIO,
        "metered": {str(y): v for y, v in METERED.items()},
        "other_states": leftover,
    }


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Data centre demand by region and scenario</title>
<style>
.viz-root {
  color-scheme: light;
  --surface-1: #ffffff; --text-primary: #191919; --text-secondary: #666666;
  --grid: #ebebeb; --axis: #cfcfcf; --ref: #8a8a8a;
  --s-low: __LOW_L__; --s-medium: __MED_L__; --s-high: __HIGH_L__;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
    --grid: #2b2b2b; --axis: #474747; --ref: #8f8f8f;
    --s-low: __LOW_D__; --s-medium: __MED_D__; --s-high: __HIGH_D__;
  }
}
:root[data-theme="dark"] .viz-root {
  color-scheme: dark;
  --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
  --grid: #2b2b2b; --axis: #474747; --ref: #8f8f8f;
  --s-low: __LOW_D__; --s-medium: __MED_D__; --s-high: __HIGH_D__;
}
html, body { margin: 0; background: var(--surface-1, #fff); }
.viz-root { background: var(--surface-1); color: var(--text-primary); min-height: 100vh;
  font: 14px/1.4 system-ui, -apple-system, "Segoe UI", Arial, sans-serif; padding: 24px; box-sizing: border-box; }
.wrap { max-width: 1240px; margin: 0 auto; }
h1 { font-size: 20px; font-weight: 600; margin: 0 0 4px; }
.sub { color: var(--text-secondary); margin: 0 0 16px; }
.bar { display: flex; flex-wrap: wrap; gap: 8px 20px; align-items: center; margin-bottom: 16px; }
.legend { display: flex; flex-wrap: wrap; gap: 6px 18px; align-items: center; }
.legend span { display: inline-flex; align-items: center; gap: 6px; color: var(--text-primary); font-size: 13px; }
.key { width: 18px; height: 0; border-top: 2px solid; border-radius: 1px; display: inline-block; }
.key.dash { border-top: 0; height: 2px; background: repeating-linear-gradient(90deg, currentColor 0 5px, transparent 5px 8px); }
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; box-sizing: border-box; }
.dia { width: 9px; height: 9px; display: inline-block; box-sizing: border-box; transform: rotate(45deg); }
button { font: inherit; color: var(--text-primary); background: transparent; border: 1px solid var(--axis);
  border-radius: 6px; padding: 4px 10px; cursor: pointer; }
button:hover { background: var(--grid); }
button:focus-visible, svg:focus-visible { outline: 2px solid var(--s-medium); outline-offset: 2px; }
.spacer { flex: 1; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: 20px; }
.panel h2 { font-size: 14px; font-weight: 600; margin: 0 0 2px; }
.panel .note { color: var(--text-secondary); font-size: 12px; margin: 0 0 4px; }
svg { width: 100%; height: auto; display: block; touch-action: pan-y; }
svg text { fill: var(--text-secondary); font-size: 11px; font-family: inherit; }
svg text.val { fill: var(--text-primary); }
.tip { position: fixed; pointer-events: none; background: var(--surface-1); color: var(--text-primary);
  border: 1px solid var(--axis); border-radius: 8px; padding: 8px 10px; font-size: 12px;
  box-shadow: 0 4px 14px rgba(0,0,0,.18); display: none; z-index: 10; min-width: 150px; }
.tip .hd { color: var(--text-secondary); margin-bottom: 4px; }
.tip .row { display: flex; align-items: center; gap: 8px; justify-content: space-between; margin-top: 2px; }
.tip .row .l { display: inline-flex; align-items: center; gap: 6px; color: var(--text-secondary); }
.tip .row b { font-weight: 600; color: var(--text-primary); font-variant-numeric: tabular-nums; }
details { margin-top: 24px; }
summary { cursor: pointer; font-weight: 600; }
table { border-collapse: collapse; width: 100%; margin-top: 10px; font-size: 12px; font-variant-numeric: tabular-nums; }
th, td { padding: 4px 8px; text-align: right; border-bottom: 1px solid var(--grid); white-space: nowrap; }
th:first-child, td:first-child, th:nth-child(2), td:nth-child(2) { text-align: left; }
.scroll { overflow-x: auto; }
.foot { color: var(--text-secondary); font-size: 12px; margin-top: 16px; max-width: 900px; }
</style>
</head>
<body>
<div class="viz-root" id="root"><div class="wrap">
<h1>Data centre electricity demand by region and scenario</h1>
<p class="sub">TWh per financial year (ending 30 June), FY__FIRST__ to FY__LAST__. Solid lines: this model. Dashed lines: AEMO ESOO 2026, in the colour of the paired scenario. Each panel has its own scale.</p>
<div class="bar">
  <div class="legend" id="legend"></div>
  <div class="spacer"></div>
  <button id="theme" type="button" aria-label="Switch between light and dark">Light / dark</button>
</div>
<div class="grid" id="grid"></div>
<details id="tbl"><summary>Table view</summary><div class="scroll"><table id="table"></table></div></details>
<p class="foot" id="foot"></p>
</div></div>
<div class="tip" id="tip" role="status"></div>
<script id="data" type="application/json">__DATA__</script>
<script>
(function () {
const D = JSON.parse(document.getElementById('data').textContent);
const NS = 'http://www.w3.org/2000/svg';
const years = D.years, N = years.length;
const W = 380, H = 250, M = {l: 40, r: 50, t: 12, b: 40};
const iw = W - M.l - M.r, ih = H - M.t - M.b;
const root = document.getElementById('root');
const tip = document.getElementById('tip');
const fy = y => 'FY' + String(y).slice(-2);
const fmt = v => v >= 100 ? v.toFixed(0) : v.toFixed(1);
function el(name, attrs, parent, text) {
  const e = document.createElementNS(NS, name);
  for (const k in (attrs || {})) e.setAttribute(k, attrs[k]);
  if (text !== undefined) e.textContent = text;
  if (parent) parent.appendChild(e);
  return e;
}
function html(name, cls, parent, text) {
  const e = document.createElement(name);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  if (parent) parent.appendChild(e);
  return e;
}
function niceMax(v) {
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  for (const m of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v * 1.02) return m * p;
  return 10 * p;
}
function ticks(max) {
  const p = Math.pow(10, Math.floor(Math.log10(max)));
  let step = p;
  for (const s of [p / 2, p, p * 2, p * 2.5, p * 5]) { if (max / s <= 5) { step = s; break; } }
  const out = [];
  for (let v = 0; v <= max + 1e-9; v += step) out.push(+v.toFixed(6));
  return out;
}
// legend
const lg = document.getElementById('legend');
D.scenarios.forEach(s => {
  const sp = html('span', '', lg);
  const k = html('i', 'key', sp); k.style.borderTopColor = 'var(--s-' + s + ')';
  sp.appendChild(document.createTextNode(D.labels[s]));
});
if (D.esoo_label) D.scenarios.forEach(s => {
  const sp = html('span', '', lg);
  const k = html('i', 'key dash', sp); k.style.color = 'var(--s-' + s + ')';
  sp.appendChild(document.createTextNode(D.esoo_label + ' ' + D.esoo_names[s]));
});
let sp = html('span', '', lg);
let d = html('i', 'dot', sp); d.style.background = 'var(--ref)';
sp.appendChild(document.createTextNode('Metered (NEM)'));

const grid = document.getElementById('grid');
D.panels.forEach(panel => {
  const wrap = html('div', 'panel', grid);
  html('h2', '', wrap, panel.title);
  const last = N - 1;
  const E = panel.esoo;
  const eLast = E ? E.medium[last] : null;
  html('p', 'note', wrap, 'Medium FY' + String(years[last]).slice(-2) + ': ' + fmt(panel.series.medium[last]) + ' TWh' +
    (eLast == null ? '' : ' · ' + D.esoo_label + ' ' + D.esoo_names.medium + ': ' + fmt(eLast) + ' TWh'));
  const isNEM = panel.region === 'NEM';
  const refs = [];
  if (isNEM) {
    Object.keys(D.metered).forEach(y => refs.push({kind: 'metered', name: 'Metered', year: +y, v: D.metered[y]}));
  }
  let ymax = 0;
  D.scenarios.forEach(s => panel.series[s].forEach(v => { if (v > ymax) ymax = v; }));
  if (E) D.scenarios.forEach(s => E[s].forEach(v => { if (v != null && v > ymax) ymax = v; }));
  refs.forEach(r => { if (r.v > ymax) ymax = r.v; });
  const top = niceMax(ymax);
  const x = i => M.l + (N === 1 ? iw / 2 : i * iw / (N - 1));
  const y = v => M.t + ih - v / top * ih;
  const svg = el('svg', {viewBox: '0 0 ' + W + ' ' + H, tabindex: '0', role: 'img',
    'aria-label': panel.title + ' demand by scenario, TWh per financial year. Use left and right arrow keys to read values.'}, wrap);
  ticks(top).forEach(t => {
    el('line', {x1: M.l, x2: W - M.r, y1: y(t), y2: y(t), stroke: t === 0 ? 'var(--axis)' : 'var(--grid)', 'stroke-width': 1}, svg);
    el('text', {x: M.l - 6, y: y(t) + 4, 'text-anchor': 'end'}, svg, String(t));
  });
  years.forEach((yr, i) => el('text', {x: x(i), y: H - M.b + 15, 'text-anchor': 'middle'}, svg, String(yr).slice(-2)));
  el('text', {x: M.l + iw / 2, y: H - 6, 'text-anchor': 'middle'}, svg, 'Financial year (FY, ending 30 June)');
  // reference markers (behind the lines)
  if (E) D.scenarios.forEach(s => {
    const pts = E[s].map((v, i) => v == null ? null : x(i) + ',' + y(v)).filter(Boolean).join(' ');
    if (pts) el('polyline', {points: pts, fill: 'none', stroke: 'var(--s-' + s + ')', 'stroke-width': 1.5,
      'stroke-dasharray': '5 4', 'stroke-linejoin': 'round', 'stroke-linecap': 'round'}, svg);
  });
  refs.forEach(r => {
    const i = years.indexOf(r.year); if (i < 0) return;
    el('circle', {cx: x(i), cy: y(r.v), r: 4, fill: 'var(--ref)', stroke: 'var(--surface-1)', 'stroke-width': 2}, svg);
  });
  D.scenarios.forEach(s => {
    const pts = panel.series[s].map((v, i) => x(i) + ',' + y(v)).join(' ');
    el('polyline', {points: pts, fill: 'none', stroke: 'var(--s-' + s + ')', 'stroke-width': 2,
      'stroke-linejoin': 'round', 'stroke-linecap': 'round'}, svg);
    el('circle', {cx: x(last), cy: y(panel.series[s][last]), r: 4, fill: 'var(--s-' + s + ')',
      stroke: 'var(--surface-1)', 'stroke-width': 2}, svg);
  });
  // end labels: value in text ink; skip any that would collide, medium first
  const placed = [];
  ['medium', 'high', 'low'].forEach(s => {
    const v = panel.series[s][last], yy = y(v);
    if (placed.every(p => Math.abs(p - yy) >= 12)) {
      placed.push(yy);
      el('text', {x: x(last) + 8, y: yy + 4, class: 'val'}, svg, fmt(v));
    }
  });
  // hover layer
  const cross = el('line', {y1: M.t, y2: M.t + ih, stroke: 'var(--axis)', 'stroke-width': 1, visibility: 'hidden'}, svg);
  const hdots = D.scenarios.map(s => el('circle', {r: 4, fill: 'var(--s-' + s + ')', stroke: 'var(--surface-1)',
    'stroke-width': 2, visibility: 'hidden'}, svg));
  const hit = el('rect', {x: M.l, y: M.t, width: iw, height: ih, fill: 'transparent'}, svg);
  let cur = last;
  function show(i, cx, cy) {
    cur = i;
    cross.setAttribute('x1', x(i)); cross.setAttribute('x2', x(i)); cross.setAttribute('visibility', 'visible');
    D.scenarios.forEach((s, k) => {
      hdots[k].setAttribute('cx', x(i)); hdots[k].setAttribute('cy', y(panel.series[s][i]));
      hdots[k].setAttribute('visibility', 'visible');
    });
    tip.textContent = '';
    html('div', 'hd', tip, fy(years[i]) + ' · ' + panel.title + ' · TWh');
    D.scenarios.slice().reverse().forEach(s => {
      const row = html('div', 'row', tip);
      const l = html('span', 'l', row);
      const key = html('i', 'key', l); key.style.borderTopColor = 'var(--s-' + s + ')';
      l.appendChild(document.createTextNode(D.labels[s]));
      html('b', '', row, fmt(panel.series[s][i]));
    });
    if (E) D.scenarios.slice().reverse().forEach(s => {
      if (E[s][i] == null) return;
      const row = html('div', 'row', tip);
      const l = html('span', 'l', row);
      const key = html('i', 'key dash', l); key.style.color = 'var(--s-' + s + ')';
      l.appendChild(document.createTextNode('ESOO ' + D.esoo_names[s]));
      html('b', '', row, fmt(E[s][i]));
    });
    refs.filter(r => r.year === years[i]).forEach(r => {
      const row = html('div', 'row', tip);
      html('span', 'l', row, r.name);
      html('b', '', row, fmt(r.v));
    });
    tip.style.display = 'block';
    const tw = tip.offsetWidth, th = tip.offsetHeight;
    let left = cx + 14, topPos = cy - th / 2;
    if (left + tw > window.innerWidth - 8) left = cx - tw - 14;
    topPos = Math.max(8, Math.min(topPos, window.innerHeight - th - 8));
    tip.style.left = left + 'px'; tip.style.top = topPos + 'px';
  }
  function hide() {
    cross.setAttribute('visibility', 'hidden'); hdots.forEach(c => c.setAttribute('visibility', 'hidden'));
    tip.style.display = 'none';
  }
  function nearest(ev) {
    const r = svg.getBoundingClientRect();
    const px = (ev.clientX - r.left) / r.width * W;
    return Math.max(0, Math.min(N - 1, Math.round((px - M.l) / iw * (N - 1))));
  }
  hit.addEventListener('pointermove', ev => show(nearest(ev), ev.clientX, ev.clientY));
  hit.addEventListener('pointerleave', hide);
  svg.addEventListener('blur', hide);
  svg.addEventListener('keydown', ev => {
    if (ev.key !== 'ArrowLeft' && ev.key !== 'ArrowRight') return;
    ev.preventDefault();
    const i = Math.max(0, Math.min(N - 1, cur + (ev.key === 'ArrowRight' ? 1 : -1)));
    const r = svg.getBoundingClientRect();
    show(i, r.left + x(i) / W * r.width, r.top + r.height / 2);
  });
});

// table view
const t = document.getElementById('table');
const thead = html('tr', '', html('thead', '', t));
['Region', 'Scenario'].concat(years.map(fy)).forEach(h => html('th', '', thead, h));
const tb = html('tbody', '', t);
D.panels.forEach(p => {
  D.scenarios.forEach(s => {
    const tr = html('tr', '', tb);
    html('td', '', tr, p.title); html('td', '', tr, D.labels[s]);
    p.series[s].forEach(v => html('td', '', tr, v.toFixed(2)));
  });
  if (p.esoo) D.scenarios.forEach(s => {
    const tr = html('tr', '', tb);
    html('td', '', tr, p.title); html('td', '', tr, D.esoo_label + ' ' + D.esoo_names[s]);
    p.esoo[s].forEach(v => html('td', '', tr, v == null ? '–' : v.toFixed(2)));
  });
});
// notes
const other = Object.keys(D.other_states).map(k => k + ' ' + D.other_states[k].toFixed(1) + ' TWh').join(', ');
document.getElementById('foot').textContent =
  'Regions are NEM regions by project state (ACT is in NSW). The NEM total also includes ' +
  (other || 'no other states') + ' (medium, FY' + String(years[N - 1]).slice(-2) + '): projects outside the five regions, kept because their network is not recorded. ' +
  (D.esoo_label ? 'Dashed lines: AEMO ESOO 2026 data centre consumption by region (Slower Growth, Step Change, Accelerated Transition), prepared by Oxford Economics; its NEM series equals Oxford\'s 2026 forecast. ESOO starts at FY26; its three QLD scenarios are identical (0.08 TWh flat), so they overlap. ESOO\'s Committed & Anticipated and High Data Centre Sensitivity series equal Step Change and Accelerated Transition, so they are not shown. ' : 'ESOO 2026 file not found, so no ESOO lines are shown. ') +
  'Dots: metered NEM demand, FY25 3.9 and FY26 5.0 TWh.';
// theme toggle
document.getElementById('theme').addEventListener('click', () => {
  const dark = matchMedia('(prefers-color-scheme: dark)').matches;
  const cur = document.documentElement.getAttribute('data-theme') || (dark ? 'dark' : 'light');
  document.documentElement.setAttribute('data-theme', cur === 'dark' ? 'light' : 'dark');
});
})();
</script>
</body>
</html>
"""


def write_html(payload: dict, path: Path) -> None:
    text = HTML_TEMPLATE
    years = payload["years"]
    for key, value in {
        "__LOW_L__": COLOURS["light"]["low"], "__MED_L__": COLOURS["light"]["medium"],
        "__HIGH_L__": COLOURS["light"]["high"], "__LOW_D__": COLOURS["dark"]["low"],
        "__MED_D__": COLOURS["dark"]["medium"], "__HIGH_D__": COLOURS["dark"]["high"],
        "__FIRST__": str(years[0])[-2:], "__LAST__": str(years[-1])[-2:],
    }.items():
        text = text.replace(key, value)
    data = json.dumps(payload).replace("</", "<\\/")
    path.write_text(text.replace("__DATA__", data), encoding="utf-8")


def write_csv(payload: dict, path: Path) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["region", "scenario", *[f"FY{str(y)[-2:]}_TWh" for y in payload["years"]]])
        for panel in payload["panels"]:
            for scenario in SCENARIOS:
                writer.writerow([panel["title"], SCENARIO_LABELS[scenario], *panel["series"][scenario]])
            for scenario in SCENARIOS if panel.get("esoo") else ():
                writer.writerow([panel["title"], f"{ESOO_LABEL} {ESOO_SCENARIO[scenario]}",
                                 *["" if v is None else v for v in panel["esoo"][scenario]]])


def write_png(payload: dict, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    c = COLOURS["light"]
    years = payload["years"]
    ink, soft, grid = "#191919", "#666666", "#ebebeb"
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.2), dpi=150)
    fig.patch.set_facecolor("white")
    for ax, panel in zip(axes.flat, payload["panels"]):
        ax.set_facecolor("white")
        for s in SCENARIOS:
            ax.plot(years, panel["series"][s], color=c[s], lw=2, solid_capstyle="round",
                    solid_joinstyle="round")
            ax.plot(years[-1], panel["series"][s][-1], "o", color=c[s], ms=7, mec="white", mew=2)
        esoo = panel.get("esoo")
        if esoo:
            for s in SCENARIOS:
                pts = [(yr, v) for yr, v in zip(years, esoo[s]) if v is not None]
                ax.plot([p[0] for p in pts], [p[1] for p in pts], color=c[s], lw=1.5, ls=(0, (5, 4)),
                        solid_capstyle="round", zorder=1)
        if panel["region"] == "NEM":
            ax.plot(list(METERED), list(METERED.values()), "o", color="#8a8a8a", ms=6, mec="white", mew=1.5)
        top = max(max(panel["series"][s]) for s in SCENARIOS)
        if esoo:
            top = max(top, *[v for s in SCENARIOS for v in esoo[s] if v is not None])
        ax.set_ylim(0, top * 1.08)
        ax.set_xlim(years[0] - 0.3, years[-1] + 1.4)
        placed: list[float] = []
        span = top * 1.08
        for s in ("medium", "high", "low"):
            v = panel["series"][s][-1]
            if all(abs(v - p) / span * 100 > 5.5 for p in placed):
                placed.append(v)
                ax.text(years[-1] + 0.35, v, f"{v:.1f}" if v < 100 else f"{v:.0f}", va="center",
                        fontsize=9, color=ink)
        ax.set_title(panel["title"], loc="left", fontsize=12, fontweight="bold", color=ink)
        ax.set_xticks(years)
        ax.set_xticklabels([str(y)[-2:] for y in years], fontsize=8.5, color=soft)
        ax.tick_params(axis="y", labelsize=8.5, labelcolor=soft, length=0)
        ax.tick_params(axis="x", length=0)
        ax.grid(axis="y", color=grid, lw=1)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color("#cfcfcf")
    handles = [Line2D([0], [0], color=c[s], lw=2, label=SCENARIO_LABELS[s]) for s in SCENARIOS]
    if payload.get("esoo_label"):
        handles += [Line2D([0], [0], color=c[s], lw=1.5, ls=(0, (5, 4)),
                           label=f"{ESOO_LABEL} {ESOO_SCENARIO[s]}") for s in SCENARIOS]
    handles.append(Line2D([0], [0], marker="o", ls="", color="#8a8a8a", ms=6, label="Metered (NEM)"))
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.06, 0.925), ncol=7, frameon=False,
               fontsize=10, labelcolor=ink)
    fig.text(0.06, 0.985, "Data centre electricity demand by region and scenario", fontsize=16,
             fontweight="bold", color=ink, va="top")
    fig.text(0.06, 0.953, f"TWh per financial year (ending 30 June), FY{str(years[0])[-2:]} to "
             f"FY{str(years[-1])[-2:]}. Solid: this model. Dashed: AEMO ESOO 2026, in the colour of the paired "
             "scenario. Each panel has its own scale.", fontsize=10, color=soft, va="top")
    other = ", ".join(f"{k} {v:.1f} TWh" for k, v in payload["other_states"].items())
    fig.text(0.06, 0.028, "Regions by project state (ACT in NSW). The NEM total also includes "
             f"{other or 'no other states'} (medium, last year): projects whose network is not recorded.",
             fontsize=8.5, color=soft)
    fig.text(0.06, 0.008, "ESOO 2026 data centre consumption by region (prepared by Oxford Economics; its NEM "
             "series equals Oxford's 2026 forecast). Starts FY26; QLD scenarios overlap (identical). Metered NEM (dots): FY25 3.9, FY26 5.0 TWh.",
             fontsize=8.5, color=soft)
    fig.subplots_adjust(left=0.06, right=0.97, top=0.84, bottom=0.085, hspace=0.32, wspace=0.18)
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("snapshot", type=Path, help="Renewmap snapshot the forecast was built from")
    parser.add_argument("forecast_dir", type=Path, help="forecast output directory")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    parser.add_argument("--esoo", type=Path, default=ESOO_FILE,
                        help="AEMO ESOO data export (xlsx) with Data Centre rows by region")
    args = parser.parse_args()
    totals, leftover, years = regional_demand(args.snapshot, args.forecast_dir)
    check_totals(totals, args.forecast_dir)
    payload = build_payload(totals, years, leftover, load_esoo(args.esoo, years))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_html(payload, args.output_dir / "scenario_demand_by_region.html")
    write_csv(payload, args.output_dir / "scenario_demand_by_region.csv")
    write_png(payload, args.output_dir / "scenario_demand_by_region.png")
    print(f"Wrote charts to {args.output_dir}")


if __name__ == "__main__":
    main()
