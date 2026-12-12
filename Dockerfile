# Fixed environment for the forecaster: Python 3.12 and the package versions of uv.lock.
#   docker build -t dm .
#   docker run --rm dm                                  demo on the made-up sample data
#   docker run --rm -v $PWD/data/raw:/app/data/raw -v $PWD/models:/app/models \
#       -v $PWD/forecasts:/app/forecasts dm dm-train    (then dm-predict, dm-check) on real extracts
FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable && rm -rf /root/.cache
ENV PATH="/app/.venv/bin:$PATH" MPLCONFIGDIR=/tmp/mpl
COPY data/sample ./data/sample
COPY scripts/demo.sh ./scripts/demo.sh
CMD ["sh", "scripts/demo.sh"]
