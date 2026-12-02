"""Explicit CSV retraining; held-out metrics never use the final all-row fit."""
from __future__ import annotations

import csv
import os
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from io import StringIO
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import StratifiedKFold
from threadpoolctl import threadpool_limits

from backend.ml import model_registry as registry
from backend.ml.build_hybrid_1901 import LABELS
from backend.ml.common import CATEGORICAL_FEATURES, DOMAINS, FEATURES, SEED, TARGET
from backend.ml.dataset_encoder import (
    COLUMNS,
    MAX_CSV_BYTES,
    read_base_csv,
    synthetic_records,
)
from backend.ml.train_random_forest import (
    REAL_WEIGHT,
    make_pipeline,
    probability_metrics,
)
from backend.schemas.ml import MLFeatures, RetrainOptions

DIVERSITY_MESSAGE = (
    "5-category training requires multiple categories (at least 2) and at least 5 samples "
    "in every present category for 5-fold stratified validation. "
    "Enable the 1,500 synthetic anchor to provide category diversity."
)


def training_frame(content: str, include_synthetic_anchor: bool) -> pd.DataFrame:
    if len(content.encode("utf-8")) > MAX_CSV_BYTES:
        raise ValueError("CSV exceeds the 5 MiB limit.")
    reader = csv.DictReader(StringIO(content.lstrip("\ufeff")), strict=True)
    required = {*FEATURES, TARGET, "source"}
    try:
        headings = reader.fieldnames
    except csv.Error:
        raise ValueError("Invalid CSV column headings; values withheld.") from None
    if headings is None or len(set(headings)) != len(headings):
        raise ValueError("CSV must have unique column headings.")
    columns = set(headings)
    if columns == set(COLUMNS):
        rows = read_base_csv(content)
        if len({row["learner_hash"] for row in rows}) != len(rows):
            raise ValueError("CSV contains duplicate learner identities; export a deduplicated dataset.")
    elif columns == required:
        rows = []
        try:
            for row in reader:
                if set(row) != required or any(value is None for value in row.values()):
                    raise ValueError()
                values = {key: None if row[key] == "" else row[key] for key in FEATURES}
                features = MLFeatures.model_validate(values).model_dump()
                if (row[TARGET] not in LABELS or row["source"] not in ("real", "synthetic")
                        or features["pre_total_scaled"] != sum(features[f"{p}_pre_scaled"] for p, _ in DOMAINS.values())
                        or features["pre_delayed_domains_count"] != sum(features[f"{p}_pre_scaled"] <= 6 for p, _ in DOMAINS.values())):
                    raise ValueError()
                rows.append({**features, TARGET: row[TARGET], "source": row["source"]})
        except (ValueError, TypeError, csv.Error):
            raise ValueError("Invalid CSV features, categories or sources; values withheld.") from None
    else:
        raise ValueError("CSV must contain the 18 model features, post_interpretation and source, or be an encoder export.")
    if not rows:
        raise ValueError("CSV has no training rows. " + DIVERSITY_MESSAGE)
    if include_synthetic_anchor and not any(row["source"] == "synthetic" for row in rows):
        rows.extend(synthetic_records())
    frame = pd.DataFrame(rows)
    counts = frame[TARGET].value_counts()
    if len(counts) < 2:
        raise ValueError(
            f"Training failed: the uploaded dataset contains only '{counts.index[0]}' outcomes (1 category). "
            "Multi-class 5-category training requires examples across multiple categories. "
            "Please check 'Anchor with 1,500 DepEd-norm synthetic records' or include student records from other categories."
        )
    if counts.min() < 5:
        category_counts = ", ".join(f"{label}: {int(counts[label])}" for label in LABELS if label in counts)
        raise ValueError(
            f"Training failed: category counts are {category_counts}. "
            "5-fold cross-validation requires at least 5 samples in every present category. "
            "Please check 'Anchor with 1,500 DepEd-norm synthetic records' or include more student records in the underrepresented categories."
        )
    for key in CATEGORICAL_FEATURES:
        frame[key] = frame[key].astype(object).where(frame[key].notna(), np.nan)
    return frame


def _default_model_name(created_at: datetime) -> str:
    local = created_at.astimezone(ZoneInfo("Asia/Manila"))
    time = local.strftime("%I:%M %p").lstrip("0")
    return f"Random Forest ({local:%b} {local.day}, {local:%Y}, {time} PHT)"


def train_candidate(content: str, options: RetrainOptions, *,
                    progress: Callable[[int, str], None] | None = None,
                    register: Callable[[dict], None] | None = None) -> dict:
    registry.check_training_storage()
    frame = training_frame(content, options.include_synthetic_anchor)
    if progress:
        progress(5, "Validated dataset")
    labels = sorted(frame[TARGET].unique().tolist())
    probabilities = np.zeros((len(frame), len(labels)))
    weights = np.where(frame.source == "real", REAL_WEIGHT, 1.0)
    with threadpool_limits(limits=1):
        for fold, (train, test) in enumerate(StratifiedKFold(5, shuffle=True, random_state=SEED).split(frame, frame[TARGET]), 1):
            pipeline = make_pipeline()
            pipeline.fit(frame.iloc[train][FEATURES], frame.iloc[train][TARGET],
                         classifier__sample_weight=weights[train])
            order = [list(pipeline.classes_).index(label) for label in labels]
            probabilities[test] = pipeline.predict_proba(frame.iloc[test][FEATURES])[:, order]
            if progress:
                progress(5 + 12 * fold, f"Validation fold {fold} of 5")
        predicted = np.asarray(labels)[probabilities.argmax(axis=1)]
        actual = frame[TARGET].to_numpy()
        real = frame.source.to_numpy() == "real"
        report = classification_report(actual, predicted, labels=LABELS, output_dict=True, zero_division=0)
        calibration = probability_metrics(actual, probabilities, labels)
        metrics = {
            "overall_oof_accuracy": float(accuracy_score(actual, predicted)),
            "macro_f1": float(f1_score(actual, predicted, labels=LABELS, average="macro", zero_division=0)),
            "weighted_f1": float(f1_score(actual, predicted, labels=LABELS, average="weighted", zero_division=0)),
            "real_student_accuracy": float(accuracy_score(actual[real], predicted[real])) if real.any() else None,
            "per_class": {label: {"precision": report[label]["precision"], "recall": report[label]["recall"],
                                  "f1": report[label]["f1-score"], "support": int(report[label]["support"])} for label in LABELS},
            "calibration": {"brier_score": calibration["multiclass_brier_sum"],
                            "log_loss": calibration["log_loss"], "ece_10_bins": calibration["top_label_ece_10_bins"]},
        }
        if progress:
            progress(70, "Validation metrics calculated")
        pipeline = make_pipeline()
        pipeline.fit(frame[FEATURES], frame[TARGET], classifier__sample_weight=weights)
        if progress:
            progress(95, "Final model fitted")
    now = datetime.now(timezone.utc)
    model_id = now.strftime("%Y%m%dT%H%M%S%fZ") + "_" + uuid.uuid4().hex[:12]
    filename = f"rf_5class_{model_id}.joblib"
    path = registry.artifact_path(filename)
    entry = {"model_id": model_id, "model_name": options.model_name or _default_model_name(now),
             "model_file": filename, "created_at": now.isoformat(), "is_active": False,
             "real_count": int(real.sum()), "synthetic_count": int((~real).sum()),
             "class_distribution": {label: int((actual == label).sum()) for label in LABELS}, "metrics": metrics}
    # Exclusive create guarantees retraining never overwrites an existing artifact.
    with path.open("xb") as handle:
        try:
            joblib.dump({"pipeline": pipeline, "metadata": {"features": FEATURES, "target": TARGET,
                "supported_classes": labels, "unsupported_classes": [label for label in LABELS if label not in labels],
                "train_count": len(frame), "outer_folds": 5, "seed": SEED}}, handle, compress=3)
            handle.flush()
            os.fsync(handle.fileno())
        except Exception:
            handle.close()
            path.unlink(missing_ok=True)
            raise
    try:
        if register:
            register(entry)
        else:
            registry.register_model(entry, on_uploaded=(lambda: progress(99, "Model uploaded")) if progress else None)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    if progress:
        progress(100, "Model registered (inactive)")
    return entry
