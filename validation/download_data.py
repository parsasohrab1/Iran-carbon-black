"""Download the UCI Gas Turbine CO/NOx public dataset and record provenance."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlretrieve

DATASET_URL = "https://archive.ics.uci.edu/static/public/551/data.csv"
DATASET_PAGE = "https://archive.ics.uci.edu/dataset/551/gas+turbine+co+and+nox+emission+data+set"
DOI = "https://doi.org/10.24432/C5WC95"
LICENCE = "CC BY 4.0"
EXPECTED_SHA256 = "33cbb8c68e24e3782547ccf0ed60d9ec0cc10732c3f84b08ed08fea08bfdaa6a"

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "public"
OUT_CSV = OUT_DIR / "uci_gt_co_nox.csv"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(force: bool = False) -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if OUT_CSV.exists() and not force:
        digest = sha256_file(OUT_CSV)
    else:
        urlretrieve(DATASET_URL, OUT_CSV)
        digest = sha256_file(OUT_CSV)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (OUT_DIR / "downloaded_at_utc.txt").write_text(stamp + "\n", encoding="utf-8")
    (OUT_DIR / "checksums.sha256").write_text(f"{digest}  {OUT_CSV.name}\n", encoding="utf-8")

    meta = {
        "name": "Gas Turbine CO and NOx Emission Data Set",
        "source_url": DATASET_PAGE,
        "download_url": DATASET_URL,
        "doi": DOI,
        "licence": LICENCE,
        "local_path": str(OUT_CSV.relative_to(ROOT)),
        "sha256": digest,
        "sha256_expected": EXPECTED_SHA256,
        "sha256_match": digest == EXPECTED_SHA256,
        "downloaded_at_utc": stamp,
        "bytes": OUT_CSV.stat().st_size,
    }
    (OUT_DIR / "provenance.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta


if __name__ == "__main__":
    print(json.dumps(download(), indent=2))
