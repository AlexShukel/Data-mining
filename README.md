# Forecasting weekly vehicle pickups (Data Mining course project, VU MIF, 2026)

Solo project for the *Data Mining* course (dr. Vytautas Paura). It forecasts how many vehicles are picked
up at a loading location in a week, one to four weeks ahead, from aggregated counts of a car-transport
system. The work follows CRISP-DM; each course task has a report and a notebook.

| Task | Report | Notebook |
|---|---|---|
| 1 Dataset selection | [T1](https://github.com/AlexShukel/Data-mining-T1-Dataset-selection) | `00_initial_reading`, `01_eda_panel` |
| 2 Data collection, quality, split, baselines | [T2](https://github.com/AlexShukel/Data-mining-T2-Data-collection) | `02_quality_split_baselines` |
| 3 Exploratory analysis, feature table | [T3](https://github.com/AlexShukel/Data-mining-T3-Data-processing) | `03_eda`, `04_features` |
| 4 Models and testing | [T4](https://github.com/AlexShukel/Data-mining-T4-Modeling) | `05_models` |
| 5 Deployment and documentation | [T5](https://github.com/AlexShukel/Data-mining-T5-Deployment) | `06_deployment` |
| Additions after the reports | none | `07_review_additions` |

## Run the demo

The company data is not in the repository. A made-up copy with the same files and columns is in
`data/sample/` (random numbers, invented locations), so that everything can be run. The entry point is
`demo.py`. With plain Python (3.11 or newer):

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python demo.py
```

These three lines work in any shell (bash, zsh, fish) because the environment is not activated. On
Windows use `.venv\Scripts\pip` and `.venv\Scripts\python`.

Or in the fixed Docker environment:

```bash
docker build -t dm .
docker run --rm dm
```

Or with [uv](https://docs.astral.sh/uv/): `make setup && make demo`.

The demo trains the forecaster on the sample data, forecasts nine weeks one by one, compares the stored
forecasts with what "happened", and prints the newest forecast table. It takes a few seconds and writes
the model file and the forecast files to `demo-output/`. The numbers of the sample data mean nothing; the
results of the project are in the reports and in the saved outputs of the notebooks.

## Data

Four CSV files in `data/raw/` (not in git), written by `sql/extract_08.py` from the company database:

| File | One row is | Main columns |
|---|---|---|
| `pickups_day.csv` | loading location and day | `day`, `loc_id`, `vehicles`, `truck_trips` |
| `deliveries_day.csv` | delivery location and day | `day`, `loc_id`, `vehicles` |
| `orderbook_day.csv` | location, planned pickup day, day the request was entered | `pickup_day`, `submit_day`, `loc_id`, `requests`, `vehicles_requested` |
| `locations.csv` | location | `loc_id`, `loc_country` |

They hold counts only: no vehicles, customers, prices or addresses. See `sql/README.md` for the queries
and the rules they follow.

## Setup

```bash
make setup          # uv sync --frozen --all-extras: Python 3.12 and the versions of uv.lock
make test           # 103 tests, a few seconds
```

The forecaster itself needs only the core packages (numpy, pandas, scikit-learn, holidays, matplotlib).
The extra `research` adds PyTorch and Jupyter for the notebooks, `extract` adds the database driver.

## Using the forecaster

```bash
make train          # dm-train:   data/raw -> models/forecaster.joblib          (about 2 seconds)
make predict        # dm-predict: -> forecasts/forecast_<year>-W<week>.csv      (under 1 second)
make check          # dm-check:   stored forecasts against the pickups since
```

In Docker, with the real files mounted:

```bash
docker run --rm -v $PWD/data/raw:/app/data/raw -v $PWD/models:/app/models \
    -v $PWD/forecasts:/app/forecasts dm dm-train        # then dm-predict, dm-check
```

Weekly routine: take a new extract on Monday, run `dm-predict`, run `dm-check`. Run `dm-train` every four
weeks (the forecast command warns when the model is older).

### The forecast table

One row per series and week ahead (`h` = 1 to 4). The origin is the last complete week of the pickups.

| Column | Meaning |
|---|---|
| `origin_week`, `target_week` | Monday of the last known week and of the forecast week |
| `series_id`, `label`, `group` | location id or country group; anonymous label (Hub A, Site C); hub, campaign site or country aggregate |
| `forecast` | vehicles, from the boosted trees of task 4 |
| `low`, `high` | the pickups should fall below `low` in one week out of ten and above `high` in one week out of ten |
| `chance_of_pickup` | chance that the week has any pickup (first part of the two-part model) |
| `mean_last_4_weeks` | the simple rule of task 2, as a reference and a fallback |

### Checks

- **Input files** (before training and forecasting): missing files or columns, empty files, negative
  pickups or pickups dated in the future stop the run. An extract older than 10 days and locations that are new since
  training give a warning.
- **Model file**: stores the package versions; a file written with another scikit-learn version is refused.
- **`dm-check`**: per group, the error of the model and of the four-week mean on the same weeks, and how
  often the pickups fell inside the interval. It exits with code 1 when the model is worse than the
  four-week mean at the hubs or the campaign sites over at least eight weeks. Then plan with
  `mean_last_4_weeks` until the check is clean again.

Known weak spot: the model forecasts too low in busy weeks (before Christmas), see the T4 and T5 reports.

## Reproducing the reports

```bash
make data           # the four extracts (company network only)
make t2 t3 t4 t5    # tables, figures and numbers.json of each report into report/<task>/
make extras         # the additions after the reports into report/extras/
make notebooks      # run notebooks 02 to 07 in place, then check their outputs
```

`make notebooks` ends with `scripts/check_notebooks.py`, which fails if a saved output shows a city name,
a location id, a warning or a local path. Locations appear only as `Hub A`, `Site C`, ... The notebooks
are committed with their outputs, so they can be read without the data. Notebooks 00 and 01 are not
rerun; their outputs are from the development copy of 2026-10-13.

## Layout

```
demo.py          entry point: the whole loop on the sample data
data/sample/     made-up extracts for the demo (scripts/make_sample_data.py)
data/raw/        the real extracts (not in git)
notebooks/       research flow 00 to 07, with outputs
src/dm/          panel, quality, baselines (task 2); eda, features (task 3); models (task 4);
                 deploy, train, predict, check (task 5); t2..t5 write the report tables; viz;
                 nn (PyTorch dataset, network, training loop); extras (PCA, clustering, RMSE, loss curve)
tests/           pytest
scripts/         sample data, notebook runner and output check
sql/             extract queries
report/          tables and figures of the reports (aggregates only)
Dockerfile, uv.lock, pyproject.toml, requirements.txt   the fixed environment
```
