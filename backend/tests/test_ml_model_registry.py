"""Registry/retraining endpoints with temporary files and invented learner rows."""
import copy
import shutil

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
import joblib
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier

from backend.ml import inference, model_registry as registry, retraining
from backend.ml.common import ARTIFACTS, FEATURES, TARGET
from backend.ml.dataset_encoder import dataset_csv, encode_row, synthetic_records
from backend.ml.train_random_forest import make_pipeline
from backend.models import User
from backend.models.user import UserRole
from backend.routes.ml import router
from backend.utils.deps import get_current_user
from backend.utils.http_middleware import RequestLimitsMiddleware
from backend.utils.rate_limits import limits
from backend.utils.uploads import JSON_LIMIT


@pytest.fixture(scope="module")
def baseline():
    return list(synthetic_records())


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(limits, "hit", lambda *args: 0)
    original = ARTIFACTS / "model_registry.json"
    monkeypatch.setattr(registry, "REGISTRY_PATH", tmp_path / "model_registry.json")
    shutil.copyfile(original, registry.REGISTRY_PATH)
    entry = registry.read_registry()[0]
    shutil.copyfile(ARTIFACTS / entry["model_file"], tmp_path / entry["model_file"])
    inference.load_model.cache_clear()
    app = FastAPI()
    app.add_middleware(RequestLimitsMiddleware)
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: User(user_id=1, role=UserRole.SUPER_ADMIN, is_active=True)
    with TestClient(app) as session:
        yield session
    inference.load_model.cache_clear()


@pytest.fixture
def fast_forest(monkeypatch):
    pipelines = []

    def factory():
        pipeline = make_pipeline(RandomForestClassifier(n_estimators=8, min_samples_leaf=3,
            max_features=.8, class_weight="balanced", n_jobs=1, random_state=42))
        pipelines.append(pipeline)
        return pipeline

    monkeypatch.setattr(retraining, "make_pipeline", factory)
    return pipelines


def upload(client, rows, **options):
    return client.post("/api/ml/models/retrain", files={"file": ("dataset.csv", dataset_csv(rows), "text/csv")}, data=options)


def real_rows(baseline, n=5):
    rows = copy.deepcopy([row for row in baseline if row[TARGET] == "Average"][:n])
    # Use the plain feature/source format; no identities are required for that format.
    return [{key: row[key] for key in [*FEATURES, TARGET]} | {"source": "real"} for row in rows]


def plain_upload(client, rows, **options):
    return client.post("/api/ml/models/retrain", files={"file": ("dataset.csv", pd.DataFrame(rows).to_csv(index=False), "text/csv")}, data=options)


@pytest.mark.parametrize("premerged", [False, True])
def test_retraining_anchor_and_premerged_without_duplication(client, baseline, fast_forest, premerged):
    original = registry.read_registry()[0]
    original_bytes = registry.artifact_path(original["model_file"]).read_bytes()
    averages = [row for row in baseline if row[TARGET] == "Average"][:5]
    rows = [encode_row({**row, "source": "real"}, f"{index + 1:064x}") for index, row in enumerate(averages)]
    if premerged:
        rows += baseline
        assert len(dataset_csv(rows).encode("utf-8")) > JSON_LIMIT
    response = upload(client, rows, model_name="Research candidate")
    assert response.status_code == 200, response.text
    candidate = response.json()
    assert candidate["model_name"] == "Research candidate"
    assert candidate["is_active"] is False
    assert candidate["real_count"] == 5
    assert candidate["synthetic_count"] == 1500
    assert sum(candidate["class_distribution"].values()) == 1505
    assert candidate["class_distribution"]["Average"] == 305
    metrics = candidate["metrics"]
    for key in ("overall_oof_accuracy", "macro_f1", "weighted_f1", "real_student_accuracy"):
        assert 0 <= metrics[key] <= 1
    assert set(metrics["per_class"]) == set(inference.MODEL_CLASSES)
    assert sum(row["support"] for row in metrics["per_class"].values()) == 1505
    assert 0 <= metrics["calibration"]["brier_score"] <= 2
    assert metrics["calibration"]["log_loss"] >= 0
    assert 0 <= metrics["calibration"]["ece_10_bins"] <= 1
    assert len(fast_forest) == 6  # Five independent calibrated OOF fits, then a final fit.
    assert len({id(pipeline) for pipeline in fast_forest}) == 6
    bundle = joblib.load(registry.artifact_path(candidate["model_file"]))
    assert bundle["metadata"]["features"] == FEATURES
    assert bundle["metadata"]["outer_folds"] == 5
    assert bundle["metadata"]["train_count"] == 1505
    assert registry.artifact_path(original["model_file"]).read_bytes() == original_bytes
    listed = client.get("/api/ml/models")
    assert listed.status_code == 200
    assert listed.json() == [original, candidate]
    assert registry.active_model_path().name == original["model_file"]


@pytest.mark.parametrize("counts", [(10,), (5, 4)])
def test_reject_single_class_or_small_class(client, baseline, counts):
    rows = real_rows(baseline, counts[0])
    if len(counts) == 2:
        rows += [dict(row, **{TARGET: "Delay"}) for row in real_rows(baseline, counts[1])]
    before = registry.REGISTRY_PATH.read_bytes()
    response = plain_upload(client, rows, include_synthetic_anchor="false")
    assert response.status_code == 400
    if len(counts) == 1:
        assert response.json()["detail"] == (
            "Training failed: the uploaded dataset contains only 'Average' outcomes (1 category). "
            "Multi-class 5-category training requires examples across multiple categories. "
            "Please check 'Anchor with 1,500 DepEd-norm synthetic records' or include student records from other categories."
        )
    else:
        assert response.json()["detail"] == (
            "Training failed: category counts are Delay: 4, Average: 5. "
            "5-fold cross-validation requires at least 5 samples in every present category. "
            "Please check 'Anchor with 1,500 DepEd-norm synthetic records' or include more student records in the underrepresented categories."
        )
    assert registry.REGISTRY_PATH.read_bytes() == before


def test_encoder_csv_retraining_and_hot_reload_activation(client, baseline, fast_forest):
    before = registry.read_registry()[0]
    profile = {key: baseline[0][key] for key in FEATURES}
    previous = inference.predict_student(profile)["class_probabilities"]
    # Five rows/category is the exact minimum allowed, exercising inner calibration too.
    rows = [row for label in inference.MODEL_CLASSES for row in baseline if row[TARGET] == label]
    rows = [row for label in inference.MODEL_CLASSES for row in [r for r in rows if r[TARGET] == label][:5]]
    response = upload(client, rows, include_synthetic_anchor="false")
    assert response.status_code == 200, response.text
    candidate = response.json()
    assert candidate["synthetic_count"] == 25
    assert candidate["metrics"]["real_student_accuracy"] is None
    assert inference.predict_student(profile)["class_probabilities"] == previous
    activated = client.post(f"/api/ml/models/{candidate['model_id']}/activate")
    assert activated.status_code == 200, activated.text
    assert activated.json()["is_active"] is True
    bundle = joblib.load(registry.artifact_path(candidate["model_file"]))
    expected = bundle["pipeline"].predict_proba(pd.DataFrame([profile])[FEATURES])[0]
    current = inference.predict_student(profile)["class_probabilities"]
    assert current == pytest.approx(dict(zip(bundle["pipeline"].classes_, expected)))
    assert current != previous
    assert inference.reload_active_model()["metadata"]["train_count"] == 25
    listing = client.get("/api/ml/models").json()
    assert [row["model_id"] for row in listing if row["is_active"]] == [candidate["model_id"]]
    assert registry.artifact_path(before["model_file"]).is_file()


def test_delete_inactive_and_protect_active(client):
    active = registry.read_registry()[0]
    candidate = {**active, "model_id": "inactive", "model_file": "rf_5class_inactive.joblib", "is_active": False}
    shutil.copyfile(registry.artifact_path(active["model_file"]), registry.artifact_path(candidate["model_file"]))
    registry.register_model(candidate)
    before = registry.REGISTRY_PATH.read_bytes()
    response = client.delete(f"/api/ml/models/{active['model_id']}")
    assert response.status_code == 400
    assert response.json()["detail"] == "Cannot delete the currently applied model"
    assert registry.REGISTRY_PATH.read_bytes() == before
    assert registry.artifact_path(active["model_file"]).is_file()
    response = client.delete("/api/ml/models/inactive")
    assert response.status_code == 200
    assert not registry.artifact_path(candidate["model_file"]).exists()
    assert registry.read_registry() == [active]


@pytest.mark.parametrize("corrupt", [False, True])
def test_bad_activation_preserves_applied_model(client, corrupt):
    active = registry.read_registry()[0]
    registry.register_model({**active, "model_id": "broken", "model_file": "broken.joblib", "is_active": False})
    if corrupt:
        registry.artifact_path("broken.joblib").write_bytes(b"invalid joblib data")
    previous = registry.REGISTRY_PATH.read_bytes()
    response = client.post("/api/ml/models/broken/activate")
    assert response.status_code == 400
    assert registry.REGISTRY_PATH.read_bytes() == previous
    assert inference.load_model()["metadata"]["train_count"] == 1901


def test_two_present_categories_remain_activatable(client, baseline, fast_forest):
    rows = real_rows(baseline)
    rows += [dict(row, **{TARGET: "Delay"}) for row in real_rows(baseline)]
    response = plain_upload(client, rows, include_synthetic_anchor="false")
    assert response.status_code == 200, response.text
    model = response.json()
    assert client.post(f"/api/ml/models/{model['model_id']}/activate").status_code == 200
    result = inference.predict_student({key: rows[0][key] for key in FEATURES})
    assert set(result["class_probabilities"]) == set(inference.MODEL_CLASSES)
    assert set(result["unsupported_classes"]) == {"Slight Delay", "Slight Advance", "Highly Advance"}
    assert all(result["class_probabilities"][label] == 0 for label in result["unsupported_classes"])
    assert sum(result["class_probabilities"].values()) == pytest.approx(1)


@pytest.mark.parametrize("role", [UserRole.ADMIN, UserRole.SUPER_ADMIN, UserRole.USER])
def test_registry_staff_authorization(client, role):
    client.app.dependency_overrides[get_current_user] = lambda: User(user_id=1, role=role, is_active=True)
    assert client.get("/api/ml/models").status_code == (403 if role == UserRole.USER else 200)
    if role == UserRole.USER:
        assert client.post("/api/ml/models/retrain").status_code == 403
        assert client.post("/api/ml/models/missing/activate").status_code == 403
        assert client.delete("/api/ml/models/missing").status_code == 403
    client.app.dependency_overrides.clear()
    assert client.get("/api/ml/models").status_code == 401


def test_invalid_csv_and_path_escape(client, baseline):
    assert plain_upload(client, [{"source": "real"}]).status_code == 400
    response = client.post("/api/ml/models/retrain", files={"file": ("unsafe.joblib", b"invalid")})
    assert response.status_code == 400
    with pytest.raises(ValueError, match="artifact path"):
        registry.artifact_path("../outside.joblib")


@pytest.mark.parametrize("path", ["/api/ml/models/retrain", "/api/ml/dataset/export-updated"])
@pytest.mark.parametrize("transfer", ["declared", "chunked", "underdeclared"])
@pytest.mark.parametrize("extra_byte", [0, 1])
def test_ml_multipart_request_boundary(monkeypatch, path, transfer, extra_byte):
    monkeypatch.setattr(limits, "hit", lambda *args: 0)
    app = FastAPI()
    app.add_middleware(RequestLimitsMiddleware)

    @app.post(path)
    async def echo(request: Request):
        return {"bytes": len(await request.body())}

    ceiling = 5 * 1024 * 1024 + 512 * 1024
    body = b"x" * (ceiling + extra_byte)
    headers = {"Content-Type": "multipart/form-data; boundary=test"}
    content = body
    if transfer == "chunked":
        content = iter([body[:JSON_LIMIT], body[JSON_LIMIT:]])
    elif transfer == "underdeclared":
        headers["Content-Length"] = "1"
    with TestClient(app) as session:
        response = session.post(path, content=content, headers=headers)
    if extra_byte:
        assert response.status_code == 413
        assert response.json()["message"] == "Request body is too large."
        if path == "/api/ml/models/retrain":
            assert "5.5 MiB including form fields" in response.json()["detail"]
    else:
        assert response.status_code == 200
        assert response.json() == {"bytes": len(body)}


@pytest.mark.parametrize("path,content_type", [
    ("/api/ml/models/retrain", "application/json"),
    ("/api/ml/dataset/export-updated", "application/json"),
    ("/api/ml/models/retrain-extra", "multipart/form-data; boundary=test"),
    ("/api/unrelated", "multipart/form-data; boundary=test"),
])
def test_ml_upload_allowance_keeps_default_limit(monkeypatch, path, content_type):
    monkeypatch.setattr(limits, "hit", lambda *args: 0)
    with TestClient(RequestLimitsMiddleware(FastAPI())) as session:
        response = session.post(path, content=b"x" * (JSON_LIMIT + 1),
                                headers={"Content-Type": content_type})
    assert response.status_code == 413


def test_retraining_keeps_csv_file_limit(client):
    response = client.post("/api/ml/models/retrain",
                           files={"file": ("large.csv", b"x" * (5 * 1024 * 1024 + 1), "text/csv")})
    assert response.status_code == 413
    assert response.json()["detail"] == "CSV exceeds the 5 MiB limit."


@pytest.mark.parametrize("options,field", [
    ({"include_synthetic_anchor": "invalid"}, "include_synthetic_anchor"),
    ({"model_name": "x" * 121}, "model_name"),
])
def test_retraining_invalid_options_have_descriptive_detail(client, options, field):
    response = client.post("/api/ml/models/retrain",
                           files={"file": ("dataset.csv", b"unused", "text/csv")}, data=options)
    assert response.status_code == 422
    assert response.json()["detail"].startswith(f"Invalid training options. {field}:")


def test_retraining_missing_file_has_descriptive_detail(client):
    response = client.post("/api/ml/models/retrain")
    assert response.status_code == 422
    assert response.json()["detail"] == "Choose a .csv dataset file to train a model."
