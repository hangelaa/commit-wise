"""Loads the exported LightGBM model and predicts the risk of a new commit."""

import json
from functools import lru_cache

import lightgbm as lgb
import numpy as np
from django.conf import settings

from .explain import FEATURE_LABELS, build_effects, group_effects, top_reasons


class ModelNotAvailable(Exception):
    """The exported model files are missing (run notebooks/08_export_model.ipynb)."""


@lru_cache(maxsize=1)
def get_info():
    """Feature order, thresholds, baseline score and feature ranges of the exported model."""
    path = settings.MODEL_DIR / "model_info.json"
    if not path.exists():
        raise ModelNotAvailable(f"Model information not found: {path}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def get_booster():
    """The LightGBM model, loaded once and reused for every request."""
    path = settings.MODEL_DIR / "lightgbm_final.txt"
    if not path.exists():
        raise ModelNotAvailable(f"Model file not found: {path}")
    return lgb.Booster(model_file=str(path))


def risk_level(probability, info):
    if probability >= info["high_threshold"]:
        return "High"
    if probability >= info["medium_threshold"]:
        return "Medium"
    return "Low"


def input_warnings(values, info):
    """Warn when an input is unusual compared with the commits the model was trained on."""
    warnings = []
    for feature, value in values.items():
        stats = info["feature_stats"][feature]
        label = FEATURE_LABELS[feature]
        if value > stats["max"]:
            warnings.append(
                f"{label} = {value:g} is larger than any training commit (largest: {stats['max']:g}); "
                "the prediction is an extrapolation."
            )
        elif value > stats["p99"]:
            warnings.append(
                f"{label} = {value:g} is above the 99th percentile of the training commits "
                f"({stats['p99']:g}); the prediction may be less reliable."
            )
    return warnings


def predict_commit(values):
    """Predict one commit from its 12 change metrics (a dict feature -> number)."""
    info = get_info()
    booster = get_booster()
    features = info["features"]
    values = {f: float(values[f]) for f in features}

    row = np.array([[values[f] for f in features]])
    probability = float(booster.predict(row)[0])

    # LightGBM returns the effect of each feature (TreeSHAP) and the baseline as the last column
    contributions = booster.predict(row, pred_contrib=True)[0]
    shap = {f: float(c) for f, c in zip(features, contributions[:-1])}

    effects = build_effects(values, shap)
    return {
        "probability": probability,
        "level": risk_level(probability, info),
        "flagged": probability >= info["high_threshold"],
        "baseline": float(contributions[-1]),
        "effects": effects,
        "groups": group_effects(shap),
        "reasons": top_reasons(effects),
        "warnings": input_warnings(values, info),
        "no_lines_added": values["la"] == 0,
    }
