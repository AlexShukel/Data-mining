"""Data quality audit of the four aggregated extracts: completeness, uniqueness, validity, referential
integrity, timeliness and plan-fallback share. Pure functions over the dict from panel.load_extracts."""
from __future__ import annotations

import pandas as pd

KEYS = {
    "pickups": ["day", "loc_id"],
    "deliveries": ["day", "loc_id"],
    "orderbook": ["pickup_day", "submit_day", "loc_id", "request_type"],
    "locations": ["loc_id"],
}
DATE_COLUMNS = {"pickups": ["day"], "deliveries": ["day"], "orderbook": ["pickup_day", "submit_day"]}
VOLUME_COL = {"pickups": "vehicles", "deliveries": "vehicles", "orderbook": "vehicles_requested"}
FIRST_DAY = pd.Timestamp("2015-01-01")
MAX_PER_REQUEST = 120
MAX_LEAD_DAYS = 180


def completeness(ext: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per (extract, column): rows, missing cells and their share."""
    rows = []
    for name, df in ext.items():
        for col in df.columns:
            missing = int(df[col].isna().sum())
            rows.append({"extract": name, "column": col, "rows": len(df), "missing": missing,
                         "missing_share": missing / len(df) if len(df) else 0.0})
    return pd.DataFrame(rows, columns=["extract", "column", "rows", "missing", "missing_share"])


def uniqueness(ext: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Per extract: rows repeating a natural key (every occurrence after the first) and identical rows."""
    rows = [{"extract": name, "rows": len(df), "duplicate_keys": int(df.duplicated(KEYS[name]).sum()),
             "duplicate_rows": int(df.duplicated().sum())} for name, df in ext.items()]
    return pd.DataFrame(rows, columns=["extract", "rows", "duplicate_keys", "duplicate_rows"])


def _col(df: pd.DataFrame, name: str) -> pd.Series:
    if name not in df.columns:
        raise KeyError(name)
    return df[name]


def validity(ext: dict[str, pd.DataFrame], extract_date) -> pd.DataFrame:
    """Count violations of each named rule. Missing values are not violations (see completeness),
    except for the country code."""
    end = pd.Timestamp(extract_date)
    rules: list[tuple[str, str, pd.Series]] = []

    def add(extract: str, rule: str, bad: pd.Series) -> None:
        rules.append((extract, rule, bad))

    for name in ("pickups", "deliveries"):
        df = ext[name]
        veh, fb, trips = _col(df, "vehicles"), _col(df, "vehicles_plan_fallback"), _col(df, "truck_trips")
        day = _col(df, "day")
        add(name, "vehicles >= 1", veh < 1)
        add(name, "0 <= vehicles_plan_fallback <= vehicles", (fb < 0) | (fb > veh))
        add(name, "1 <= truck_trips <= vehicles", (trips < 1) | (trips > veh))
        if name == "pickups":
            dom = _col(df, "domestic_vehicles")
            add(name, "0 <= domestic_vehicles <= vehicles", (dom < 0) | (dom > veh))
            add(name, "distinct_dest_countries <= distinct_destinations",
                _col(df, "distinct_dest_countries") > _col(df, "distinct_destinations"))
        add(name, "day within 2015-01-01 and extract date", (day < FIRST_DAY) | (day > end))

    ob = ext["orderbook"]
    req, requested = _col(ob, "requests"), _col(ob, "vehicles_requested")
    ordered = _col(ob, "vehicles_ordered")
    lead = (_col(ob, "pickup_day") - _col(ob, "submit_day")).dt.days
    add("orderbook", "requests >= 1", req < 1)
    add("orderbook", "vehicles_requested >= 1", requested < 1)
    add("orderbook", "0 <= vehicles_ordered <= vehicles_requested", (ordered < 0) | (ordered > requested))
    add("orderbook", "submit_day <= pickup_day", lead < 0)
    add("orderbook", f"lead time <= {MAX_LEAD_DAYS} days", lead > MAX_LEAD_DAYS)
    add("orderbook", f"vehicles_requested / requests <= {MAX_PER_REQUEST}",
        requested / req > MAX_PER_REQUEST)

    loc = ext["locations"]
    lat, lon, country = _col(loc, "lat"), _col(loc, "lon"), _col(loc, "loc_country")
    add("locations", "lat in [-90, 90] and lon in [-180, 180]",
        (lat < -90) | (lat > 90) | (lon < -180) | (lon > 180))
    add("locations", "loc_country is a two-letter upper-case code",
        ~country.fillna("").astype(str).str.fullmatch(r"[A-Z]{2}"))

    return pd.DataFrame([{"extract": e, "rule": r, "violations": int(bad.sum()), "rows": len(bad)}
                         for e, r, bad in rules], columns=["extract", "rule", "violations", "rows"])


def referential(ext: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """loc_ids used by the fact extracts that are absent from locations, with rows and vehicles affected."""
    known = set(ext["locations"]["loc_id"])
    rows = []
    for name in ("pickups", "deliveries", "orderbook"):
        df = ext[name]
        orphan = ~df["loc_id"].isin(known)
        rows.append({"extract": name, "loc_ids": int(df["loc_id"].nunique()),
                     "loc_ids_missing_in_locations": int(df.loc[orphan, "loc_id"].nunique()),
                     "rows_affected": int(orphan.sum()),
                     "vehicles_affected": int(df.loc[orphan, VOLUME_COL[name]].sum())})
    return pd.DataFrame(rows, columns=["extract", "loc_ids", "loc_ids_missing_in_locations",
                                       "rows_affected", "vehicles_affected"])


def timeliness(ext: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """First and last date per date column."""
    rows = [{"extract": name, "column": col, "first": ext[name][col].min(), "last": ext[name][col].max()}
            for name, cols in DATE_COLUMNS.items() for col in cols]
    return pd.DataFrame(rows, columns=["extract", "column", "first", "last"])


def plan_fallback_share(ext: dict[str, pd.DataFrame]) -> dict[str, dict[str, float]]:
    """Share of vehicles whose date comes from the plan fallback rather than the actual event."""
    out = {}
    for name in ("pickups", "deliveries"):
        total = int(ext[name]["vehicles"].sum())
        fallback = int(ext[name]["vehicles_plan_fallback"].sum())
        out[name] = {"vehicles": total, "vehicles_plan_fallback": fallback,
                     "share": fallback / total if total else 0.0}
    return out


def audit(ext: dict[str, pd.DataFrame], extract_date) -> dict[str, pd.DataFrame | dict]:
    """All checks in one bundle."""
    return {
        "completeness": completeness(ext),
        "uniqueness": uniqueness(ext),
        "validity": validity(ext, extract_date),
        "referential": referential(ext),
        "timeliness": timeliness(ext),
        "plan_fallback": plan_fallback_share(ext),
    }
