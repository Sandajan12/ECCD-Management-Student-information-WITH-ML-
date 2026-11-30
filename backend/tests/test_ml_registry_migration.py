"""Migration 023 and real row locks in disposable loopback PostgreSQL schemas."""
from concurrent.futures import ThreadPoolExecutor
import copy
import hashlib
import re
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from backend.config.database import engine
from backend.config.settings import settings
from backend.migrations import ml_model_registry as migration
from backend.migrations.phase1 import MigrationError, select_schema
from backend.ml import model_registry as registry, model_storage
from backend.ml.common import ARTIFACTS


@pytest.fixture
def isolated_registry():
    assert engine.url.host in ("localhost", "127.0.0.1", "::1") and engine.url.database == "ames_parity_dev", \
        "Migration tests require isolated loopback ames_parity_dev"
    schema = "ml_registry_test_" + uuid4().hex
    with engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        select_schema(connection, schema)
        connection.execute(text("CREATE TABLE ames_schema_migrations(version text PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE school_sentinel(id integer PRIMARY KEY, value text NOT NULL)"))
        connection.execute(text("INSERT INTO school_sentinel VALUES (1, 'preserve school records')"))
    isolated = create_engine(engine.url, connect_args={"options": f"-csearch_path={schema},public"})
    try:
        yield schema, isolated
    finally:
        isolated.dispose()
        assert re.fullmatch(r"ml_registry_test_[a-f0-9]{32}", schema)
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))


def test_explicit_migration_is_additive_private_and_repeatable(isolated_registry):
    schema, isolated = isolated_registry
    with isolated.begin() as connection:
        with pytest.raises(MigrationError, match="Explicitly apply"):
            migration.check_ml_model_registry(connection, schema)
        assert migration.apply_ml_model_registry(connection, schema) is True
        before = list(connection.execute(text("SELECT * FROM ml_model_registry")))
        assert migration.apply_ml_model_registry(connection, schema) is False
        migration.check_ml_model_registry(connection, schema)
        assert list(connection.execute(text("SELECT * FROM ml_model_registry"))) == before
        assert set(inspect(connection).get_table_names(schema=schema)) == {
            "ames_schema_migrations", "school_sentinel", "ml_model_registry"}
        assert connection.execute(text("SELECT value FROM school_sentinel WHERE id=1")).scalar_one() == "preserve school records"
        entry = before[0].models[0]
        assert before[0].artifact_hashes[entry["model_file"]] == hashlib.sha256((ARTIFACTS / entry["model_file"]).read_bytes()).hexdigest()


def test_caller_rollback_removes_new_table_and_ledger_entry(isolated_registry):
    schema, isolated = isolated_registry
    with pytest.raises(RuntimeError, match="rollback"), isolated.begin() as connection:
        migration.apply_ml_model_registry(connection, schema)
        raise RuntimeError("rollback")
    with isolated.begin() as connection:
        assert not inspect(connection).has_table("ml_model_registry", schema=schema)
        assert connection.execute(text("SELECT count(*) FROM ames_schema_migrations")).scalar_one() == 0
        assert connection.execute(text("SELECT count(*) FROM school_sentinel")).scalar_one() == 1


def test_unrecorded_table_is_never_overwritten(isolated_registry):
    schema, isolated = isolated_registry
    with isolated.begin() as connection:
        connection.execute(text("CREATE TABLE ml_model_registry (preserved text)"))
        with pytest.raises(MigrationError, match="Unrecorded"):
            migration.apply_ml_model_registry(connection, schema)
        assert [column["name"] for column in inspect(connection).get_columns("ml_model_registry", schema=schema)] == ["preserved"]


def test_database_locks_preserve_concurrent_candidate_registrations(isolated_registry, monkeypatch, tmp_path):
    schema, isolated = isolated_registry
    with isolated.begin() as connection:
        migration.apply_ml_model_registry(connection, schema)
    monkeypatch.setattr(settings, "ML_MODEL_STORAGE", "supabase")
    monkeypatch.setattr(registry, "SessionLocal", sessionmaker(bind=isolated))
    monkeypatch.setattr(registry, "CACHE_DIRECTORY", tmp_path)
    monkeypatch.setattr(model_storage, "upload_artifact", lambda *args: None)
    # Separate processes do not share the Python lock; exercise PostgreSQL alone.
    from contextlib import nullcontext
    monkeypatch.setattr(registry, "_lock", nullcontext())
    original = registry.read_registry()[0]
    candidates = []
    for index in range(4):
        candidate = {**copy.deepcopy(original), "model_id": f"concurrent_{index}",
                     "model_file": f"concurrent_{index}.joblib", "is_active": False}
        registry.artifact_path(candidate["model_file"]).write_bytes(b"candidate")
        candidates.append(candidate)
    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(registry.register_model, candidates))
    models = registry.read_registry()
    assert {model["model_id"] for model in models} == {original["model_id"], *(row["model_id"] for row in candidates)}
    assert sum(row["is_active"] for row in models) == 1
