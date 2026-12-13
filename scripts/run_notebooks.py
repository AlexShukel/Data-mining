"""Execute notebooks 02 to 07 in place, from a clean kernel `python3`, working directory notebooks/.

    python scripts/run_notebooks.py            (run with the venv python)"""
from __future__ import annotations

import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOKS = ["02_quality_split_baselines", "03_eda", "04_features", "05_models", "06_deployment",
             "07_review_additions"]
META = {"kernelspec": {"display_name": "python3", "language": "python", "name": "python3"},
        "language_info": {"name": "python"}}


def main() -> None:
    for name in NOTEBOOKS:
        path = ROOT / "notebooks" / f"{name}.ipynb"
        nb = nbformat.read(path, as_version=4)
        NotebookClient(nb, kernel_name="python3", resources={"metadata": {"path": str(path.parent)}},
                       record_timing=False).execute()
        nb.metadata = META
        nbformat.write(nb, path)
        print(f"executed notebooks/{path.name}")


if __name__ == "__main__":
    sys.exit(main())
