"""Download and load the competition dataset."""

import os
import subprocess
import sys

from dotenv import load_dotenv

from dm import DATA_RAW


def download() -> None:
    load_dotenv()
    competition = os.environ.get("KAGGLE_COMPETITION")
    if not competition:
        sys.exit("Set KAGGLE_COMPETITION in .env (see .env.example).")
    DATA_RAW.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["kaggle", "competitions", "download", "-c", competition, "-p", str(DATA_RAW)],
        check=True,
    )
    for archive in DATA_RAW.glob("*.zip"):
        subprocess.run(["unzip", "-o", "-q", str(archive), "-d", str(DATA_RAW)], check=True)
        archive.unlink()
    print(f"Downloaded {competition} into {DATA_RAW}")


def main() -> None:
    download()


if __name__ == "__main__":
    main()
