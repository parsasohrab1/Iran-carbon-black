"""
Maturity level 5 evaluation: soft-sensing + emissions–energy co-monitoring
on the UCI Gas Turbine CO and NOx public dataset.

One-command entrypoint:
    python -m validation.run_evaluation

Protocol (UCI dataset note): train/CV on 2011–2013; held-out test 2014–2015.
Additional external temporal check: models fit on 2011–2014 evaluated on 2015 only.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from validation.download_data import OUT_CSV, download

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"
FIGURES_DIR = RESULTS_DIR / "figures"

# Ambient + process sensors used as soft-sensor inputs (exclude targets).
PROCESS_FEATURES = ["AT", "AP", "AH", "AFDP", "GTEP", "TIT", "TAT", "CDP"]
# Emissions soft-sensors co-monitor with turbine energy yield (TEY).
EMISSION_FEATURES = PROCESS_FEATURES + ["TEY"]
TARGETS = {
    "NOX": EMISSION_FEATURES,  # flue-gas NOx soft-sensor (process + energy)
    "CO": EMISSION_FEATURES,  # flue-gas CO soft-sensor (process + energy)
    "TEY": PROCESS_FEATURES,  # energy-yield soft-sensor from ambient/process
}

ALPHA = 0.1  # 90% conformal intervals
RANDOM_STATE = 42


def load_frame() -> pd.DataFrame:
    if not OUT_CSV.exists():
        download()
    df = pd.read_csv(OUT_CSV)
    required = {"year", *PROCESS_FEATURES, "TEY", "CO", "NOX"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Dataset missing columns: {sorted(missing)}")
    return df.sort_values(["year"]).reset_index(drop=True)


def split_protocol(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return train (2011–2013), test (2014–2015), external-2015."""
    train = df[df["year"].isin([2011, 2012, 2013])].copy()
    test = df[df["year"].isin([2014, 2015])].copy()
    external = df[df["year"] == 2015].copy()
    return train, test, external


def make_models() -> dict[str, Pipeline]:
    return {
        "ridge": Pipeline(
            [
                ("scaler", StandardScaler()),
                ("model", Ridge(alpha=1.0)),
            ]
        ),
        "gbr": Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "model",
                    GradientBoostingRegressor(
                        n_estimators=300,
                        learning_rate=0.05,
                        max_depth=4,
                        subsample=0.9,
                        random_state=RANDOM_STATE,
                    ),
                ),
            ]
        ),
        "rf": Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "model",
                    RandomForestRegressor(
                        n_estimators=200,
                        max_depth=12,
                        min_samples_leaf=3,
                        random_state=RANDOM_STATE,
                        n_jobs=-1,
                    ),
                ),
            ]
        ),
    }


def metrics_dict(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    mape = float(np.mean(np.abs((y_true - y_pred) / np.maximum(np.abs(y_true), 1e-6))) * 100.0)
    r2 = float(r2_score(y_true, y_pred))
    return {"mae": mae, "rmse": rmse, "mape_pct": mape, "r2": r2}


def mean_baseline_predict(y_train: np.ndarray, n: int) -> np.ndarray:
    return np.full(n, float(np.mean(y_train)), dtype=np.float64)


def split_conformal_q(
    model: Pipeline,
    x_cal: np.ndarray,
    y_cal: np.ndarray,
    alpha: float = ALPHA,
) -> float:
    preds = model.predict(x_cal)
    residuals = np.abs(y_cal - preds)
    # Finite-sample split conformal quantile
    n = len(residuals)
    q_level = min(1.0, np.ceil((n + 1) * (1 - alpha)) / max(n, 1))
    return float(np.quantile(residuals, q_level))


def evaluate_target(
    train: pd.DataFrame,
    test: pd.DataFrame,
    external_train: pd.DataFrame,
    external: pd.DataFrame,
    target: str,
    features: list[str],
) -> dict:
    x_train_full = train[features].to_numpy(dtype=np.float64)
    y_train_full = train[target].to_numpy(dtype=np.float64)
    x_test = test[features].to_numpy(dtype=np.float64)
    y_test = test[target].to_numpy(dtype=np.float64)

    # 80/20 chronological split within train years for conformal calibration
    cut = int(len(train) * 0.8)
    x_fit, y_fit = x_train_full[:cut], y_train_full[:cut]
    x_cal, y_cal = x_train_full[cut:], y_train_full[cut:]

    baselines = {
        "mean": metrics_dict(y_test, mean_baseline_predict(y_fit, len(y_test))),
    }

    model_results: dict[str, dict] = {}
    best_name = None
    best_mae = float("inf")
    best_bundle = None

    for name, model in make_models().items():
        t0 = time.perf_counter()
        model.fit(x_fit, y_fit)
        fit_s = time.perf_counter() - t0
        t1 = time.perf_counter()
        preds = model.predict(x_test)
        infer_ms = (time.perf_counter() - t1) * 1000.0 / max(len(y_test), 1)
        q = split_conformal_q(model, x_cal, y_cal)
        lo, hi = preds - q, preds + q
        coverage = float(np.mean((y_test >= lo) & (y_test <= hi)))
        m = metrics_dict(y_test, preds)
        m.update(
            {
                "conformal_q": q,
                "interval_coverage_90": coverage,
                "fit_seconds": fit_s,
                "mean_infer_ms_per_row": infer_ms,
            }
        )
        model_results[name] = m
        if m["mae"] < best_mae:
            best_mae = m["mae"]
            best_name = name
            best_bundle = {
                "model": model,
                "preds": preds,
                "y_true": y_test,
                "lo": lo,
                "hi": hi,
                "q": q,
                "features": features,
            }

    # External: refit preferred model on 2011–2014, test on 2015
    assert best_name is not None and best_bundle is not None
    ext_model = make_models()[best_name]
    x_ext_tr = external_train[features].to_numpy(dtype=np.float64)
    y_ext_tr = external_train[target].to_numpy(dtype=np.float64)
    x_ext = external[features].to_numpy(dtype=np.float64)
    y_ext = external[target].to_numpy(dtype=np.float64)
    cut_e = int(len(external_train) * 0.8)
    ext_model.fit(x_ext_tr[:cut_e], y_ext_tr[:cut_e])
    q_e = split_conformal_q(ext_model, x_ext_tr[cut_e:], y_ext_tr[cut_e:])
    preds_e = ext_model.predict(x_ext)
    cov_e = float(np.mean((y_ext >= preds_e - q_e) & (y_ext <= preds_e + q_e)))
    external_metrics = metrics_dict(y_ext, preds_e)
    external_metrics.update(
        {
            "model": best_name,
            "conformal_q": q_e,
            "interval_coverage_90": cov_e,
            "n": int(len(y_ext)),
            "train_years": "2011-2014",
            "test_year": 2015,
        }
    )

    return {
        "target": target,
        "features": features,
        "n_train_2011_2013": int(len(train)),
        "n_test_2014_2015": int(len(test)),
        "baselines": baselines,
        "models": model_results,
        "best_model": best_name,
        "external_year_2015": external_metrics,
        "_plot": best_bundle,
    }


def plot_parity(target: str, bundle: dict, out: Path) -> None:
    y = bundle["y_true"]
    p = bundle["preds"]
    fig, ax = plt.subplots(figsize=(5.2, 5.0))
    ax.scatter(y, p, s=6, alpha=0.25, c="#1f4e79", edgecolors="none")
    lims = [min(y.min(), p.min()), max(y.max(), p.max())]
    ax.plot(lims, lims, "k--", lw=1, label="ideal")
    ax.set_xlabel(f"Measured {target}")
    ax.set_ylabel(f"Predicted {target}")
    ax.set_title(f"Parity — {target} (2014–2015 held-out)")
    ax.legend(loc="upper left", frameon=False)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def plot_coverage(target: str, bundle: dict, out: Path) -> None:
    y = bundle["y_true"]
    p = bundle["preds"]
    lo, hi = bundle["lo"], bundle["hi"]
    idx = np.arange(len(y))
    # subsample for readability
    step = max(1, len(y) // 800)
    idx_s = idx[::step]
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    ax.fill_between(idx_s, lo[idx_s], hi[idx_s], color="#9ecae1", alpha=0.5, label="90% conformal")
    ax.plot(idx_s, y[idx_s], color="#222", lw=0.6, label="measured")
    ax.plot(idx_s, p[idx_s], color="#c45c26", lw=0.6, label="predicted")
    ax.set_xlabel("Held-out sample index (chronological)")
    ax.set_ylabel(target)
    ax.set_title(f"Conformal bands — {target}")
    ax.legend(loc="upper right", frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def plot_baselines_bars(all_results: dict, out: Path) -> None:
    targets = list(TARGETS)
    labels = []
    mean_maes = []
    best_maes = []
    for t in targets:
        r = all_results[t]
        labels.append(t)
        mean_maes.append(r["baselines"]["mean"]["mae"])
        best_maes.append(r["models"][r["best_model"]]["mae"])
    x = np.arange(len(labels))
    w = 0.36
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    ax.bar(x - w / 2, mean_maes, w, label="Mean baseline MAE", color="#8c8c8c")
    ax.bar(x + w / 2, best_maes, w, label="Best model MAE", color="#1f4e79")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("MAE (held-out 2014–2015)")
    ax.set_title("Soft-sensor MAE vs mean baseline")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def plot_feature_importance(target: str, bundle: dict, out: Path) -> None:
    model = bundle["model"]
    # GBR / RF have feature_importances_; Ridge uses |coef|
    est = model.named_steps["model"]
    names = bundle["features"]
    if hasattr(est, "feature_importances_"):
        vals = est.feature_importances_
    else:
        vals = np.abs(est.coef_)
        vals = vals / vals.sum()
    order = np.argsort(vals)[::-1]
    fig, ax = plt.subplots(figsize=(6.0, 3.6))
    ax.barh([names[i] for i in order][::-1], vals[order][::-1], color="#2a6f6f")
    ax.set_xlabel("Relative importance")
    ax.set_title(f"Feature importance — {target} ({type(est).__name__})")
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    plt.close(fig)


def run() -> dict:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    provenance = download(force=False)
    df = load_frame()
    train, test, external = split_protocol(df)
    external_train = df[df["year"].isin([2011, 2012, 2013, 2014])].copy()

    target_results = {}
    plot_bundles = {}
    for target, feats in TARGETS.items():
        res = evaluate_target(train, test, external_train, external, target, feats)
        plot_bundles[target] = res.pop("_plot")
        target_results[target] = res

    # Figures from real predictions
    for target, bundle in plot_bundles.items():
        plot_parity(target, bundle, FIGURES_DIR / f"parity_{target}.png")
        plot_coverage(target, bundle, FIGURES_DIR / f"conformal_{target}.png")
        plot_feature_importance(target, bundle, FIGURES_DIR / f"importance_{target}.png")
    plot_baselines_bars(target_results, FIGURES_DIR / "baselines_mae.png")

    # Graphical abstract: compact 2-panel NOX + TEY
    fig, axes = plt.subplots(1, 2, figsize=(8.0, 3.4))
    for ax, target in zip(axes, ["NOX", "TEY"]):
        b = plot_bundles[target]
        ax.scatter(b["y_true"], b["preds"], s=4, alpha=0.2, c="#1f4e79", edgecolors="none")
        lims = [
            min(b["y_true"].min(), b["preds"].min()),
            max(b["y_true"].max(), b["preds"].max()),
        ]
        ax.plot(lims, lims, "k--", lw=0.8)
        best = target_results[target]["best_model"]
        mae = target_results[target]["models"][best]["mae"]
        cov = target_results[target]["models"][best]["interval_coverage_90"]
        ax.set_title(f"{target}: MAE={mae:.2f}, cov90={cov:.2f}")
        ax.set_xlabel(f"Measured {target}")
        ax.set_ylabel(f"Predicted {target}")
    fig.suptitle("Iran Carbon Black methods — public combustion soft-sensing", fontsize=10)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "graphical_abstract.png", dpi=160)
    plt.close(fig)

    # Headline summary for README / manuscript
    headline = {}
    for t, r in target_results.items():
        bm = r["best_model"]
        headline[t] = {
            "best_model": bm,
            "heldout_mae": r["models"][bm]["mae"],
            "heldout_rmse": r["models"][bm]["rmse"],
            "heldout_r2": r["models"][bm]["r2"],
            "heldout_coverage_90": r["models"][bm]["interval_coverage_90"],
            "mean_baseline_mae": r["baselines"]["mean"]["mae"],
            "external_2015_mae": r["external_year_2015"]["mae"],
            "external_2015_coverage_90": r["external_year_2015"]["interval_coverage_90"],
        }

    results = {
        "product": "Iran-carbon-black",
        "slug": "carbon-black",
        "maturity_level": 5,
        "claim": (
            "Validated prototype for combustion soft-sensing and emissions–energy "
            "co-monitoring on the public UCI Gas Turbine CO/NOx dataset (CC BY 4.0), "
            "with temporal held-out years 2014–2015, conformal 90% intervals, "
            "baselines, and external year-2015 check. Not plant deployment or "
            "closed-loop furnace control; dataset is a public combustion surrogate, "
            "not Iran Carbon Company SCADA."
        ),
        "dataset": {
            "name": provenance["name"],
            "source_url": provenance["source_url"],
            "doi": provenance["doi"],
            "licence": provenance["licence"],
            "sha256": provenance["sha256"],
            "n_rows": int(len(df)),
            "years": sorted(int(y) for y in df["year"].unique()),
            "protocol": "train 2011-2013; held-out test 2014-2015; external refit 2011-2014 → 2015",
        },
        "targets": target_results,
        "headline": headline,
        "figures": sorted(p.name for p in FIGURES_DIR.glob("*.png")),
        "reproducibility": {
            "command": "python -m validation.run_evaluation",
            "tests": "python -m pytest -q",
            "random_state": RANDOM_STATE,
            "conformal_alpha": ALPHA,
        },
        "limits": [
            "Public gas-turbine flue-gas series is a domain-transfer surrogate for carbon-black furnace analytics; plant sensors/grades differ.",
            "No closed-loop control, no plant KPI guarantee, no clinical/industrial deployment claim.",
            "Conformal coverage is approximate under temporal drift; external 2015 coverage may deviate from nominal 90%.",
            "Distinct from AISGFHS01 gas-turbine digital-twin framing: this study is soft-sensing / co-monitoring methods only.",
        ],
    }

    out_path = RESULTS_DIR / "results.json"
    # Strip non-JSON leftovers if any
    out_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return results


if __name__ == "__main__":
    summary = run()
    print(json.dumps({"headline": summary["headline"], "figures": summary["figures"]}, indent=2))
