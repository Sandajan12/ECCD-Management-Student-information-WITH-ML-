"""Focused five-category runtime checks; synthetic inputs, no school database."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.ml.common import DOMAINS, sandbox_composites, sha256
from backend.ml.inference import MODEL_CLASSES, MODEL_PATH, load_model, predict_student
from backend.routes import ml
from backend.schemas.ml import MLFeatures, ParentPredictionResponse
from backend.tests.test_ml_forecast_bounds import maximum_profile


@pytest.mark.parametrize('label,age,score', [
    ('Delay', 44, 4), ('Slight Delay', 44, 3), ('Average', 44, 1),
    ('Slight Advance', 60, 13), ('Highly Advance', 44, 13),
])
def test_actual_forest_all_five_categories_through_sandbox_and_student(label, age, score):
    features = {**maximum_profile(age), **{p + '_pre_scaled': score for p, _ in DOMAINS.values()}}
    features.update(sandbox_composites(features))
    app = FastAPI()
    app.include_router(ml.router)
    app.dependency_overrides[ml.teacher_only] = lambda: object()
    with TestClient(app) as client:
        response = client.post('/api/ml/predict/sandbox', json=features)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['predicted_post_interpretation'] == label
    assert set(result['class_probabilities']) == set(MODEL_CLASSES)
    assert sum(result['class_probabilities'].values()) == pytest.approx(1)
    assert result['confidence_percentage'] == pytest.approx(max(result['class_probabilities'].values()) * 100)
    assert result['unsupported_classes'] == []
    assert result['class_probabilities'] == predict_student(features)['class_probabilities']
    # Both record and sandbox endpoints share this response builder.
    student = ml.prediction_response(MLFeatures(**features), {'gm_pre_di_kaya_items': '2;3'})
    assert student['class_probabilities'] == result['class_probabilities']
    assert student['interventions'][0]['di_kaya_items'] == [2, 3]
    parent = ParentPredictionResponse.model_validate({**student, 'student_id': 1,
        'student_name': 'Synthetic learner', 'assessment_date': '2026-08-10'}).model_dump()
    assert parent['predicted_post_interpretation'] == label
    assert parent['confidence_percentages'] == result['confidence_percentages']
    assert not {'features', 'class_probabilities', 'imputed_fields'} & parent.keys()
    assert 'di_kaya_items' not in parent['interventions'][0]


def test_metrics_and_allowlisted_seven_plots():
    metrics = ml.model_metrics(object())
    assert metrics['hybrid']['accuracy'] == pytest.approx(0.7664387164650184)
    assert metrics['real']['n'] == 401
    assert metrics['synthetic'] == {'n': 1500, 'accuracy': 0.714}
    assert len(metrics['confusion_matrix']) == 5
    assert all(len(row) == 5 for row in metrics['confusion_matrix'])
    assert set(metrics['classification_report']) == set(MODEL_CLASSES)
    assert len(metrics['plots']) == 7
    for name in metrics['plots']:
        response = ml.evaluation_plot(name, object())
        assert response.path.is_file()
    assert sha256(MODEL_PATH) == metrics['model_sha256']
    assert load_model()['metadata']['train_count'] == 1901


def test_metrics_and_plots_reject_unauthenticated_requests():
    app = FastAPI()
    app.include_router(ml.router)
    with TestClient(app) as client:
        for path in ('/api/ml/metrics', '/api/ml/plots/01_confusion_matrix.png'):
            assert client.get(path).status_code == 401
