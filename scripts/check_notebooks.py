"""Check the saved outputs of the research-flow notebooks 02 to 07.

Fails (exit code 1) when an output
- contains a city name of a loading location (a location that appears in data/raw/pickups_day.csv),
- contains the id of a location that has its own series, as a standalone token,
- is an error, a stderr stream or a warning,
- contains an absolute path of this machine,
or when a code cell was not executed.

City rule: a name of 4 letters or more is matched as a whole word, case-insensitive, also without
accents. A name of 3 letters or fewer is matched as a whole word with a case-sensitive match (also
without accents), because in lower case it is as likely to be an ordinary word ("hof", "bad").
Id rule: the ids are those of the locations selected by `dm.panel.select_locations`, taken from
`dm.t2.build_inputs` (the same call as task 2); the number must not touch a letter, digit, or a
decimal or thousands separator.

    python scripts/check_notebooks.py [notebook.ipynb ...]      (default: notebooks 02 to 07)"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from dm import t2  # noqa: E402

NOTEBOOKS = ["02_quality_split_baselines", "03_eda", "04_features", "05_models", "06_deployment",
             "07_review_additions"]
MIN_CITY_LETTERS = 4  # shorter names are matched case-sensitively


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def _fold(s: str) -> str:
    return _ascii(s).lower()


def sensitive_terms(raw: Path) -> tuple[list[str], list[str], list[str]]:
    """(city names of the loading locations with 4 letters or more, those with 3 letters or fewer,
    ids of the locations that have their own series)."""
    inp = t2.build_inputs(raw)
    ext, series_map = inp["ext"], inp["series_map"]
    loc = ext["locations"]
    loading = loc[loc["loc_id"].isin(ext["pickups"]["loc_id"].unique())]
    names = sorted({c.strip() for c in loading["loc_city"].dropna() if c.strip()})
    cities = [c for c in names if len(c) >= MIN_CITY_LETTERS]
    short = [c for c in names if len(c) < MIN_CITY_LETTERS]
    ids = sorted(series_map.loc[series_map["kind"] == "location", "loc_id"].astype(str))
    return cities, short, ids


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


def problems(nb: dict, cities: list[str], ids: list[str], root: str,
             short: list[str] = ()) -> list[str]:
    """Problems by cell and rule only; a found name or id is never repeated in the report."""
    found = []
    city_re = [re.compile(r"(?<![a-z])" + re.escape(_fold(c)) + r"(?![a-z])") for c in cities]
    short_re = [re.compile(r"(?<!\w)" + re.escape(_ascii(c)) + r"(?!\w)") for c in short]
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
        plain = _ascii(text)
        found += [f"cell {cell}: short city name no. {k}" for k, rx in enumerate(short_re)
                  if rx.search(plain)]
        found += [f"cell {cell}: location id no. {k}" for k, rx in enumerate(id_re) if rx.search(text)]
    meta = json.dumps(nb.get("metadata", {}))
    if root in meta or "/Users/" in meta:
        found.append("metadata: absolute path")
    return found


def main(argv: list[str]) -> int:
    paths = [Path(a) for a in argv] or [ROOT / "notebooks" / f"{n}.ipynb" for n in NOTEBOOKS]
    cities, short, ids = sensitive_terms(ROOT / "data" / "raw")
    bad = 0
    for p in paths:
        found = problems(json.loads(p.read_text()), cities, ids, str(ROOT), short)
        print(f"{p.name}: {'ok' if not found else str(len(found)) + ' problem(s)'}")
        for f in found:
            print("  " + f)
        bad += len(found)
    print(f"checked {len(cities) + len(short)} city names ({len(short)} of 3 letters or fewer, "
          f"case-sensitive) and {len(ids)} location ids")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
