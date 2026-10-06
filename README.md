# Data Mining — course project (VU MIF, 2026)

Solo project for the *Data Mining* course (Dr. Vytautas Paura). Follows CRISP-DM.

- **Report:** https://github.com/AlexShukel/Data-mining-report
- **Dataset:** _TBD — live Kaggle competition_
- **Goal / metric:** _TBD_

## Setup

```bash
uv sync                      # or: pip install -e .
cp .env.example .env         # Kaggle API credentials
make data                    # download competition data into data/raw/
make lab                     # JupyterLab
```

## Layout

```
data/raw/        downloaded competition files (gitignored)
data/processed/  cleaned / feature-engineered parquet (gitignored)
notebooks/       01_eda · 02_features · 03_models · 04_evaluation
src/dm/          reusable code: data.py, features.py, train.py, predict.py
scripts/         one-off shell helpers
models/          trained artifacts (gitignored)
report/          figures exported for the LaTeX report
```

## Course tasks

| # | Task | Status |
|---|------|--------|
| 1 | Dataset selection | ☐ |
| 2 | Data collection + baseline benchmark | ☐ |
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
| `notebooks/00_dev_sizing.ipynb` | nothing beyond the repo | reads the DEV sizing tables in `sql/out/` and plots concentration, the 2025 weekly series of the top-10 locations, intermittency (ADI / CV²), yearly level per country, request types |
| `notebooks/01_eda_panel.ipynb` | `data/raw/*.csv` from `sql/08_pickup_demand.sql` (see `sql/HANDOFF.md` round 3) | builds the location-week panel (`src/dm/panel.py`), seasonality, intermittency, truckload effect, order-book lead time and coverage 1–4 weeks ahead, backhaul correlation, time split; writes `data/processed/panel.parquet` |

Plot conventions live in `src/dm/viz.py` (fixed categorical palette, blue = continuous hub, orange = campaign site).

```
python3 -m venv .venv && .venv/bin/pip install pandas pyarrow matplotlib nbclient ipykernel jupyterlab
.venv/bin/jupyter lab
```
