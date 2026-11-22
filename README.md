# Data Mining — course project (VU MIF, 2026)

Solo project for the *Data Mining* course (Dr. Vytautas Paura). Follows CRISP-DM.

- **Reports (one repo per task):** [T1](https://github.com/AlexShukel/Data-mining-T1-Dataset-selection) · [T2](https://github.com/AlexShukel/Data-mining-T2-Data-collection) · [T3](https://github.com/AlexShukel/Data-mining-T3-Data-processing) · [T4](https://github.com/AlexShukel/Data-mining-T4-Modeling) · [T5](https://github.com/AlexShukel/Data-mining-T5-Deployment)
- **Dataset:** aggregated ALCS vehicle-transport data (weekly pickups per loading location), extracted with `sql/`
- **Goal / metric:** _TBD_

## Setup

```bash
uv sync                      # or: pip install -e .
cp .env.example .env         # ALCS Oracle credentials (office VPN needed)
make data                    # run the SQL extracts into data/raw/ (sql/extract_08.py)
make lab                     # JupyterLab
```

## Layout

```
data/raw/        CSV extracts from the ALCS database (gitignored)
data/processed/  cleaned / feature-engineered parquet (gitignored)
notebooks/       01_eda · 02_features · 03_models · 04_evaluation
src/dm/          reusable code: panel.py, viz.py, train.py, predict.py
scripts/         one-off shell helpers
models/          trained artifacts (gitignored)
report/          figures exported for the LaTeX report
```

## Course tasks

| # | Task | Status |
|---|------|--------|
| 1 | Dataset selection | ☐ |
| 2 | Data collection + baseline benchmark | ☑ |
| 3 | EDA, transformations, feature extraction | ☐ |
| 4 | Model creation, testing, explanation | ☐ |
| 5 | Deployment: env, docs, report | ☐ |

## Reproduce

```bash
make train      # trains all models, writes models/ and report/figures
make predict    # predictions for data/raw/test.csv -> submission.csv
docker build -t dm . && docker run --rm -v $PWD/data:/app/data dm make predict
```

## Notebooks

| Notebook | Needs | What it does |
|---|---|---|
| `notebooks/00_initial_reading.ipynb` | `data/raw/*.csv` (see `sql/README.md`) | first reading of the four extracts: size, types, missing values, date fallback, concentration across locations, top-10 weekly series 2025, truckload effect, yearly level per country, request types and lead time. Source of the task-1 report numbers |
| `notebooks/01_eda_panel.ipynb` | `data/raw/*.csv` from `sql/08_pickup_demand.sql` (see `sql/README.md`) | builds the location-week panel (`src/dm/panel.py`), seasonality, intermittency, truckload effect, order-book lead time and coverage 1–4 weeks ahead, backhaul correlation, time split; writes `data/processed/panel.parquet` |
| `python -m dm.t2` (`make t2`) | `data/raw/*.csv` | task 2: data quality audit, time split, baseline rules (same week last year, mean of last 4 weeks, requests known at the origin) on the 2025 validation year; writes aggregate tables, two figures and `numbers.json` to `report/t2/` |

Plot conventions live in `src/dm/viz.py` (fixed categorical palette, blue = continuous hub, orange = campaign site).

```
python3 -m venv .venv && .venv/bin/pip install pandas pyarrow matplotlib nbclient ipykernel jupyterlab
.venv/bin/jupyter lab
```
