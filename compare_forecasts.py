#!/usr/bin/env python3
"""Keep a history of forecast versions and chart the latest against the previous one.

Each run first archives the current forecast (``outputs/forecast_fy25_fy36``) as a version
in ``data/forecast_history/<UTC stamp>/``: the annual, monthly-by-region and installed
capacity totals, a compact project-by-year file, and ``meta.json`` (snapshot as-of date, git
commit, hashes of the model inputs). A run whose numbers match an archived version adds
nothing, so rerunning without changes does not create versions.

It then compares the latest version with the previous one and writes to
``outputs/forecast_comparison/``:

* ``forecast_comparison.png``: NEM TWh previous vs latest per scenario, the change by
  financial year, the medium change by region, medium monthly load, and the projects that
  moved FY27-FY29 demand most (medium).
* ``forecast_comparison.xlsx``: the same numbers in full (every scenario, region and
  project).

"Previous" is the newest version from an earlier day (local time) than the latest, so
several regenerations in one working session compare against the last update rather than
the last tweak. If there is none, it is the version just before. ``--previous`` picks any
version by stamp prefix (e.g. ``20261203``) or label.

    python compare_forecasts.py [--snapshot PATH] [--previous ID] [--label TEXT]
    python compare_forecasts.py --archive-only --forecast-dir DIR --inputs-root DIR \
        --version-time 2026-12-03T12:00:00Z --label "..."   # backfill an old version
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import shutil
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
FORECAST_DIR = ROOT / "outputs" / "forecast_fy25_fy36"
HISTORY_DIR = ROOT / "data" / "forecast_history"
OUTPUT_DIR = ROOT / "outputs" / "forecast_comparison"

COPIED = ("annual_totals.csv", "monthly_totals.csv", "installed_capacity.csv")
PROJECTS_FILE = "project_year.csv.gz"
PROJECT_COLS = ["scenario", "identity", "name", "status", "year", "annual_demand_mwh"]
INPUTS = ("data/assumptions.json", "data/capacity_phases.csv", "data/manual_overrides.csv")

SCENARIOS = ("low", "medium", "high")
LABELS = {"low": "Low", "medium": "Medium", "high": "High"}
REGIONS = ("NSW", "VIC", "QLD", "SA", "TAS", "Other")
PRIORITY_YEARS = (2027, 2028, 2029)
# Reference palette slots 1-3, matching build_scenario_charts.py.
COLOURS = {"medium": "#257de0", "high": "#f47230", "low": "#00b894"}
UP, DOWN = "#257de0", "#ec4647"  # diverging pair (blue / red)
YEAR_RAMP = {2027: "#84b9f3", 2028: "#519ced", 2029: "#2370cd", 2030: "#1757ac", 2036: "#0e3d7e"}
INK, SOFT, GRID = "#1f1f1f", "#6b6b6b", "#ececec"


# ---------------------------------------------------------------- archive

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compact_projects(forecast_dir: Path) -> bytes:
    """Project demand by scenario and financial year (non-zero rows), as CSV bytes."""
    df = pd.read_csv(forecast_dir / "project_year_forecast.csv", usecols=PROJECT_COLS)
    df = df[df["annual_demand_mwh"].round(3) != 0].copy()
    df["annual_demand_mwh"] = df["annual_demand_mwh"].round(3)
    df = df.sort_values(["scenario", "identity", "year"])
    return df.to_csv(index=False, lineterminator="\n").encode("utf-8")


def content_hash(forecast_dir: Path, projects: bytes) -> str:
    h = hashlib.sha256()
    for name in COPIED:
        h.update((forecast_dir / name).read_bytes())
    h.update(projects)
    return h.hexdigest()


def git_state(root: Path) -> dict:
    def run(*args):
        r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else ""
    commit = run("rev-parse", "--short", "HEAD")
    dirty = bool(run("status", "--porcelain", "--", *INPUTS)) if commit else None
    return {"commit": commit or None, "inputs_uncommitted": dirty}


def stamp(when: datetime) -> str:
    return when.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def load_versions(history_dir: Path) -> list[dict]:
    out = []
    for meta_path in sorted(history_dir.glob("*/meta.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["dir"] = meta_path.parent
        out.append(meta)
    return sorted(out, key=lambda m: m["id"])


def archive(forecast_dir: Path, history_dir: Path, inputs_root: Path = ROOT, snapshot: str | None = None,
            label: str | None = None, version_time: datetime | None = None) -> dict:
    """Archive the forecast in forecast_dir unless an identical version exists; return its meta."""
    forecast = json.loads((forecast_dir / "forecast.json").read_text(encoding="utf-8"))
    projects = compact_projects(forecast_dir)
    digest = content_hash(forecast_dir, projects)
    for meta in load_versions(history_dir):
        if meta["content_hash"] == digest:
            print(f"Forecast unchanged since version {meta['id']}; nothing archived.")
            return meta

    when = version_time or parse_time(forecast["generated"])
    meta = {
        "id": stamp(when),
        "generated": when.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "local_date": when.astimezone().date().isoformat(),
        "as_of": forecast.get("as_of"),
        "snapshot": snapshot,
        "label": label,
        **git_state(inputs_root),
        # Line endings normalised: a checkout with core.autocrlf must hash like the working copy.
        "inputs": {name: sha256((inputs_root / name).read_bytes().replace(b"\r\n", b"\n"))
                   for name in INPUTS if (inputs_root / name).exists()},
        "content_hash": digest,
    }
    target = history_dir / meta["id"]
    target.mkdir(parents=True, exist_ok=False)
    for name in COPIED:
        shutil.copy2(forecast_dir / name, target / name)
    with gzip.GzipFile(target / PROJECTS_FILE, "wb", mtime=0) as fh:
        fh.write(projects)
    (target / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"Archived forecast version {meta['id']} -> {target}")
    meta["dir"] = target
    return meta


def choose_previous(versions: list[dict], latest: dict, wanted: str | None = None) -> dict | None:
    """The newest version from an earlier local day than latest; else the one just before."""
    earlier = [v for v in versions if v["id"] < latest["id"] and v["content_hash"] != latest["content_hash"]]
    if wanted:
        hits = [v for v in versions if v["id"] != latest["id"]
                and (v["id"].startswith(wanted) or (v.get("label") or "") == wanted)]
        if not hits:
            raise SystemExit(f"No archived version matches --previous {wanted!r}.")
        return hits[-1]
    other_day = [v for v in earlier if date.fromisoformat(v["local_date"]) < date.fromisoformat(latest["local_date"])]
    pool = other_day or earlier
    return pool[-1] if pool else None


# ---------------------------------------------------------------- comparison tables

def load_version(meta: dict) -> dict:
    d = Path(meta["dir"])
    annual = pd.read_csv(d / "annual_totals.csv")
    annual["twh"] = annual["annual_demand_mwh"] / 1e6
    monthly = pd.read_csv(d / "monthly_totals.csv")
    regional = (monthly.groupby(["scenario", "region", "financial_year"], as_index=False)["demand_mwh"].sum()
                .rename(columns={"financial_year": "year"}))
    regional["twh"] = regional["demand_mwh"] / 1e6
    with gzip.open(d / PROJECTS_FILE, "rb") as fh:
        projects = pd.read_csv(io.BytesIO(fh.read()))
    projects["twh"] = projects["annual_demand_mwh"] / 1e6
    return {"annual": annual, "regional": regional, "monthly": monthly[monthly["region"] == "NEM"], "projects": projects}


def paired(prev: pd.DataFrame, latest: pd.DataFrame, keys: list[str], value: str = "twh") -> pd.DataFrame:
    out = prev[keys + [value]].merge(latest[keys + [value]], on=keys, how="outer", suffixes=("_prev", "_latest"))
    out = out.rename(columns={f"{value}_prev": "previous", f"{value}_latest": "latest"}).fillna({"previous": 0.0, "latest": 0.0})
    out["change"] = out["latest"] - out["previous"]
    out["change_pct"] = (out["change"] / out["previous"].where(out["previous"] != 0)) * 100
    return out.sort_values(keys).reset_index(drop=True)


def project_movers(prev: pd.DataFrame, latest: pd.DataFrame) -> pd.DataFrame:
    """Per scenario and project: FY27-29 TWh previous / latest / change, FY30 and FY36 change."""
    rows = []
    names = pd.concat([prev, latest]).drop_duplicates(["identity"], keep="last").set_index("identity")["name"]
    for scenario in SCENARIOS:
        p = prev[prev["scenario"] == scenario]
        l = latest[latest["scenario"] == scenario]
        p_status = p.drop_duplicates("identity", keep="last").set_index("identity")["status"]
        l_status = l.drop_duplicates("identity", keep="last").set_index("identity")["status"]
        pt = p.pivot_table(index="identity", columns="year", values="twh", aggfunc="sum")
        lt = l.pivot_table(index="identity", columns="year", values="twh", aggfunc="sum")
        ids = pt.index.union(lt.index)
        pt, lt = pt.reindex(ids).fillna(0.0), lt.reindex(ids).fillna(0.0)

        def col(t, year):
            return t[year] if year in t.columns else pd.Series(0.0, index=ids)

        prev_pri = sum(col(pt, y) for y in PRIORITY_YEARS)
        latest_pri = sum(col(lt, y) for y in PRIORITY_YEARS)
        frame = pd.DataFrame({
            "scenario": scenario,
            "identity": ids,
            "name": names.reindex(ids).values,
            "previous_status": p_status.reindex(ids).values,
            "latest_status": l_status.reindex(ids).values,
            "fy27_29_previous_twh": prev_pri.values,
            "fy27_29_latest_twh": latest_pri.values,
            "fy27_29_change_twh": (latest_pri - prev_pri).values,
            "fy30_change_twh": (col(lt, 2030) - col(pt, 2030)).values,
            "fy36_change_twh": (col(lt, 2036) - col(pt, 2036)).values,
        })
        frame["note"] = ""
        frame.loc[~frame["identity"].isin(p_status.index), "note"] = "new in latest"
        frame.loc[~frame["identity"].isin(l_status.index), "note"] = "not in latest"
        moved = frame[["fy27_29_change_twh", "fy30_change_twh", "fy36_change_twh"]].abs().max(axis=1) > 5e-4
        status_moved = frame["previous_status"].fillna("") != frame["latest_status"].fillna("")
        rows.append(frame[moved | status_moved])
    out = pd.concat(rows, ignore_index=True)
    out["_abs"] = out["fy27_29_change_twh"].abs()
    out = out.sort_values(["scenario", "_abs"], ascending=[True, False], key=lambda s: s.map(
        {k: i for i, k in enumerate(SCENARIOS)}) if s.name == "scenario" else s).drop(columns="_abs")
    return out.reset_index(drop=True)


def inputs_changed(prev: dict, latest: dict) -> list[str]:
    a, b = prev.get("inputs", {}), latest.get("inputs", {})
    return [Path(n).name for n in INPUTS if a.get(n) != b.get(n)]


def describe(meta: dict) -> str:
    when = parse_time(meta["generated"]).astimezone()
    bits = [f"{when:%d %b %Y %H:%M}", f"data as of {meta.get('as_of')}"]
    if meta.get("commit"):
        bits.append(f"commit {meta['commit']}" + (" + uncommitted inputs" if meta.get("inputs_uncommitted") else ""))
    text = ", ".join(bits)
    return f"{meta['label']} ({text})" if meta.get("label") else text


# ---------------------------------------------------------------- outputs

def write_workbook(path: Path, prev_meta: dict, latest_meta: dict, nem: pd.DataFrame, regional: pd.DataFrame,
                   movers: pd.DataFrame) -> None:
    def wide(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
        long = df.melt(id_vars=keys + ["year"], value_vars=["previous", "latest", "change"], var_name="measure")
        out = long.pivot_table(index=keys + ["measure"], columns="year", values="value", sort=False).reset_index()
        out.columns = [f"FY{str(c)[-2:]}" if isinstance(c, (int, float)) else c for c in out.columns]
        order = {"previous": 0, "latest": 1, "change": 2}
        return out.sort_values(keys + ["measure"], key=lambda s: s.map(order) if s.name == "measure"
                               else s.map({k: i for i, k in enumerate(SCENARIOS + ("NEM",) + REGIONS)})
                               if s.name in ("scenario", "region") else s).reset_index(drop=True)

    readme = pd.DataFrame({"item": [
        "Latest version", "Previous version", "Inputs changed", "Units",
        "Project movers", "Regenerate"], "detail": [
        f"{latest_meta['id']}: {describe(latest_meta)}",
        f"{prev_meta['id']}: {describe(prev_meta)}",
        ", ".join(inputs_changed(prev_meta, latest_meta)) or "none recorded (engine or snapshot change)",
        "TWh per financial year (FY ending 30 June); change = latest - previous",
        "Projects whose demand moved by more than 0.0005 TWh in FY27-29, FY30 or FY36, or whose status changed;"
        " sorted by the size of the FY27-29 change",
        "python compare_forecasts.py (runs inside regenerate_all.py); --previous ID picks another baseline",
    ]})
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        readme.to_excel(xw, sheet_name="Read me", index=False)
        wide(nem, ["scenario"]).to_excel(xw, sheet_name="NEM", index=False)
        wide(regional, ["scenario", "region"]).to_excel(xw, sheet_name="By region", index=False)
        movers.to_excel(xw, sheet_name="Project movers", index=False)
        for ws in xw.book.worksheets:
            ws.freeze_panes = "A2"
            for column in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in column)
                ws.column_dimensions[column[0].column_letter].width = min(max(10, width + 2), 90)
                for c in column[1:]:
                    if isinstance(c.value, float):
                        c.number_format = "0.000"


def style(ax, zero_line: bool = False) -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#cfcfcf")
    ax.grid(axis="y", color=GRID, lw=1)
    ax.set_axisbelow(True)
    ax.tick_params(axis="both", labelsize=8.5, labelcolor=SOFT, length=0)
    if zero_line:
        ax.axhline(0, color="#9a9a9a", lw=1)


def write_png(path: Path, prev_meta: dict, latest_meta: dict, nem: pd.DataFrame, regional: pd.DataFrame,
              monthly: pd.DataFrame, movers: pd.DataFrame) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    years = sorted(nem["year"].unique())
    ticks = [f"FY{str(y)[-2:]}" for y in years]
    fig = plt.figure(figsize=(15, 20), dpi=110)
    fig.patch.set_facecolor("white")
    gs = fig.add_gridspec(4, 6, height_ratios=[1, 0.85, 1, 1.35], hspace=0.5, wspace=0.6,
                          left=0.06, right=0.98, top=0.9, bottom=0.04)

    fig.text(0.06, 0.975, "Data centre demand: latest forecast vs previous", fontsize=17, fontweight="bold",
             color=INK, va="top")
    changed = ", ".join(inputs_changed(prev_meta, latest_meta)) or "none recorded"
    fig.text(0.06, 0.955, f"Latest: {describe(latest_meta)}\nPrevious: {describe(prev_meta)}\n"
             f"Inputs changed: {changed}.  NEM, TWh per financial year unless stated.",
             fontsize=10, color=SOFT, va="top", linespacing=1.5)

    # Row 1: previous vs latest per scenario
    for i, s in enumerate(SCENARIOS):
        ax = fig.add_subplot(gs[0, 2 * i:2 * i + 2])
        d = nem[nem["scenario"] == s].set_index("year").reindex(years)
        ax.plot(range(len(years)), d["previous"], color=COLOURS[s], lw=1.6, ls=(0, (5, 4)), alpha=0.8)
        ax.plot(range(len(years)), d["latest"], color=COLOURS[s], lw=2.2, solid_capstyle="round")
        ax.plot(len(years) - 1, d["latest"].iloc[-1], "o", color=COLOURS[s], ms=7, mec="white", mew=2)
        notes = "   ".join(f"FY{str(y)[-2:]} {d.loc[y, 'change']:+.2f}" for y in (2027, 2030, 2036) if y in d.index)
        ax.set_title(LABELS[s], loc="left", fontsize=12, fontweight="bold", color=INK, pad=22)
        ax.text(0, 1.03, f"Change: {notes} TWh", transform=ax.transAxes, fontsize=9, color=SOFT, va="bottom")
        ax.set_xticks(range(len(years)))
        ax.set_xticklabels([t[-2:] for t in ticks])
        ax.set_ylim(bottom=0)
        style(ax)
    fig.legend(handles=[Line2D([0], [0], color=SOFT, lw=2.2, label="Latest"),
                        Line2D([0], [0], color=SOFT, lw=1.6, ls=(0, (5, 4)), label="Previous")],
               loc="upper right", bbox_to_anchor=(0.98, 0.935), ncol=2, frameon=False, fontsize=10, labelcolor=INK)

    # Row 2: change by FY, grouped bars per scenario
    ax = fig.add_subplot(gs[1, :])
    width = 0.26
    for i, s in enumerate(SCENARIOS):
        d = nem[nem["scenario"] == s].set_index("year").reindex(years)["change"]
        ax.bar([x + (i - 1) * (width + 0.02) for x in range(len(years))], d, width=width, color=COLOURS[s],
               label=LABELS[s])
    ax.set_xticks(range(len(years)))
    ax.set_xticklabels(ticks)
    ax.set_title("Change in NEM demand (latest - previous), TWh", loc="left", fontsize=12, fontweight="bold", color=INK)
    style(ax, zero_line=True)
    ax.legend(frameon=False, fontsize=9.5, ncol=3, loc="upper right", labelcolor=INK)

    # Row 3 left: medium change by region for selected years
    ax = fig.add_subplot(gs[2, :3])
    reg = regional[(regional["scenario"] == "medium") & regional["region"].isin(REGIONS)]
    shown = [y for y in YEAR_RAMP if y in years]
    width = 0.8 / len(shown)
    for j, y in enumerate(shown):
        vals = reg[reg["year"] == y].set_index("region").reindex(REGIONS)["change"].fillna(0)
        ax.bar([x - 0.4 + width * (j + 0.5) for x in range(len(REGIONS))], vals, width=width * 0.9,
               color=YEAR_RAMP[y], label=f"FY{str(y)[-2:]}")
    ax.set_xticks(range(len(REGIONS)))
    ax.set_xticklabels(REGIONS)
    ax.set_title("Medium: change by region, TWh", loc="left", fontsize=12, fontweight="bold", color=INK)
    style(ax, zero_line=True)
    ax.legend(frameon=False, fontsize=9, ncol=len(shown), loc="upper right", labelcolor=INK)

    # Row 3 right: medium monthly NEM load, near term
    ax = fig.add_subplot(gs[2, 3:])
    m = monthly[(monthly["scenario"] == "medium")]
    m = m[(m["month"] >= "2025-07") & (m["month"] <= "2030-06")].sort_values("month")
    ax.plot(range(len(m)), m["previous"], color=COLOURS["medium"], lw=1.6, ls=(0, (5, 4)), alpha=0.8, label="Previous")
    ax.plot(range(len(m)), m["latest"], color=COLOURS["medium"], lw=2.2, label="Latest")
    jul = [i for i, mo in enumerate(m["month"]) if mo.endswith("-07")]
    ax.set_xticks(jul)
    ax.set_xticklabels([f"Jul {m['month'].iloc[i][2:4]}" for i in jul])
    ax.set_ylim(bottom=0)
    ax.set_title("Medium: monthly average load, MW (Jul 2025 - Jun 2030)", loc="left", fontsize=12,
                 fontweight="bold", color=INK)
    style(ax)
    ax.legend(frameon=False, fontsize=9, loc="upper left", labelcolor=INK)

    # Row 4: top project movers, medium FY27-29
    ax = fig.add_subplot(gs[3, :])
    mv = movers[movers["scenario"] == "medium"].head(15).iloc[::-1]
    pos = ax.get_position()
    fig.text(pos.x0, pos.y1 + 0.012, "Medium: projects that moved FY27-29 demand most (sum of the three years), TWh",
             fontsize=12, fontweight="bold", color=INK, va="bottom")
    if mv.empty or mv["fy27_29_change_twh"].abs().max() < 5e-4:
        ax.text(0.5, 0.5, "No project moved FY27-29 demand.", ha="center", va="center", color=SOFT,
                transform=ax.transAxes)
        ax.axis("off")
    else:
        ax.set_position(  # wider left margin for the project names
[0.36, pos.y0, 0.98 - 0.36, pos.height])
        vals = mv["fy27_29_change_twh"]
        slots = max(len(mv), 10)  # keep bar thickness steady when few projects moved
        ys = [slots - len(mv) + k for k in range(len(mv))]
        ax.barh(ys, vals, color=[UP if v >= 0 else DOWN for v in vals], height=0.6)
        labels = []
        for _, r in mv.iterrows():
            status = r["latest_status"] if isinstance(r["latest_status"], str) else "-"
            if isinstance(r["previous_status"], str) and r["previous_status"] != r["latest_status"]:
                status = f"{r['previous_status']} -> {status}"
            extra = f", {r['note']}" if r["note"] else ""
            labels.append(f"{r['name']}  ({status}{extra})")
        ax.set_yticks(ys)
        ax.set_ylim(-0.6, slots - 0.4)
        ax.set_yticklabels(labels, fontsize=9, color=INK)
        span = vals.abs().max()
        for k, v in enumerate(vals):
            ax.text(v + (0.015 if v >= 0 else -0.015) * span, ys[k], f"{v:+.3f}", va="center",
                    ha="left" if v >= 0 else "right", fontsize=8.5, color=INK)
        ax.set_xlim(min(0, vals.min()) - 0.18 * span, max(0, vals.max()) + 0.18 * span)
        ax.axvline(0, color="#9a9a9a", lw=1)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color("#cfcfcf")
        ax.grid(axis="x", color=GRID, lw=1)
        ax.set_axisbelow(True)
        ax.tick_params(axis="x", labelsize=8.5, labelcolor=SOFT, length=0)
        ax.tick_params(axis="y", length=0)
        ax.legend(handles=[Patch(color=UP, label="Higher in latest"), Patch(color=DOWN, label="Lower in latest")],
                  frameon=False, fontsize=9, loc="lower right", labelcolor=INK)
    fig.text(0.06, 0.012, "Every scenario, region and project in full: forecast_comparison.xlsx. "
             "Versions are archived in data/forecast_history/ by compare_forecasts.py.", fontsize=8.5, color=SOFT)
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def compare(prev_meta: dict, latest_meta: dict, output_dir: Path) -> int:
    prev, latest = load_version(prev_meta), load_version(latest_meta)
    nem = paired(prev["annual"], latest["annual"], ["scenario", "year"])
    regional = paired(prev["regional"], latest["regional"], ["scenario", "region", "year"])
    monthly = paired(prev["monthly"], latest["monthly"], ["scenario", "month"], value="average_demand_mw")
    movers = project_movers(prev["projects"], latest["projects"])

    print(f"\nLatest:   {latest_meta['id']}  {describe(latest_meta)}")
    print(f"Previous: {prev_meta['id']}  {describe(prev_meta)}")
    print(f"Inputs changed: {', '.join(inputs_changed(prev_meta, latest_meta)) or 'none recorded'}")
    show = [2026, 2027, 2028, 2029, 2030, 2036]
    print("\nNEM TWh change (latest - previous):")
    print("          " + "".join(f"{'FY' + str(y)[-2:]:>8}" for y in show))
    for s in SCENARIOS:
        d = nem[nem["scenario"] == s].set_index("year")["change"]
        print(f"  {s:<8}" + "".join(f"{d.get(y, 0):>+8.3f}" for y in show))
    top = movers[movers["scenario"] == "medium"].head(5)
    if not top.empty:
        print("\nTop medium FY27-29 movers (TWh):")
        for _, r in top.iterrows():
            print(f"  {r['fy27_29_change_twh']:+.3f}  {r['name']}")

    output_dir.mkdir(parents=True, exist_ok=True)
    failed = False
    for name, writer in (("forecast_comparison.png", lambda p: write_png(p, prev_meta, latest_meta, nem, regional,
                                                                          monthly, movers)),
                         ("forecast_comparison.xlsx", lambda p: write_workbook(p, prev_meta, latest_meta, nem,
                                                                               regional, movers))):
        try:
            writer(output_dir / name)
            print(f"Wrote {output_dir / name}")
        except PermissionError:
            failed = True
            print(f"Could not write {output_dir / name}: is it open in Excel? Close it and rerun.")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--forecast-dir", type=Path, default=FORECAST_DIR)
    ap.add_argument("--history-dir", type=Path, default=HISTORY_DIR)
    ap.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    ap.add_argument("--snapshot", help="snapshot the forecast was built from (recorded in meta.json)")
    ap.add_argument("--label", help="short note for this version, e.g. 'Dec 2026 review decisions applied'")
    ap.add_argument("--previous", help="compare against this version (stamp prefix or label)")
    ap.add_argument("--archive-only", action="store_true")
    ap.add_argument("--inputs-root", type=Path, default=ROOT, help="repo the forecast was built from (backfills)")
    ap.add_argument("--version-time", help="ISO time to file the version under (backfills)")
    args = ap.parse_args(argv)

    latest = archive(args.forecast_dir, args.history_dir, args.inputs_root, args.snapshot, args.label,
                     parse_time(args.version_time) if args.version_time else None)
    if args.archive_only:
        return 0
    versions = load_versions(args.history_dir)
    latest = next(v for v in versions if v["id"] == latest["id"])
    previous = choose_previous(versions, latest, args.previous)
    if previous is None:
        print("No earlier forecast version archived yet; the comparison starts from the next change.")
        return 0
    return compare(previous, latest, args.output_dir)


if __name__ == "__main__":
    raise SystemExit(main())
