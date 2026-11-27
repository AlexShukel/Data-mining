"""Course task 2 entry point: data quality audit, split description and baseline benchmark on the real
extracts. Writes aggregates only (no row-level data, no city names, no label -> loc_id mapping) to report/t2/.

    python -m dm.t2 [--raw data/raw] [--out report/t2] [--extract-date YYYY-MM-DD]

Without --extract-date the extract date is the latest submit_day in the order book."""
from __future__ import annotations

import argparse
import json
import string
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from dm import baselines as bl  # noqa: E402
from dm import panel as pn  # noqa: E402
from dm import quality, viz  # noqa: E402

GROUPS = ("hub", "campaign site", "country aggregate")
SPLITS = ("history", "train", "validation", "test")
RULES = ("seasonal_naive", "recent_mean", "order_book", "order_book_incl_monday")
MAIN_RULES = RULES[:3]  # rules known at the origin; the Monday variant is a sensitivity check
RULE_NAMES = {"seasonal_naive": "same week last year", "recent_mean": "mean of last 4 weeks",
              "order_book": "requests known at the origin"}
GROUP_TITLES = {"hub": "Hubs", "campaign site": "Campaign sites", "country aggregate": "Country groups"}
SPLIT_COLORS = {"history": "#e4e4e0", "train": "#cde2fb", "validation": "#fbe3d6", "test": "#d6f0e5"}


def _key(group: str) -> str:
    return group.replace(" ", "_")


def _iso(week_start: pd.Timestamp) -> str:
    y, w, _ = week_start.isocalendar()
    return f"{y}-{w:02d}"


def _letter(i: int) -> str:
    """A, B, ..., Z, AA, AB, ..."""
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = string.ascii_uppercase[r] + s
    return s


def write_quality(audit: dict, out: Path) -> None:
    for name in ("completeness", "uniqueness", "validity", "referential", "timeliness"):
        audit[name].to_csv(out / f"quality_{name}.csv", index=False)
    fb = pd.DataFrame([{"extract": k, **v} for k, v in audit["plan_fallback"].items()])
    fb.to_csv(out / "quality_plan_fallback.csv", index=False)


def cleaning_table(raw_ob: pd.DataFrame, clean_ob: pd.DataFrame) -> pd.DataFrame:
    before_v, kept_v = int(raw_ob["vehicles_requested"].sum()), int(clean_ob["vehicles_requested"].sum())
    return pd.DataFrame({
        "measure": ["rows", "vehicles_requested"],
        "before": [len(raw_ob), before_v],
        "dropped": [len(raw_ob) - len(clean_ob), before_v - kept_v],
        "kept": [len(clean_ob), kept_v]})


def split_table(panel: pd.DataFrame, groups: pd.Series) -> pd.DataFrame:
    p = panel.assign(group=panel["series_id"].map(groups))
    rows = []
    for split in SPLITS:
        for group in ("all",) + GROUPS:
            x = p[(p["split"] == split) & ((p["group"] == group) if group != "all" else True)]
            if x.empty:
                continue
            first, last = x["week_start"].min(), x["week_start"].max()
            rows.append({"split": split, "group": group, "first_week": _iso(first), "last_week": _iso(last),
                         "weeks": x["week_start"].nunique(), "series": x["series_id"].nunique(),
                         "rows": len(x), "vehicles": int(x["vehicles"].sum()),
                         "mean_vehicles_per_series_week": x["vehicles"].mean(),
                         "zero_share": float((x["vehicles"] == 0).mean())})
    return pd.DataFrame(rows)


def series_labels(panel: pd.DataFrame, groups: pd.Series) -> dict[str, str]:
    """Anonymous labels: Hub A, Hub B, ..., then Site C, ... (one running letter), by validation vehicles."""
    val = panel[panel["split"] == "validation"].groupby("series_id")["vehicles"].sum()
    labels, i = {}, 0
    for group, prefix in (("hub", "Hub"), ("campaign site", "Site")):
        ids = [s for s in groups.index[groups == group]]
        for sid in sorted(ids, key=lambda s: (-val.get(s, 0), s)):
            labels[sid] = f"{prefix} {_letter(i)}"
            i += 1
    for sid in groups.index[groups == "country aggregate"]:
        labels[sid] = sid
    return labels


def baseline_tables(ev: pd.DataFrame, labels: dict[str, str]) -> dict[str, pd.DataFrame]:
    by_gh = bl.relative_mae(bl.score(ev, ["rule", "group", "h"]))
    by_g = bl.relative_mae(bl.score(ev, ["rule", "group"]))
    by_s = bl.score(ev.assign(series=ev["series_id"].map(labels)), ["rule", "group", "series"])
    return {"baselines_by_group_h": by_gh, "baselines_by_group": by_g, "baselines_by_series": by_s}


def fig_split(panel: pd.DataFrame, path: Path) -> None:
    viz.use_style()
    total = panel.groupby("week_start")["vehicles"].sum()
    end = total.index.max() + pd.Timedelta(days=7)
    starts = {s: panel.loc[panel["split"] == s, "week_start"].min() for s in SPLITS}
    fig, ax = plt.subplots(figsize=(7, 2.8))
    ordered = [s for s in SPLITS if pd.notna(starts[s])]
    for i, s in enumerate(ordered):
        right = starts[ordered[i + 1]] if i + 1 < len(ordered) else end
        ax.axvspan(starts[s], right, color=SPLIT_COLORS[s], lw=0, zorder=0)
        ax.text(starts[s] + (right - starts[s]) / 2, 1.02, "training" if s == "train" else s,
                transform=ax.get_xaxis_transform(), ha="center", va="bottom", fontsize=8)
    ax.plot(total.index, total.to_numpy(), color=viz.HUB, lw=0.9)
    ax.set_xlim(total.index.min(), end)
    ax.set_ylim(bottom=0)
    ax.set_ylabel("vehicles per week")
    viz.thousands(ax)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_baselines(by_gh: pd.DataFrame, path: Path) -> None:
    viz.use_style()
    fig, axes = plt.subplots(1, 3, figsize=(7, 2.6))
    colors = dict(zip(MAIN_RULES, viz.PALETTE))
    for ax, group in zip(axes, GROUPS):
        for rule in MAIN_RULES:
            d = by_gh[(by_gh["group"] == group) & (by_gh["rule"] == rule)].sort_values("h")
            ax.plot(d["h"], d["mae"], marker="o", color=colors[rule], label=RULE_NAMES[rule])
        ax.set_title(GROUP_TITLES[group], fontsize=9)
        ax.set_xticks(list(bl.HORIZONS))
        ax.set_xlabel("horizon (weeks)")
        ax.set_ylim(bottom=0)
    axes[0].set_ylabel("MAE (vehicles)")
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=3, fontsize=8)
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    fig.savefig(path)
    plt.close(fig)


def _num(x):
    """Plain JSON number: NaN -> None, floats rounded to 3 decimals, numpy scalars unwrapped."""
    if isinstance(x, (float, np.floating)):
        return None if np.isnan(x) else round(float(x), 3)
    if isinstance(x, np.integer):
        return int(x)
    return x


def build_numbers(ext, audit, cleaning, series_map, panel, groups, tables, last_load, extract_date) -> dict:
    n: dict = {"extract_date": str(pd.Timestamp(extract_date).date())}
    comp, uniq, val, ref = audit["completeness"], audit["uniqueness"], audit["validity"], audit["referential"]
    for e in ext:
        n[f"rows_{e}"] = len(ext[e])
    n["missing_cells_total"] = int(comp["missing"].sum())
    has = comp[comp["missing"] > 0]
    n["columns_with_missing"] = [f"{r.extract}.{r.column}" for r in has.itertuples()]
    for r in has.itertuples():
        n[f"missing_cells_{r.extract}_{r.column}"] = int(r.missing)
    for r in uniq.itertuples():
        n[f"duplicate_keys_{r.extract}"] = r.duplicate_keys
    for e, g in val.groupby("extract"):
        n[f"validity_violations_{e}"] = int(g["violations"].sum())
        top = g[g["violations"] > 0].nlargest(3, "violations")
        n[f"validity_top_rules_{e}"] = [f"{r.rule}: {r.violations}" for r in top.itertuples()]
    for r in ref.itertuples():
        n[f"referential_{r.extract}_loc_ids_missing"] = r.loc_ids_missing_in_locations
        n[f"referential_{r.extract}_rows_affected"] = r.rows_affected
        n[f"referential_{r.extract}_vehicles_affected"] = r.vehicles_affected
    for e, v in audit["plan_fallback"].items():
        n[f"plan_fallback_share_{e}"] = v["share"]
    n["orderbook_rows_dropped"] = int(cleaning.loc[0, "dropped"])
    n["orderbook_vehicles_dropped"] = int(cleaning.loc[1, "dropped"])
    n["orderbook_rows_before"] = int(cleaning.loc[0, "before"])
    n["orderbook_vehicles_before"] = int(cleaning.loc[1, "before"])
    kinds = series_map.drop_duplicates("series_id")["series_id"].map(groups)
    for g in GROUPS:
        n[f"n_series_{_key(g)}"] = int((kinds == g).sum())
    n["n_series_total"] = int(len(kinds))
    n["panel_rows"] = len(panel)
    n["panel_weeks"] = int(panel["week_start"].nunique())
    for s in SPLITS:
        x = panel[panel["split"] == s]
        n[f"weeks_{s}"] = int(x["week_start"].nunique())
        n[f"rows_{s}"] = len(x)
    n["last_pickup_date"] = str(last_load.date())
    by_g, by_gh = tables["baselines_by_group"], tables["baselines_by_group_h"]
    for g in GROUPS:
        for rule in RULES:
            r = by_g[(by_g["group"] == g) & (by_g["rule"] == rule)]
            for col, name in (("mae", "mae"), ("wape", "wape"), ("mae_trucks", "mae_trucks")):
                n[f"{name}_{_key(g)}_{rule}"] = r[col].iloc[0] if len(r) else None
        main = by_g[(by_g["group"] == g) & by_g["rule"].isin(MAIN_RULES)].dropna(subset=["mae"])
        n[f"best_rule_{_key(g)}_pooled"] = main.loc[main["mae"].idxmin(), "rule"] if len(main) else None
        for h in bl.HORIZONS:
            m = by_gh[(by_gh["group"] == g) & (by_gh["h"] == h) & by_gh["rule"].isin(MAIN_RULES)]
            m = m.dropna(subset=["mae"])
            n[f"best_rule_{_key(g)}_h{h}"] = m.loc[m["mae"].idxmin(), "rule"] if len(m) else None
    return {k: ([_num(i) for i in v] if isinstance(v, list) else _num(v)) for k, v in n.items()}


def build_inputs(raw_dir) -> dict:
    """Extracts, selected series, cleaned order book, weekly panel (with `split`) and series groups.
    The panel ends at the last complete ISO week of the pickup data (its Sunday is not after the last pickup day)."""
    ext = pn.load_extracts(raw_dir)
    series_map = pn.select_locations(ext["pickups"], ext["locations"], months=12, min_vehicles=300)
    ob_clean = pn.clean_orderbook(ext["orderbook"])
    panel = pn.build_weekly_panel(ext, series_map, start="2015-01-05",
                                end=pn.last_complete_week(ext["pickups"]["day"].max()))
    panel["split"] = pn.time_split(panel)
    return {"ext": ext, "series_map": series_map, "ob_clean": ob_clean, "panel": panel,
            "groups": bl.series_groups(panel)}


def run(raw_dir, out_dir, extract_date=None) -> dict:
    """extract_date defaults to the latest submit_day in the order book (the day the extract was taken)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    inp = build_inputs(raw_dir)
    ext, series_map, ob_clean, panel, groups = (inp[k] for k in (
        "ext", "series_map", "ob_clean", "panel", "groups"))
    if extract_date is None:
        extract_date = ext["orderbook"]["submit_day"].max()
    audit = quality.audit(ext, extract_date)
    write_quality(audit, out)

    cleaning = cleaning_table(ext["orderbook"], ob_clean)
    cleaning.to_csv(out / "orderbook_cleaning.csv", index=False)

    split_table(panel, groups).to_csv(out / "split.csv", index=False)

    val_weeks = sorted(panel.loc[panel["split"] == "validation", "week_start"].unique())
    ev = bl.evaluate(panel, ob_clean, series_map, val_weeks)
    tables = baseline_tables(ev, series_labels(panel, groups))
    for name, df in tables.items():
        df.to_csv(out / f"{name}.csv", index=False)

    fig_split(panel, out / "fig_split.pdf")
    fig_baselines(tables["baselines_by_group_h"], out / "fig_baselines.pdf")

    numbers = build_numbers(ext, audit, cleaning, series_map, panel, groups, tables,
                            ext["pickups"]["day"].max(), extract_date)
    (out / "numbers.json").write_text(json.dumps(numbers, indent=2, ensure_ascii=False) + "\n")
    print_summary(numbers, tables["baselines_by_group"])
    return numbers


def print_summary(n: dict, by_group: pd.DataFrame) -> None:
    print(f"extract rows: pickups {n['rows_pickups']}, deliveries {n['rows_deliveries']}, "
          f"orderbook {n['rows_orderbook']}, locations {n['rows_locations']}; last load {n['last_pickup_date']}")
    print(f"missing cells {n['missing_cells_total']} in {n['columns_with_missing']}")
    print("validity violations: " + ", ".join(
        f"{e} {n[f'validity_violations_{e}']}" for e in ("pickups", "deliveries", "orderbook", "locations")))
    print(f"order book cleaning dropped {n['orderbook_rows_dropped']} rows, "
          f"{n['orderbook_vehicles_dropped']} vehicles")
    print(f"series: hub {n['n_series_hub']}, campaign site {n['n_series_campaign_site']}, "
          f"country aggregate {n['n_series_country_aggregate']}; panel rows {n['panel_rows']}")
    print("validation, all horizons pooled:")
    print(by_group[["group", "rule", "n", "n_dropped", "mae", "wape", "mae_trucks", "mae_rel"]]
          .round(3).to_string(index=False))
    print("best rule per group (pooled): " + ", ".join(
        f"{g}: {n[f'best_rule_{_key(g)}_pooled']}" for g in GROUPS))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--out", default="report/t2")
    ap.add_argument("--extract-date", default=None,
                    help="day the extracts were taken (default: latest submit_day in the order book)")
    a = ap.parse_args()
    run(a.raw, a.out, a.extract_date)


if __name__ == "__main__":
    main()
