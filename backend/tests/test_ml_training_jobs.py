"""Synthetic fixtures only: durable lifecycle, privacy, fencing and migration 024."""
# Pytest discovers imported fixtures; explicit re-exports are intentional.
# ruff: noqa: PLC0414
from datetime import timedelta

import pandas as pd
import pytest
from sqlalchemy import inspect, text

from backend.migrations import ml_training_jobs as migration
from backend.migrations.phase1 import MigrationError
from backend.ml import model_registry as registry
from backend.ml import model_storage
from backend.ml import training_jobs as jobs
from backend.models import Base, User
from backend.models.ml_training_job import MLTrainingJob as Job
from backend.models.user import UserRole
from backend.tests.test_ml_model_registry import baseline as baseline

# Explicit re-exports keep pytest fixture discovery while avoiding unused-import diagnostics.
from backend.tests.test_ml_model_registry import client as client
from backend.tests.test_ml_model_registry import durable_registry as durable_registry
from backend.tests.test_ml_model_registry import fast_forest as fast_forest
from backend.tests.test_ml_model_registry import plain_upload, real_rows
from backend.tests.test_ml_model_storage import provider as provider
from backend.tests.test_ml_registry_migration import (
    isolated_registry as isolated_registry,
)
from backend.utils.deps import get_current_user


def submit(client, baseline):
    return client.post("/api/ml/models/retrain?background=true", files={"file": (
        "private.csv", pd.DataFrame(real_rows(baseline)).to_csv(index=False), "text/csv")})


def test_accepted_owner_private_and_service_wide_singleton(client, baseline):
    accepted = submit(client, baseline)
    assert accepted.status_code == 202, accepted.text
    job = accepted.json()
    assert job["state"] == "queued" and job["percentage"] == 0
    assert accepted.headers["cache-control"] == "no-store"
    assert not {"csv_key", "csv_sha256", "options", "owner_user_id"} & job.keys()
    current = client.get("/api/ml/models/training-jobs/current")
    assert current.json() == job
    assert current.headers["cache-control"] == "no-store"
    assert client.get(f"/api/ml/models/training-jobs/{job['job_id']}").json() == job
    client.app.dependency_overrides[get_current_user] = lambda: User(user_id=2, role=UserRole.SUPER_ADMIN, is_active=True)
    assert client.get("/api/ml/models/training-jobs/current").json() is None
    assert client.get(f"/api/ml/models/training-jobs/{job['job_id']}").status_code == 404
    assert submit(client, baseline).status_code == 409
    assert plain_upload(client, real_rows(baseline)).status_code == 409
    client.app.dependency_overrides[get_current_user] = lambda: User(user_id=2, role=UserRole.USER, is_active=True)
    assert client.get("/api/ml/models/training-jobs/current").status_code == 403


def test_real_milestones_inactive_result_and_cleanup(client, baseline, fast_forest, monkeypatch):
    job = submit(client, baseline).json()
    milestones = []
    original = jobs.progress
    def track(job_id, pct, stage):
        milestones.append((pct, stage))
        original(job_id, pct, stage)
    monkeypatch.setattr(jobs, "progress", track)
    result = jobs.run_job()
    assert [pct for pct, _ in milestones] == [5, 17, 29, 41, 53, 65, 70, 95]
    assert milestones[3][1] == "Validation fold 3 of 5"
    assert len(fast_forest) == 6
    assert result["is_active"] is False
    current = client.get("/api/ml/models/training-jobs/current").json()
    assert current["state"] == "succeeded" and current["percentage"] == 100
    assert current["model_id"] == result["model_id"] and current["finished_at"].endswith("Z")
    with jobs.SessionLocal() as db:
        assert db.get(Job, job["job_id"]).csv_key is None
    assert registry.read_registry()[0]["is_active"] is True


def test_stale_worker_is_fenced_and_csv_cleanup_retried(client, baseline, monkeypatch):
    job = submit(client, baseline).json()
    def unavailable(*args):
        raise OSError("private provider diagnostic")
    monkeypatch.setattr(model_storage, "delete_training_csv", unavailable)
    with jobs.SessionLocal.begin() as db:
        row = db.get(Job, job["job_id"])
        row.state = "running"
        row.heartbeat_at = jobs.now() - timedelta(minutes=6)
    jobs.fence_stale()
    with pytest.raises(jobs.JobInterrupted):
        jobs.progress(job["job_id"], 95, "Final fit")
    with pytest.raises(jobs.JobInterrupted):
        jobs.register_result(job["job_id"], {})
    jobs.cleanup_csvs()
    with jobs.SessionLocal() as db:
        assert db.get(Job, job["job_id"]).csv_key is not None
    monkeypatch.setattr(model_storage, "delete_training_csv", lambda key: None)
    jobs.cleanup_csvs()
    current = client.get("/api/ml/models/training-jobs/current").json()
    assert current["state"] == "interrupted" and "private provider" not in str(current)
    assert submit(client, baseline).status_code == 202


def test_checksum_failure_is_safe_and_deletes_private_csv(client, baseline, monkeypatch):
    job = submit(client, baseline).json()
    monkeypatch.setattr(model_storage, "download_training_csv", lambda key: b"private-data-corrupted")
    assert jobs.run_job() is None
    current = client.get("/api/ml/models/training-jobs/current").json()
    assert current["state"] == "failed"
    assert "private-data" not in str(current)
    with jobs.SessionLocal() as db:
        assert db.get(Job, job["job_id"]).csv_key is None


def test_worker_detecting_its_own_heartbeat_gap_is_interrupted(client, baseline, monkeypatch):
    job = submit(client, baseline).json()
    def expired_fit(content, options, *, progress, register):
        with jobs.SessionLocal.begin() as db:
            db.get(Job, job["job_id"]).heartbeat_at = jobs.now() - timedelta(minutes=6)
        progress(17, "Validation fold 1 of 5")
        pytest.fail("A stale worker continued fitting")
    monkeypatch.setattr(jobs, "train_candidate", expired_fit)
    assert jobs.run_job() is None
    assert jobs.get_job(1).state == "interrupted"


def test_long_fit_has_independent_heartbeat(client, baseline):
    from threading import Event
    job = submit(client, baseline).json()
    with jobs.SessionLocal.begin() as db:
        row = db.get(Job, job["job_id"])
        row.state = "running"
        row.heartbeat_at = jobs.now() - timedelta(minutes=4)
    class OnePulse(Event):
        def __init__(self):
            super().__init__()
            self.calls = 0
        def wait(self, timeout=None):
            self.calls += 1
            return self.calls > 1
    jobs.heartbeat(job["job_id"], OnePulse())
    jobs.fence_stale()
    assert jobs.get_job(1).state == "running"


def test_jobs_are_outside_school_backups():
    assert Job.__tablename__ not in Base.metadata.tables


def test_024_explicit_additive_private_repeatable(isolated_registry):
    schema, engine = isolated_registry
    with engine.begin() as connection:
        with pytest.raises(MigrationError, match="Explicitly apply"):
            migration.check_ml_training_jobs(connection, schema)
        assert migration.apply_ml_training_jobs(connection, schema)
        assert migration.apply_ml_training_jobs(connection, schema) is False
        migration.check_ml_training_jobs(connection, schema)
        assert set(inspect(connection).get_table_names(schema=schema)) == {
            "ames_schema_migrations", "school_sentinel", "ml_training_jobs"}
        assert connection.execute(text("SELECT value FROM school_sentinel WHERE id=1")).scalar_one() == "preserve school records"


def test_postgres_enforces_one_job_across_concurrent_submitters(client, isolated_registry, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from sqlalchemy.orm import sessionmaker

    from backend.schemas.ml import RetrainOptions
    schema, engine = isolated_registry
    with engine.begin() as connection:
        migration.apply_ml_training_jobs(connection, schema)
    monkeypatch.setattr(jobs, "SessionLocal", sessionmaker(bind=engine))
    def create(owner):
        try:
            return jobs.create_job(owner, b"synthetic-test-csv", RetrainOptions()).state
        except jobs.TrainingBusy:
            return "busy"
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(create, range(1, 5)))
    assert sorted(results) == ["busy", "busy", "busy", "queued"]


def test_standalone_worker_lease_suppresses_daemon_claim(isolated_registry, monkeypatch):
    from backend.ml import training_worker as worker
    _, engine = isolated_registry
    monkeypatch.setattr(worker, "engine", engine)
    with worker.worker_lease() as standalone:
        assert standalone
        with worker.worker_lease() as fallback:
            assert fallback is False
    with worker.worker_lease() as recovered:
        assert recovered


def test_daemon_fallback_recovers_a_durable_queued_job(client, baseline, fast_forest, monkeypatch):
    from contextlib import nullcontext
    from threading import Event

    from backend.ml import training_worker as worker
    submit(client, baseline)
    stop = Event()
    monkeypatch.setattr(worker, "_thread", None)
    monkeypatch.setattr(worker, "_stop", stop)
    monkeypatch.setattr(worker, "worker_lease", lambda: nullcontext(True))
    original_cycle = worker.cycle
    def once():
        try:
            original_cycle()
        finally:
            stop.set()
    monkeypatch.setattr(worker, "cycle", once)
    worker.ensure_fallback()
    try:
        worker._thread.join(timeout=30)
        assert not worker._thread.is_alive()
        assert jobs.get_job(1).state == "succeeded"
        assert len(fast_forest) == 6
        assert registry.read_registry()[0]["is_active"] is True
    finally:
        stop.set()
        worker._thread.join(timeout=5)


def test_migration_rollback_and_unrecorded_table_preservation(isolated_registry):
    schema, engine = isolated_registry
    with pytest.raises(RuntimeError), engine.begin() as connection:
        migration.apply_ml_training_jobs(connection, schema)
        raise RuntimeError()
    with engine.begin() as connection:
        assert not inspect(connection).has_table("ml_training_jobs", schema=schema)
        connection.execute(text("CREATE TABLE ml_training_jobs(preserve text)"))
        with pytest.raises(MigrationError, match="Unrecorded"):
            migration.apply_ml_training_jobs(connection, schema)


def test_private_csv_storage_round_trip_and_safe_errors(provider):
    import httpx
    key = "training-" + "a" * 32 + ".csv"
    requests = []
    def handler(request):
        requests.append(request)
        assert request.headers["authorization"] == "Bearer server-only-test-key"
        if "/bucket/" in request.url.path:
            return httpx.Response(200, json={"public": False})
        if request.method == "POST":
            assert request.headers["x-upsert"] == "false"
            assert request.headers["content-type"] == "text/csv"
            assert request.content == b"synthetic-test-csv"
        return httpx.Response(200, content=b"synthetic-test-csv")
    provider(handler)
    model_storage.upload_training_csv(key, b"synthetic-test-csv")
    assert model_storage.download_training_csv(key) == b"synthetic-test-csv"
    model_storage.delete_training_csv(key)
    assert requests[3].url.path.endswith("/object/authenticated/ames-ml-models/" + key)
    with pytest.raises(ValueError):
        model_storage.upload_training_csv("../private.csv", b"data")
    provider(lambda request: httpx.Response(200, json={"public": True}))
    with pytest.raises(model_storage.ModelStorageUnavailable, match="private"):
        model_storage.upload_training_csv(key, b"data")
    provider(lambda request: httpx.Response(200, json={"public": False}) if "/bucket/" in request.url.path
             else httpx.Response(500, text="secret-private-provider-response"))
    with pytest.raises(model_storage.ModelStorageUnavailable) as error:
        model_storage.download_training_csv(key)
    assert "secret-private-provider-response" not in str(error.value)


def test_upload_failure_records_safe_terminal_status_and_cleans_csv(client, baseline, monkeypatch):
    def fail(*args):
        raise model_storage.ModelStorageUnavailable("Private training storage unavailable.")
    monkeypatch.setattr(model_storage, "upload_training_csv", fail)
    assert submit(client, baseline).status_code == 503
    assert jobs.get_job(1).state == "failed"
    with jobs.SessionLocal() as db:
        assert db.query(Job).one().csv_key is None


def test_registration_failure_rolls_back_job_and_registry_together(client, baseline, durable_registry, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError
    job = submit(client, baseline).json()
    before = registry.read_registry()
    candidate = {**before[0], "model_id": "atomic_candidate", "model_file": "atomic_candidate.joblib", "is_active": False}
    registry.artifact_path(candidate["model_file"]).write_bytes(b"synthetic-candidate")
    with jobs.SessionLocal.begin() as db:
        db.get(Job, job["job_id"]).state = "running"
    def fail(*args):
        raise SQLAlchemyError("private-db-diagnostic")
    monkeypatch.setattr(registry, "write_registry", fail)
    with pytest.raises(model_storage.ModelStorageUnavailable):
        jobs.register_result(job["job_id"], candidate)
    assert registry.read_registry() == before
    with jobs.SessionLocal() as db:
        row = db.get(Job, job["job_id"])
        assert row.state == "running" and row.model_id is None and row.percentage == 0
