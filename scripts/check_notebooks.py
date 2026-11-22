"""Check the saved outputs of the research-flow notebooks 02, 03 and 04.

Fails (exit code 1) when an output
- contains a city name of a loading location (a location that appears in data/raw/pickups_day.csv),
- contains the id of a location that has its own series, as a standalone token,
- is an error, a stderr stream or a warning,
- contains an absolute path of this machine,
or when a code cell was not executed.

City rule: a name is matched as a whole word, case-insensitive, also without accents. Names of 3 letters or
fewer are skipped, because they are as likely to be ordinary words ("Hof", "Bad") as places.
Id rule: the number must not touch a letter, digit, or a decimal or thousands separator.

    python scripts/check_notebooks.py [notebook.ipynb ...]      (default: the three notebooks)"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOKS = ["02_quality_split_baselines", "03_eda", "04_features"]
MIN_CITY_LETTERS = 4


def _fold(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def sensitive_terms(raw: Path) -> tuple[list[str], list[str]]:
    """(city names of the loading locations, ids of the locations that have their own series)."""
    pickups = pd.read_csv(raw / "pickups_day.csv")
    pickups.columns = [c.lower() for c in pickups.columns]
    loc = pd.read_csv(raw / "locations.csv")
    loc.columns = [c.lower() for c in loc.columns]
    loading = loc[loc["loc_id"].isin(pickups["loc_id"].unique())]
    cities = sorted({c.strip() for c in loading["loc_city"].dropna() if len(c.strip()) >= MIN_CITY_LETTERS})
    # same rule as dm.panel.select_locations(months=12, min_vehicles=300)
    day = pd.to_datetime(pickups["day"])
    recent = pickups[day >= day.max() - pd.DateOffset(months=12)].groupby("loc_id")["vehicles"].sum()
    ids = sorted(str(i) for i in recent[recent >= 300].index)
    return cities, ids


def output_texts(nb: dict) -> list[tuple[int, str]]:
    """(cell index, text) of every text-like output; problems of the cell itself are marked with @@."""
    out = []
    for i, cell in enumerate(nb["cells"]):
        if cell["cell_type"] != "code":
            continue
        if cell.get("execution_count") is None:
            out.append((i, "@@NOT_EXECUTED"))
        for o in cell.get("outputs", []):
            if o["output_type"] == "error":
                out.append((i, "@@ERROR " + o.get("ename", "")))
            elif o["output_type"] == "stream":
                text = "".join(o["text"])
                out.append((i, "@@STDERR" if o["name"] == "stderr" else text))
            else:
                for mime, val in o.get("data", {}).items():
                    if mime.startswith("text/"):
                        out.append((i, "".join(val) if isinstance(val, list) else val))
    return out


def problems(nb: dict, cities: list[str], ids: list[str], root: str) -> list[str]:
    """Problems by cell and rule only; a found name or id is never repeated in the report."""
    found = []
    city_re = [re.compile(r"(?<![a-z])" + re.escape(_fold(c)) + r"(?![a-z])") for c in cities]
    id_re = [re.compile(rf"(?<![\w.,]){i}(?!\w)(?!\.\d)(?!,\d)") for i in ids]
    for cell, text in output_texts(nb):
        if text.startswith("@@"):
            found.append(f"cell {cell}: {text[2:]}")
            continue
        if re.search(r"warning|traceback", text, re.I):
            found.append(f"cell {cell}: warning or traceback text")
        if root in text or "/Users/" in text:
            found.append(f"cell {cell}: absolute path")
        folded = _fold(text)
        found += [f"cell {cell}: city name no. {k}" for k, rx in enumerate(city_re) if rx.search(folded)]
        found += [f"cell {cell}: location id no. {k}" for k, rx in enumerate(id_re) if rx.search(text)]
    meta = json.dumps(nb.get("metadata", {}))
    if root in meta or "/Users/" in meta:
        found.append("metadata: absolute path")
    return found


def main(argv: list[str]) -> int:
    paths = [Path(a) for a in argv] or [ROOT / "notebooks" / f"{n}.ipynb" for n in NOTEBOOKS]
    cities, ids = sensitive_terms(ROOT / "data" / "raw")
    bad = 0
    for p in paths:
        found = problems(json.loads(p.read_text()), cities, ids, str(ROOT))
        print(f"{p.name}: {'ok' if not found else str(len(found)) + ' problem(s)'}")
        for f in found:
            print("  " + f)
        bad += len(found)
    print(f"checked {len(cities)} city names and {len(ids)} location ids")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
