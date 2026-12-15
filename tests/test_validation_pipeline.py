"""Automated tests for the public-data validation pipeline (maturity level 5)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from validation import download_data, run_evaluation

ROOT = Path(__file__).resolve().parents[1]


def test_dataset_file_present_and_checksum():
    meta = download_data.download(force=False)
    assert Path(ROOT / meta["local_path"]).exists()
    assert meta["sha256"] == download_data.EXPECTED_SHA256
    assert meta["sha256_match"] is True
    assert meta["bytes"] > 1_000_000


def test_load_and_split_shapes():
    df = run_evaluation.load_frame()
    assert len(df) == 36733
    train, test, external = run_evaluation.split_protocol(df)
    assert set(train["year"].unique()) == {2011, 2012, 2013}
    assert set(test["year"].unique()) == {2014, 2015}
    assert set(external["year"].unique()) == {2015}
    assert len(train) + len(test) == len(df)
    assert len(external) < len(test)


def test_metrics_and_conformal_helpers():
    y = np.array([1.0, 2.0, 3.0, 4.0])
    p = np.array([1.1, 1.9, 3.2, 3.8])
    m = run_evaluation.metrics_dict(y, p)
    assert m["mae"] == pytest.approx(0.15, abs=1e-9)
    assert m["r2"] > 0.9
    baseline = run_evaluation.mean_baseline_predict(np.array([10.0, 20.0]), 3)
    assert list(baseline) == [15.0, 15.0, 15.0]


def test_evaluate_single_target_smoke():
    df = run_evaluation.load_frame()
    # Use a thin subsample for speed while keeping year structure
    parts = []
    for year in sorted(df["year"].unique()):
        parts.append(df[df["year"] == year].iloc[::20])
    thin = pd.concat(parts, ignore_index=True)
    train, test, external = run_evaluation.split_protocol(thin)
    external_train = thin[thin["year"].isin([2011, 2012, 2013, 2014])]
    res = run_evaluation.evaluate_target(
        train,
        test,
        external_train,
        external,
        "NOX",
        run_evaluation.EMISSION_FEATURES,
    )
    assert res["best_model"] in {"ridge", "gbr", "rf"}
    best = res["models"][res["best_model"]]
    assert best["mae"] < res["baselines"]["mean"]["mae"]
    assert 0.0 <= best["interval_coverage_90"] <= 1.0
    assert res["external_year_2015"]["n"] == len(external)
    res.pop("_plot", None)


def test_results_json_schema_if_present():
    path = ROOT / "results" / "results.json"
    if not path.exists():
        pytest.skip("results.json not generated yet — run validation first")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["maturity_level"] == 5
    assert data["slug"] == "carbon-black"
    assert "NOX" in data["headline"]
    assert "TEY" in data["headline"]
    assert "CO" in data["headline"]
    assert Path(ROOT / "data" / "public" / "DATASET.md").exists()
    for fig in data["figures"]:
        assert (ROOT / "results" / "figures" / fig).exists()
