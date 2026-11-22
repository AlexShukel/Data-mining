.PHONY: data lab train predict test lint t2 t3

data:
	uv run python sql/extract_08.py

lab:
	uv run jupyter lab

train:
	uv run dm-train

predict:
	uv run dm-predict

test:
	uv run pytest -q

t3:
	PYTHONPATH=src .venv/bin/python -m dm.t3

t2:
	PYTHONPATH=src .venv/bin/python -m dm.t2

lint:
	uv run ruff check src
