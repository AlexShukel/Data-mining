import pandas as pd
import pytest
from conftest import write_raw
from dm import panel as pn
from dm import t2


@pytest.mark.parametrize("last_day, monday", [
    ("2026-11-25", "2026-11-16"),  # Wednesday: week 48 is incomplete, week 47 is the last
    ("2026-11-22", "2026-11-16"),  # Sunday: its own week is complete
    ("2026-11-21", "2026-11-09"),  # Saturday: its own week is incomplete
    ("2026-11-23", "2026-11-16"),  # Monday
])
def test_last_complete_week(last_day, monday):
    assert pn.last_complete_week(pd.Timestamp(last_day)) == pd.Timestamp(monday)


def test_build_inputs_panel_ends_at_last_complete_week(tmp_path):
    write_raw(tmp_path)
    pick = pd.read_csv(tmp_path / "pickups_day.csv")
    pick = pick[pick["DAY"] <= "2026-08-26"]  # last pickup is a Wednesday
    pick.to_csv(tmp_path / "pickups_day.csv", index=False)
    later = "2026-09-09"  # two weeks after that Wednesday
    d = pd.read_csv(tmp_path / "deliveries_day.csv")
    d = pd.concat([d, d.iloc[[0]].assign(DAY=later)])
    d.to_csv(tmp_path / "deliveries_day.csv", index=False)
    o = pd.read_csv(tmp_path / "orderbook_day.csv")
    o = pd.concat([o, o.iloc[[0]].assign(PICKUP_DAY=later, SUBMIT_DAY="2026-09-02")])
    o.to_csv(tmp_path / "orderbook_day.csv", index=False)
    panel = t2.build_inputs(tmp_path)["panel"]
    assert panel["week_start"].max() == pd.Timestamp("2026-08-17")
