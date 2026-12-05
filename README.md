# Data Mining course project (VU MIF, 2026)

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
notebooks/       research flow 00 to 04 (see below)
src/dm/          reusable code: panel, quality, baselines, features, eda, models, viz, t2, t3, t4, train, predict
scripts/         notebook runner and anonymity check, other helpers
models/          trained artifacts (gitignored)
report/          figures exported for the LaTeX report
```

## Course tasks

| # | Task | Status |
|---|------|--------|
| 1 | Dataset selection | ☑ |
| 2 | Data collection + baseline benchmark | ☑ |
| 3 | EDA, transformations, feature extraction | ☑ |
| 4 | Model creation, testing, explanation | ☑ |
| 5 | Deployment: env, docs, report | ☐ |

## Reproduce

```bash
make train      # trains all models, writes models/ and report/figures
make predict    # predictions for data/raw/test.csv -> submission.csv
docker build -t dm . && docker run --rm -v $PWD/data:/app/data dm make predict
```

## Research flow

Open the notebooks in this order. Each one starts with what it shows and ends with what it means for the next step. The raw data is not in the repo (see `sql/README.md`), so the notebooks are committed with their outputs and can be read as they are.

| Step | Notebook | Modules | Regenerates | Report |
|---|---|---|---|---|
| 00 | `notebooks/00_initial_reading.ipynb` first reading of the four extracts | `panel`, `viz` | notebook only | [T1](https://github.com/AlexShukel/Data-mining-T1-Dataset-selection) |
| 01 | `notebooks/01_eda_panel.ipynb` first look at the weekly panel | `panel`, `viz` | notebook only | [T2](https://github.com/AlexShukel/Data-mining-T2-Data-collection) |
| 02 | `notebooks/02_quality_split_baselines.ipynb` quality audit, series, split, baselines | `quality`, `panel`, `baselines`, `t2` | `make t2` writes `report/t2/` | [T2](https://github.com/AlexShukel/Data-mining-T2-Data-collection) |
| 03 | `notebooks/03_eda.ipynb` distribution, level, autocorrelation, seasonality, holidays, outliers | `eda`, `features`, `t3` | `make t3` writes `report/t3/` | [T3](https://github.com/AlexShukel/Data-mining-T3-Data-processing) |
| 04 | `notebooks/04_features.ipynb` feature table, what is known at the origin, relevance, redundancy, inputs kept | `features`, `eda`, `t3` | `make t3` writes `report/t3/` | [T3](https://github.com/AlexShukel/Data-mining-T3-Data-processing) |

| 05 | `notebooks/05_models.ipynb` walk-forward testing, chosen settings, scores in 2025 and 2026, inputs used, two-part model, forecast intervals | `models`, `t4` | `make t4` writes `report/t4/` | [T4](https://github.com/AlexShukel/Data-mining-T4-Modeling) |

- `make notebooks` runs notebooks 02 to 05 in place (venv kernel) and then `scripts/check_notebooks.py`, which fails if an output shows a city name, a location id, a warning or a local path. Locations appear only as `Hub A`, `Site C`, ...
- Notebooks 00 and 01 are not rerun by make; their saved outputs are from the development copy of 2026-10-13.

Plot conventions live in `src/dm/viz.py` (fixed categorical palette, blue = continuous hub, orange = campaign site).

```
python3 -m venv .venv && .venv/bin/pip install pandas pyarrow matplotlib nbclient ipykernel jupyterlab
.venv/bin/jupyter lab
```
