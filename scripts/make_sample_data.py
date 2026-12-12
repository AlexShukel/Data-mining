"""Write a made-up copy of the four extract files to data/sample/, so that the commands can be run without
the company data. Same file names and columns as the real extracts; every number is random (fixed seed),
the locations and their ids are invented. The results on it mean nothing: it only shows that the code runs.

    python scripts/make_sample_data.py [--out data/sample]"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

FIRST, LAST = "2023-01-02", "2026-11-22"  # a Monday and a Sunday
COUNTRIES = ["DE", "PL", "LT", "NL"]


def locations(rng) -> pd.DataFrame:
    rows = []
    for i in range(30):
        kind = "hub" if i < 2 else "site" if i < 8 else "small"
        rows.append({"loc_id": 9000 + i, "loc_country": COUNTRIES[i % len(COUNTRIES)], "loc_zip_region": None,
                     "loc_city": f"Sample town {i + 1}", "lat": round(rng.uniform(48, 56), 2),
                     "lon": round(rng.uniform(5, 25), 2), "loc_tz_name": "Europe/Berlin", "role": kind})
    return pd.DataFrame(rows)


def daily_pickups(rng, locs: pd.DataFrame) -> pd.DataFrame:
    days = pd.date_range(FIRST, LAST, freq="D")
    workday = days.day_of_week < 5
    season = 1 + 0.3 * np.sin(2 * np.pi * (days.day_of_year / 365.25 - 0.55))  # busier in autumn
    rows = []
    for loc in locs.itertuples():
        if loc.role == "hub":
            veh = rng.poisson(25 * season * np.where(workday, 1.0, 0.15))  # a little on weekends
        elif loc.role == "site":  # campaigns of a few weeks with long gaps between them
            active = np.zeros(len(days), dtype=bool)
            for start in rng.choice(len(days) - 40, size=6, replace=False):
                active[start:start + rng.integers(14, 40)] = True
            veh = rng.poisson(12, len(days)) * active * workday
        else:
            veh = rng.poisson(4, len(days)) * (rng.random(len(days)) < 0.02) * workday
        keep = veh > 0
        rows.append(pd.DataFrame({"day": days[keep], "loc_id": loc.loc_id, "vehicles": veh[keep]}))
    return pd.concat(rows, ignore_index=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="data/sample")
    out = Path(ap.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(0)
    locs = locations(rng)
    pick = daily_pickups(rng, locs)
    trips = np.ceil(pick["vehicles"] / 8).astype(int)
    pickups = pick.assign(vehicles_plan_fallback=0, truck_trips=trips, distinct_destinations=trips,
                          distinct_dest_countries=1, domestic_vehicles=0, avg_load_delay_days=None)
    shuffled = pick.assign(loc_id=rng.permutation(pick["loc_id"].to_numpy()))  # deliveries: other places
    deliveries = (shuffled.groupby(["day", "loc_id"], as_index=False)["vehicles"].sum()
                  .assign(vehicles_plan_fallback=0, truck_trips=lambda d: np.ceil(d["vehicles"] / 8).astype(int)))
    lead = pd.to_timedelta(rng.integers(0, 6, len(pick)), unit="D")
    orderbook = pd.DataFrame({
        "pickup_day": pick["day"], "submit_day": pick["day"] - lead, "loc_id": pick["loc_id"],
        "request_type": "CON", "requests": 1,
        "vehicles_requested": np.maximum(1, pick["vehicles"] + rng.integers(-2, 3, len(pick))),
        "vehicles_ordered": pick["vehicles"]})
    for name, df in (("pickups_day", pickups), ("deliveries_day", deliveries), ("orderbook_day", orderbook),
                     ("locations", locs.drop(columns="role"))):
        df.to_csv(out / f"{name}.csv", index=False, date_format="%Y-%m-%d")
        print(f"{out / name}.csv: {len(df)} rows")


if __name__ == "__main__":
    main()
