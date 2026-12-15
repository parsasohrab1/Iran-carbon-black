"""Unit tests for existing quality feature helpers (no synthetic-as-real claims)."""

from __future__ import annotations

import numpy as np

from ml.quality.train_anomaly import FEATURE_NAMES, extract_features, recommend_process_params


def test_extract_features_shape_and_order():
    process = {
        "reactor_temp": 1420.0,
        "feed_rate": 2.4,
        "air_flow": 18.5,
        "residence_time": 2.3,
        "pressure": 1.4,
        "oil_to_air_ratio": 0.78,
    }
    quality = {
        "iodine_absorption": 82.5,
        "dbp_absorption": 115.0,
        "surface_area": 78.5,
        "particle_size": 22.5,
        "tint_strength": 118.0,
    }
    x = extract_features(process, quality)
    assert x.shape == (1, len(FEATURE_NAMES))
    assert x[0, 0] == 1420.0
    assert x[0, 6] == 82.5


def test_recommend_process_params_moves_toward_setpoint():
    process = {
        "reactor_temp": 1500.0,
        "feed_rate": 2.0,
        "air_flow": 17.0,
        "residence_time": 2.0,
        "pressure": 1.2,
        "oil_to_air_ratio": 0.6,
    }
    out = recommend_process_params(process, grade="N220")
    assert out["recommended_params"]["reactor_temp"] < 1500.0
    assert "expected_defect_reduction" in out
    assert out["expected_defect_reduction"] >= 0.0


def test_energy_feature_vector():
    from ml.energy.train_rul import FEATURE_NAMES as RUL_FEATURES
    from ml.energy.train_rul import extract_features as rul_extract

    sensors = {
        "vibration_x": 1.0,
        "vibration_y": 1.0,
        "vibration_z": 1.0,
        "temperature": 70.0,
        "pressure": 11.0,
        "current_draw": 130.0,
        "oil_pressure": 5.0,
        "coolant_temp": 60.0,
    }
    x = rul_extract(sensors)
    assert x.shape == (1, len(RUL_FEATURES))
    assert np.isclose(x[0, 8], np.sqrt(1.0))  # vib_rms of unit axes
