.PHONY: data lab train predict test lint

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

lint:
	uv run ruff check src
