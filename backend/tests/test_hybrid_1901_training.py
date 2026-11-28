"""Fold isolation and artifact/report consistency for the review-only classifier."""
import json
from unittest.mock import patch

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

from backend.ml.build_hybrid_1901 import LABELS
from backend.ml.common import ARTIFACTS, DATA, FEATURES, TARGET, sha256
from backend.ml.train_hybrid_1901 import MODEL, load_dataset, out_of_fold, outer_splits
from backend.ml.train_random_forest import make_pipeline


def fixture_frame():
    frame = pd.DataFrame({TARGET: np.repeat(LABELS, 300).tolist() + ["Average"]*401,
                          "source": ["synthetic"]*1500 + ["real"]*401})
    for key in FEATURES:
        frame[key] = np.arange(len(frame))
    return frame


def test_each_source_category_stratum_is_held_out_once():
    frame = fixture_frame()
    seen = np.zeros(len(frame), int)
    for train, test in outer_splits(frame):
        assert not set(train) & set(test)
        assert len(train) + len(test) == 1901
        held = frame.iloc[test]
        assert held[held.source == "synthetic"][TARGET].value_counts().to_dict() == dict.fromkeys(LABELS, 60)
        assert sum(held.source == "real") in (80, 81)
        seen[test] += 1
    np.testing.assert_array_equal(seen, np.ones(len(frame)))


def test_oof_uses_only_training_features_and_weights():
    frame = fixture_frame()
    fits = []

    class Model:
        classes_ = np.array(LABELS[::-1])

        def fit(self, X, y, **kwargs):
            assert list(X) == FEATURES
            self.training = set(X.index)
            assert self.training == set(y.index)
            expected = np.where(frame.loc[X.index, "source"] == "real", 2, 1)
            np.testing.assert_array_equal(kwargs["classifier__sample_weight"], expected)
            fits.append(self.training)

        def predict_proba(self, X):
            assert not self.training & set(X.index)
            probabilities = np.zeros((len(X), 5))
            probabilities[:, list(self.classes_).index("Average")] = 1
            return probabilities

    with patch("backend.ml.train_hybrid_1901.make_pipeline", side_effect=Model):
        metrics, oof = out_of_fold(frame)
    assert len(fits) == 5 and len(oof) == 1901
    assert metrics["real"]["accuracy"] == 1
    assert metrics["real"]["predicted_counts"] == dict(zip(LABELS, [0, 0, 401, 0, 0]))
    assert metrics["hybrid"]["accuracy"] == 701/1901
    assert all(sum(i in fit for fit in fits) == 4 for i in range(1901))


def test_exact_main_architecture_is_reused():
    classifier = make_pipeline().named_steps["classifier"]
    forest = classifier.estimator.estimator
    assert (forest.n_estimators, forest.min_samples_leaf, forest.max_features) == (400, 3, .8)
    assert forest.class_weight == "balanced" and forest.random_state == 42
    assert classifier.method == "sigmoid" and classifier.ensemble is False
    assert classifier.cv.n_splits == 3


@pytest.mark.skipif(not all(p.exists() for p in (MODEL, DATA / "hybrid_1901_5class.csv", DATA / "hybrid_1901_oof.csv")),
                    reason="Locally generated review artifact/private evaluation data not available")
def test_generated_artifact_and_metrics_match_private_oof():
    frame = load_dataset()
    metrics = json.loads((ARTIFACTS / "evaluation_metrics.json").read_text())["hybrid_1901"]
    oof = pd.read_csv(DATA / "hybrid_1901_oof.csv")
    assert len(oof) == 1901 and oof.fold.value_counts().sort_index().tolist() == [381, 380, 380, 380, 380]
    assert oof.actual.tolist() == frame[TARGET].tolist()
    assert oof.source.tolist() == frame.source.tolist()
    assert metrics["hybrid"]["accuracy"] == accuracy_score(oof.actual, oof.predicted)
    assert metrics["confusion_matrix"] == confusion_matrix(oof.actual, oof.predicted, labels=LABELS).tolist()
    assert metrics["classification_report"] == classification_report(oof.actual, oof.predicted, labels=LABELS, output_dict=True, zero_division=0)
    real = oof.source == "real"
    assert metrics["real"]["accuracy"] == accuracy_score(oof.loc[real, "actual"], oof.loc[real, "predicted"])
    assert metrics["model_sha256"] == sha256(MODEL)
    bundle = joblib.load(MODEL)
    assert bundle["metadata"]["train_count"] == 1901
    assert bundle["metadata"]["features"] == FEATURES
    assert set(bundle["pipeline"].classes_) == set(LABELS)
    probabilities = bundle["pipeline"].predict_proba(frame.iloc[:5][FEATURES])
    assert np.isfinite(probabilities).all() and np.allclose(probabilities.sum(axis=1), 1)
