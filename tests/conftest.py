"""Shared test helpers: a tiny synthetic raw directory (upper-case headers, as SQLcl writes them)."""
import pandas as pd

CITIES = ["Zzhubtown", "Zzsiteburg", "Zzsmallville"]


def write_raw(path) -> None:
    hub_days = pd.date_range("2024-01-01", "2026-08-30", freq="2D")
    site_days = [pd.Timestamp("2025-09-01") + pd.Timedelta(days=21 * k) for k in range(10)]
    small_days = pd.date_range("2025-03-03", periods=3, freq="30D")
    pick, deliv, ob = [], [], []
    for loc, days, veh in [(1, hub_days, 6), (2, site_days, 40), (3, small_days, 4)]:
        for d in days:
            pick.append({"day": d.date(), "loc_id": loc, "vehicles": veh, "vehicles_plan_fallback": 0,
                         "truck_trips": 1, "distinct_destinations": 2, "distinct_dest_countries": 1,
                         "domestic_vehicles": 0, "avg_load_delay_days": None})
            deliv.append({"day": d.date(), "loc_id": loc, "vehicles": veh, "vehicles_plan_fallback": 1,
                          "truck_trips": 1})
            ob.append({"pickup_day": d.date(), "submit_day": (d - pd.Timedelta(days=3)).date(), "loc_id": loc,
                       "request_type": "CON", "requests": 1, "vehicles_requested": veh,
                       "vehicles_ordered": veh})
    ob.append({"pickup_day": "2025-05-05", "submit_day": "2025-05-09", "loc_id": 1, "request_type": "CON",
               "requests": 1, "vehicles_requested": 5, "vehicles_ordered": 5})  # negative lead: dropped
    locs = [{"loc_id": i + 1, "loc_country": c, "loc_zip_region": None, "loc_city": city, "lat": 50.0,
             "lon": 10.0, "loc_tz_name": "Europe/Berlin"} for i, (c, city) in enumerate(zip("DE DE PL".split(), CITIES))]
    for name, rows in [("pickups_day", pick), ("deliveries_day", deliv), ("orderbook_day", ob),
                       ("locations", locs)]:
        df = pd.DataFrame(rows)
        df.columns = [c.upper() for c in df.columns]
        df.to_csv(path / f"{name}.csv", index=False)
