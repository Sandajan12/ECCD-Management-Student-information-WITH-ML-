"""Review-only five-class evaluation using main's unchanged calibrated RF pipeline."""
from __future__ import annotations

import json
import platform
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import StratifiedKFold
from sklearn.inspection import permutation_importance
from threadpoolctl import threadpool_limits

from backend.ml.build_hybrid_1901 import LABELS, TABLE_PATH, load_real
from backend.ml.common import ARTIFACTS, CATEGORICAL_FEATURES, DATA, FEATURES, SEED, TARGET, sha256, write_json
from backend.ml.train_random_forest import REAL_WEIGHT, evaluate, make_pipeline, table

MODEL = ARTIFACTS / "rf_hybrid_1901_5class.joblib"
PLOTS = ARTIFACTS / "plots" / "hybrid_1901"


def load_dataset() -> pd.DataFrame:
    path = DATA / "hybrid_1901_5class.csv"
    audit = json.loads((DATA / "hybrid_1901_5class_audit.json").read_text())
    if sha256(path) != audit["output_sha256"]["hybrid_1901_5class"] or sha256(TABLE_PATH) != audit["scoring_sha256"]:
        raise ValueError("Hybrid dataset or scoring-table checksum mismatch")
    frame = pd.read_csv(path)
    counts = pd.crosstab(frame.source, frame[TARGET]).reindex(columns=LABELS, fill_value=0)
    if len(frame) != 1901 or counts.to_dict("index") != {
        "real": dict(zip(LABELS, [0, 0, 401, 0, 0])), "synthetic": dict.fromkeys(LABELS, 300)}:
        raise ValueError("Unexpected hybrid composition")
    if not np.array_equal(frame.is_synthetic.to_numpy(), (frame.source == "synthetic").to_numpy()):
        raise ValueError("Source flags disagree")
    real = load_real(DATA / "real_401_paired.csv", DATA / "real_401_audit.json")
    observed = frame.loc[frame.source == "real", real.columns].reset_index(drop=True)
    pd.testing.assert_frame_equal(observed.fillna("missing"), real.fillna("missing"), check_dtype=False)
    # CSV all-empty columns infer float; sklearn's categorical imputer needs object.
    for key in CATEGORICAL_FEATURES:
        frame[key] = frame[key].astype(object).where(frame[key].notna(), np.nan)
    return frame


def outer_splits(frame: pd.DataFrame):
    strata = frame[TARGET] + "|" + frame.source
    return StratifiedKFold(5, shuffle=True, random_state=SEED).split(frame, strata)


def out_of_fold(frame: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    probabilities = np.full((len(frame), len(LABELS)), np.nan)
    membership = np.zeros(len(frame), dtype=int)
    folds = []
    for number, (train, test) in enumerate(outer_splits(frame), 1):
        assert not np.intersect1d(train, test).size
        pipeline = make_pipeline()
        training = frame.iloc[train]
        pipeline.fit(training[FEATURES], training[TARGET],
                     classifier__sample_weight=np.where(training.source == "real", REAL_WEIGHT, 1.0))
        order = [list(pipeline.classes_).index(label) for label in LABELS]
        probabilities[test] = pipeline.predict_proba(frame.iloc[test][FEATURES])[:, order]
        membership[test] += 1
        predicted = np.asarray(LABELS)[probabilities[test].argmax(axis=1)]
        real = frame.iloc[test].source.to_numpy() == "real"
        row = {"fold": number, "train_n": len(train), "test_n": len(test),
               "test_distribution": pd.crosstab(frame.iloc[test].source, frame.iloc[test][TARGET]).reindex(columns=LABELS, fill_value=0).to_dict("index"),
               "hybrid": evaluate(frame.iloc[test][TARGET], predicted, LABELS),
               "real": evaluate(frame.iloc[test][TARGET].to_numpy()[real], predicted[real], LABELS)}
        folds.append(row)
        print(f"Fold {number}: hybrid={row['hybrid']['accuracy']:.6f}; real={row['real']['accuracy']:.6f}; held out={len(test)}", flush=True)
    assert np.all(membership == 1) and np.isfinite(probabilities).all()
    assert np.allclose(probabilities.sum(axis=1), 1)
    oof = pd.DataFrame({"source": frame.source, "actual": frame[TARGET],
                        "predicted": np.asarray(LABELS)[probabilities.argmax(axis=1)]})
    for index, label in enumerate(LABELS):
        oof[f"probability_{label}"] = probabilities[:, index]
    real = oof.source == "real"
    metrics = {"labels": LABELS, "features": FEATURES, "target": TARGET,
        "dataset_n": len(frame), "seed": SEED, "folds": folds,
        "stratification": "post_interpretation, source", "outer_folds": 5,
        "hybrid": evaluate(oof.actual, oof.predicted, LABELS),
        "real": {**evaluate(oof.loc[real, "actual"], oof.loc[real, "predicted"], LABELS),
                 "predicted_counts": oof.loc[real, "predicted"].value_counts().reindex(LABELS, fill_value=0).to_dict(),
                 "always_average_accuracy": 1.0},
        "classification_report": classification_report(oof.actual, oof.predicted, labels=LABELS, output_dict=True, zero_division=0),
        "confusion_matrix": confusion_matrix(oof.actual, oof.predicted, labels=LABELS).tolist(),
        "mean_fold_accuracy": float(np.mean([f["hybrid"]["accuracy"] for f in folds])),
        "std_fold_accuracy": float(np.std([f["hybrid"]["accuracy"] for f in folds])),
        "class_distribution": {source: part[TARGET].value_counts().reindex(LABELS, fill_value=0).to_dict()
                               for source, part in [("synthetic", frame[frame.source == "synthetic"]),
                                                    ("real", frame[frame.source == "real"]), ("hybrid", frame)]}}
    for number, (_, test) in enumerate(outer_splits(frame), 1):
        oof.loc[test, "fold"] = number
    return metrics, oof


def make_review_plots(metrics: dict, oof: pd.DataFrame) -> None:
    from backend.ml.plots import plt
    PLOTS.mkdir(parents=True, exist_ok=True)

    def save(fig, name):
        fig.tight_layout()
        fig.savefig(PLOTS / name, dpi=200, bbox_inches="tight", facecolor="white")
        plt.close(fig)

    x = np.arange(5)
    matrix = np.asarray(metrics["confusion_matrix"])
    fig, ax = plt.subplots(figsize=(10, 8))
    ax.imshow(matrix, cmap="Blues")
    for i in range(5):
        for j in range(5):
            ax.text(j, i, str(matrix[i, j]), ha="center", va="center")
    ax.set(xticks=x, xticklabels=LABELS, yticks=x, yticklabels=LABELS,
           xlabel="Predicted", ylabel="Actual", title="Five-fold hybrid OOF confusion matrix (n=1,901)")
    save(fig, "01_confusion_matrix.png")
    fig, ax = plt.subplots(figsize=(11, 6))
    for i, key in enumerate(("precision", "recall", "f1-score")):
        ax.bar(x + (i-1)*.25, [metrics["classification_report"][c][key] for c in LABELS], .25, label=key)
    ax.set(xticks=x, xticklabels=LABELS, ylim=(0, 1), title="Hybrid OOF class metrics (all five classes)")
    ax.legend()
    save(fig, "02_classification_metrics.png")
    fig, ax = plt.subplots(figsize=(11, 8))
    ordered = sorted(FEATURES, key=metrics["feature_importances"].get)
    ax.barh(ordered, [metrics["feature_importances"][f] for f in ordered])
    ax.set(xlabel="Training permutation macro-F1 decrease (unnormalized)",
           title="Final all-row calibrated pipeline: descriptive input importance")
    save(fig, "03_feature_importance.png")
    fig, ax = plt.subplots(figsize=(11, 6))
    for i, source in enumerate(("synthetic", "real", "hybrid")):
        bars = ax.bar(x+(i-1)*.25, [metrics["class_distribution"][source][c] for c in LABELS], .25, label=source)
        ax.bar_label(bars, fontsize=8)
    ax.set(xticks=x, xticklabels=LABELS, title="POST distribution: 1,500 synthetic + 401 real = 1,901")
    ax.legend()
    save(fig, "04_class_distribution.png")
    fig, ax = plt.subplots(figsize=(11, 6))
    ax.bar(x-.18, [0, 0, 401, 0, 0], .36, label="Actual POST")
    ax.bar(x+.18, [metrics["real"]["predicted_counts"][c] for c in LABELS], .36, label="Held-out predictions")
    ax.set(xticks=x, xticklabels=LABELS, title="401 real students: actual versus OOF predicted counts")
    ax.legend()
    save(fig, "05_real_held_out_predictions.png")
    probs = oof[[f"probability_{c}" for c in LABELS]].to_numpy()
    confidence = probs.max(axis=1)
    correct = (oof.actual == oof.predicted).to_numpy()
    bins = np.minimum((confidence*10).astype(int), 9)
    points = [(confidence[bins == b].mean(), correct[bins == b].mean()) for b in range(10) if np.any(bins == b)]
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.plot([0, 1], [0, 1], "--")
    ax.plot(*zip(*points), marker="o")
    ax.set(xlabel="Mean OOF confidence", ylabel="Observed accuracy", title="Hybrid top-label reliability (10 bins)")
    save(fig, "06_probability_reliability.png")
    fig, ax = plt.subplots(figsize=(9, 6))
    for key in ("hybrid", "real"):
        ax.plot(range(1, 6), [f[key]["accuracy"] for f in metrics["folds"]], marker="o", label=key)
    ax.set(xticks=range(1, 6), ylim=(0, 1), xlabel="Outer fold", ylabel="Accuracy", title="Source/category-stratified five-fold CV")
    ax.legend()
    save(fig, "07_cv_accuracy.png")


def documentation(metrics: dict) -> str:
    report = metrics["classification_report"]
    return f'''# Hybrid 1,901 five-class Random Forest review

Run `uv run --no-project --python .venv312 python -m backend.ml.train_hybrid_1901`.
Review artifact: `{MODEL.name}` (SHA-256 `{metrics['model_sha256']}`).
The existing three-class API artifact/loader and React frontend are unchanged.
New results live in `evaluation_metrics.json` under `hybrid_1901`; pre-existing
top-level results describe the deployed-contract three-class model, not this run.
Seven regenerated plots are in `artifacts/plots/hybrid_1901/`.

## Exact ordered X and target Y

{table(['Position', 'Input'], [[i, key] for i, key in enumerate(FEATURES, 1)])}

Y is `post_interpretation`: Delay (SS <=69, sum <=51), Slight Delay
(70–79, 52–58), Average (80–119, 59–85), Slight Advance (120–129, 86–92),
Highly Advance (>=130, 93–98). Exact short labels come from the scoring JSON;
runtime's historical long labels are not substituted into this research target.
No source/is_synthetic, identity, raw POST, POST age, or POST scores enter X.

## Dataset and scoring

{table(['Category', 'Synthetic', 'Real', 'Hybrid'], [[c, *[metrics['class_distribution'][s][c] for s in ('synthetic', 'real', 'hybrid')]] for c in LABELS])}

All 401 deduplicated real pairs are preserved and checksum-verified. Synthetic
trajectories are independent of real learners, not fitted to held-out records.
Raw domain capacities are GM13/FM11/SH27/RL5/EL8/C21/SE24. Both synthetic periods
use direct official JSON lookup. Text years.months parses base12: 5.10=70 months,
5.0=60. Norm bands are 37–48,49–60,61–71 months. Synthetic Highly Advance POST
uses the youngest band; Slight Advance uses the youngest or middle band. Middle
and oldest attainable sum ceilings are 92 and 84. Real cached observations are
not rescored or fabricated: raw scores/POST ages are unavailable, 15 PRE ages are
outside norms and 170 POST ages exceed norms (private corpus audit).
Handedness and five household fields are missing in both sources.

## Exact main architecture, preprocessing and weights

The trainer calls main's existing `make_pipeline()` without modifying it.
RF parameters: `{metrics['rf_parameters']}`. Three-fold shuffled stratified
sigmoid calibration uses seed42, ensemble=False, n_jobs=1, wrapping the whole
FoldWeightedClassifier. Each outer/inner fit learns its own imputation, scaling,
encoding, boundary weights, RF and calibration. Real sample weight=2, synthetic=1;
fit-local 12-neighbor synthetic contradictions can be halved. RF also uses balanced
class weights. No candidate search, tuning on outer folds, or accuracy gate.
Five household fields are pruned before imputation. Eleven retained numeric inputs
use median imputation and StandardScaler; gender/handedness use most-frequent
imputation and unknown-safe dense one-hot encoding (empty handedness retained).
Six PRE composites and three fixed table capacity-interval proxies are unchanged.
The inherited capacity proxy rounds months/12 to decimal years before the live
scorer's bracket selection; it is not the builder's strict text-age conversion.
Preserving exact main architecture includes this known boundary discrepancy.
SupportAwareCalibration blends toward fit-local class priors outside PRE score
support (age alone excluded); these are not validated recovery probabilities.

## Out-of-fold results

StratifiedKFold(5, shuffle=True, random_state=42) stratifies the composite
(category, source). Each test fold has 60 of each synthetic class and 80 real
students (one fold has81); training sizes1520/1521. Every row is predicted once
by a pipeline that excluded it from every fit. OOF probabilities and fold IDs
remain private in `data/hybrid_1901_oof.csv`. Final all-row fitted predictions
are never used to calculate reported accuracy. No external cohort was evaluated.

{table(['Scope', 'n', 'Accuracy', 'Macro P', 'Macro R', 'Macro F1', 'Weighted P', 'Weighted R', 'Weighted F1'], [[s, metrics[s]['n'], *[f"{metrics[s][k]:.6f}" for k in ('accuracy','macro_precision','macro_recall','macro_f1','weighted_precision','weighted_recall','weighted_f1')]] for s in ('real','hybrid')])}

{table(['Category', 'Precision', 'Recall', 'F1', 'Support', 'Real predicted count'], [[c, *[f"{report[c][k]:.6f}" for k in ('precision','recall','f1-score')], report[c]['support'], metrics['real']['predicted_counts'][c]] for c in LABELS])}

Confusion matrix: rows actual, columns predicted; both follow the label order above.

{table(['Actual / predicted', *LABELS], [[c, *metrics['confusion_matrix'][i]] for i,c in enumerate(LABELS)])}

{table(['Fold', 'Train', 'Test', 'Real test', 'Hybrid accuracy', 'Real accuracy'], [[f['fold'], f['train_n'], f['test_n'], f['real']['n'], f['hybrid']['accuracy'], f['real']['accuracy']] for f in metrics['folds']])}

Mean fold accuracy {metrics['mean_fold_accuracy']:.6f}; population SD
{metrics['std_fold_accuracy']:.6f}. Headline hybrid accuracy pools all 1,901 OOF
predictions, weighting folds by size. Macro metrics include all five labels;
weighted metrics use actual support. Zero-support real-class metrics use zero,
so real macro F1 is not evidence about unobserved classes. All real POST outcomes
are Average: always-Average accuracy is100%. Real delay/advanced sensitivity
cannot be estimated. Synthetic balance and norm-driven age/outcome associations
are simulation assumptions, not school prevalence or intervention efficacy.

## Artifact and reproducibility

Final pipeline refits all1,901 rows only after CV. Metadata records checksums of
dataset, scoring JSON, builder, trainer and shared pipeline sources and runtime
versions. Input permutation importance is five-repeat, seed42, training macro-F1
decrease of the full final calibrated pipeline; it is descriptive, not held-out
performance or causal importance. Pruned/missing inputs have zero importance.
Load trusted joblib only. The review artifact is not installed in inference:
the three-class loader and API label contracts require a separate reviewed change.
Python {platform.python_version()}, scikit-learn {sklearn.__version__}.
'''


def main() -> None:
    if MODEL.exists():
        raise FileExistsError("Existing model preserved. Use POST /api/ml/models/retrain for a new candidate.")
    with threadpool_limits(limits=1):
        frame = load_dataset()
        metrics, oof = out_of_fold(frame)
        pipeline = make_pipeline()
        pipeline.fit(frame[FEATURES], frame[TARGET],
                     classifier__sample_weight=np.where(frame.source == "real", REAL_WEIGHT, 1.0))
        metadata = {"features": FEATURES, "target": TARGET, "supported_classes": LABELS,
            "unsupported_classes": [], "train_count": len(frame), "review_only": True,
            "python_version": platform.python_version(), "sklearn_version": sklearn.__version__,
            "hashes": {str(path.relative_to(TABLE_PATH.parents[1])): sha256(path) for path in
                (DATA / "hybrid_1901_5class.csv", TABLE_PATH, Path(__file__),
                 TABLE_PATH.parent / "ml/pipeline.py", TABLE_PATH.parent / "ml/train_random_forest.py",
                 TABLE_PATH.parent / "ml/build_hybrid_1901.py")}}
        with MODEL.open("xb") as handle:
            joblib.dump({"pipeline": pipeline, "metadata": metadata}, handle, compress=3)
        metrics.update(model_file=MODEL.name, model_sha256=sha256(MODEL), metadata=metadata,
                       rf_parameters=pipeline.named_steps["classifier"].estimator.estimator.get_params())
        importance = permutation_importance(pipeline, frame[FEATURES], frame[TARGET],
            scoring="f1_macro", n_repeats=5, random_state=SEED, n_jobs=1)
        metrics["feature_importances"] = dict(zip(FEATURES, map(float, importance.importances_mean)))
        metrics["feature_importance_method"] = "Five-repeat training permutation macro-F1 decrease of complete final pipeline; unnormalized"
        oof.to_csv(DATA / "hybrid_1901_oof.csv", index=False)
        make_review_plots(metrics, oof)
        existing = json.loads((ARTIFACTS / "evaluation_metrics.json").read_text())
        existing["hybrid_1901"] = metrics
        existing["latest_review_evaluation"] = "hybrid_1901"
        write_json(ARTIFACTS / "evaluation_metrics.json", existing)
        (TABLE_PATH.parent / "ml/MODEL_DOCUMENTATION.md").write_text(documentation(metrics), encoding="utf-8")
        print(json.dumps({"hybrid": metrics["hybrid"], "real": metrics["real"],
                          "classification_report": metrics["classification_report"],
                          "confusion_matrix": metrics["confusion_matrix"]}, indent=2))


if __name__ == "__main__":
    main()
