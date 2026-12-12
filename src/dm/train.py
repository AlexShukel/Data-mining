"""Train the deployed forecaster on the extracts and save it in one file.

    dm-train [--raw data/raw] [--model models/forecaster.joblib] [--until 2026-09-28]"""
from __future__ import annotations

import argparse
import json
import time

from dm import deploy


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", default="data/raw", help="folder with the four extract files")
    ap.add_argument("--model", default="models/forecaster.joblib", help="file to write")
    ap.add_argument("--until", default=None, help="Monday of the last week to train on (default: last complete week)")
    a = ap.parse_args()
    start = time.perf_counter()
    bundle = deploy.train(a.raw, a.until)
    path = deploy.save(bundle, a.model)
    meta = bundle["meta"]
    for w in meta["warnings"]:
        print(f"warning: {w}")
    print(f"trained on {meta['rows']} rows, {meta['series']} series {json.dumps(meta['series_by_group'])}, "
          f"weeks {meta['first_target_week']} to {meta['last_week']}")
    print(f"wrote {path} ({path.stat().st_size / 1e6:.1f} MB) in {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    main()
