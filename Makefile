.PHONY: setup data lab train predict check sample demo docker test lint t2 t3 t4 t5 notebooks
PY = PYTHONPATH=src .venv/bin/python

setup:           ## environment with the exact versions of uv.lock (all extras: notebooks, network, extract)
	uv sync --frozen --all-extras

data:            ## the four extract files from the company database (office VPN, see sql/README.md)
	$(PY) sql/extract_08.py

train:           ## fit the forecaster on data/raw, write models/forecaster.joblib
	$(PY) -m dm.train

predict:         ## forecast the next four weeks, write forecasts/forecast_<year>-W<week>.csv
	$(PY) -m dm.predict

check:           ## stored forecasts against the pickups that happened since
	$(PY) -m dm.check

sample:          ## rewrite the made-up sample data in data/sample
	$(PY) scripts/make_sample_data.py

demo:            ## the whole loop on the sample data, without Docker
	PATH="$(CURDIR)/.venv/bin:$$PATH" sh scripts/demo.sh

docker:          ## the same demo in the fixed Docker environment
	docker build -t dm . && docker run --rm dm

test:
	$(PY) -m pytest -q

lint:
	.venv/bin/ruff check src

t2 t3 t4 t5:     ## recompute the tables and figures of a report into report/<task>/
	$(PY) -m dm.$@

notebooks:       ## run notebooks 02 to 06 in place and check that they show no location names
	$(PY) scripts/run_notebooks.py
	.venv/bin/python scripts/check_notebooks.py

lab:
	.venv/bin/jupyter lab
