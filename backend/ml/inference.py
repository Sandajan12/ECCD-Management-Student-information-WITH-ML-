"""Cached inference using the trusted, fitted research artifacts; no model refits."""
from __future__ import annotations

from pathlib import Path
from functools import lru_cache
import json
import pickle

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.utils.validation import check_is_fitted

from backend.ml.common import ARTIFACTS, CATEGORICAL_FEATURES, FEATURES, NUMERIC_FEATURES
from backend.ml.prescriptions import recommend
from backend.ml.model_registry import active_model_path

MODEL_PATH = ARTIFACTS / "rf_hybrid_1901_5class.joblib"
MODEL_CLASSES = ["Delay", "Slight Delay", "Average", "Slight Advance", "Highly Advance"]


def load_model(model_path: Path | None = None) -> dict:
    return _load_model(Path(model_path) if model_path is not None else active_model_path())


@lru_cache(maxsize=4)
def _load_model(model_path: Path) -> dict:
    try:
        bundle = joblib.load(model_path)
    except (EOFError, ImportError, IndexError, pickle.UnpicklingError) as exc:
        raise ValueError("The model artifact could not be deserialized") from exc
    classes = set(bundle["pipeline"].classes_)
    if (bundle["metadata"]["features"] != FEATURES or not classes.issubset(MODEL_CLASSES)
            or len(classes) < 2):
        raise ValueError("The model does not match the supported 18-feature, five-class contract")
    classifier = getattr(bundle["pipeline"], "named_steps", {}).get("classifier")
    fitted = getattr(classifier, "calibrated_classifiers_", [])
    if not isinstance(classifier, CalibratedClassifierCV) or classifier.method != "sigmoid" or not fitted:
        raise ValueError("The model must be a fitted sigmoid-calibrated Random Forest")
    for calibrated in fitted:
        nested = getattr(getattr(calibrated, "estimator", None), "pipeline_", None)
        forest = getattr(nested, "named_steps", {}).get("classifier")
        if not isinstance(forest, RandomForestClassifier):
            raise ValueError("The calibrated model must contain a standalone Random Forest")
        check_is_fitted(forest)
    return bundle


def reload_active_model() -> dict:
    _load_model.cache_clear()
    return load_model()


# Retain the cache reset hook used by existing inference callers/tests.
load_model.cache_clear = _load_model.cache_clear


@lru_cache(maxsize=1)
def load_guides() -> dict:
    return json.loads((ARTIFACTS / "prescriptive_guides.json").read_text(encoding="utf-8"))


def warm_inference() -> None:
    load_model()
    load_guides()


def predict_student(student: dict, model_path: Path | None = None) -> dict:
    """Load only trusted locally generated joblib artifacts (pickle-based format)."""
    missing = set(FEATURES) - set(student)
    if missing:
        raise ValueError(f"Missing feature keys: {sorted(missing)}")
    bundle = load_model(model_path)
    result = {
        "prediction_status": "available",
        "support_reason": None,
        "unsupported_classes": bundle["metadata"]["unsupported_classes"],
        "interventions": recommend(student, load_guides()),
        "interpretation_note": "Research prediction; official assessments remain deterministic and unchanged",
    }
    frame = pd.DataFrame([{key: student[key] for key in FEATURES}]).replace({None: np.nan})
    for key in NUMERIC_FEATURES:
        frame[key] = pd.to_numeric(frame[key], errors="raise")
    for key in CATEGORICAL_FEATURES:
        frame[key] = frame[key].astype(object).where(frame[key].notna(), np.nan)
    pipeline = bundle["pipeline"]
    probabilities = pipeline.predict_proba(frame)[0]
    # Classifier.predict selects the maximum probability too. Reuse this pass
    # instead of preprocessing the frame and walking the forest a second time.
    return {**result, "predicted_post_interpretation": pipeline.classes_[int(np.argmax(probabilities))],
        "class_probabilities": {**dict(zip(pipeline.classes_.tolist(), map(float, probabilities))),
            **{label: 0.0 for label in MODEL_CLASSES if label not in pipeline.classes_}}}
