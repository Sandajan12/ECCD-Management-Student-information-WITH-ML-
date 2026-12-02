"""Trusted model registry: private PostgreSQL/Supabase in production, local in development."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from pathlib import Path
from threading import RLock

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.config.database import SessionLocal
from backend.config.settings import settings
from backend.ml import model_storage
from backend.ml.common import ARTIFACTS
from backend.models.ml_registry import MLModelRegistry
from backend.schemas.ml import RegisteredModel

REGISTRY_PATH = ARTIFACTS / "model_registry.json"
_lock = RLock()
_database_row: ContextVar[MLModelRegistry | None] = ContextVar("ml_registry_row", default=None)
_cache: tempfile.TemporaryDirectory | None = None
CACHE_DIRECTORY: Path | None = None


def remote_storage() -> bool:
    return settings.ML_MODEL_STORAGE == "supabase"


@contextmanager
def database_registry(*, lock: bool = False, session=None):
    current = _database_row.get()
    if current is not None:
        yield current
        return
    try:
        # Borrowed transactions must take the same Python-before-database lock order.
        with (_lock if lock else nullcontext()), (SessionLocal.begin() if session is None else nullcontext(session)) as db:
            query = select(MLModelRegistry).where(MLModelRegistry.registry_id == 1)
            row = db.execute(query.with_for_update() if lock else query).scalar_one_or_none()
            if row is None:
                raise model_storage.ModelStorageUnavailable("Model registry is not initialized; explicitly apply migration 023.")
            token = _database_row.set(row)
            try:
                yield row
            finally:
                _database_row.reset(token)
    except SQLAlchemyError:
        raise model_storage.ModelStorageUnavailable("Model registry is unavailable; no model change was confirmed.") from None


def check_training_storage() -> None:
    if settings.production and not remote_storage():
        raise model_storage.ModelStorageUnavailable(
            "Configure durable Supabase model storage before changing models in production.")
    if remote_storage():
        read_registry()
        model_storage.check_bucket()


@contextmanager
def registry_lock():
    if remote_storage():
        with _lock, database_registry(lock=True):
            yield
        return
    # The file lock also serializes separate API worker processes.
    with _lock, REGISTRY_PATH.with_suffix(".lock").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            if not handle.read(1):
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def artifact_path(filename: str) -> Path:
    global _cache, CACHE_DIRECTORY
    model_storage.validate_filename(filename)
    if remote_storage() and CACHE_DIRECTORY is None:
        with _lock:
            if CACHE_DIRECTORY is None:
                try:
                    _cache = tempfile.TemporaryDirectory(prefix="ames-ml-models-")
                    CACHE_DIRECTORY = Path(_cache.name)
                except OSError:
                    raise model_storage.ModelStorageUnavailable("Private model cache is unavailable.") from None
    directory = CACHE_DIRECTORY if remote_storage() else REGISTRY_PATH.parent
    path = (directory / filename).resolve()
    if path.parent != directory.resolve():
        raise ValueError("Invalid registered artifact path")
    return path


def validate_registry(rows: list[dict]) -> list[dict]:
    models = [RegisteredModel.model_validate(row).model_dump(mode="json") for row in rows]
    if (sum(row["is_active"] for row in models) != 1
            or len({row["model_id"] for row in models}) != len(models)
            or len({row["model_file"] for row in models}) != len(models)):
        raise ValueError("Registry requires unique models and exactly one active model")
    for row in models:
        artifact_path(row["model_file"])
    return models


def read_registry() -> list[dict]:
    if remote_storage():
        with database_registry() as row:
            models = validate_registry(row.models)
            if (not isinstance(row.artifact_hashes, dict)
                    or set(row.artifact_hashes) != {model["model_file"] for model in models}
                    or any(not isinstance(digest, str) or len(digest) != 64
                           or any(char not in "0123456789abcdef" for char in digest)
                           for digest in row.artifact_hashes.values())):
                raise model_storage.ModelStorageUnavailable("Model registry checksums are invalid; existing state was preserved.")
            return models
    return validate_registry(json.loads(REGISTRY_PATH.read_text(encoding="utf-8")))


def write_registry(models: list[dict]) -> None:
    models = validate_registry(models)
    if remote_storage():
        row = _database_row.get()
        if row is None:
            raise RuntimeError("Registry writes require the database row lock")
        row.models = models
        row.artifact_hashes = {model["model_file"]: row.artifact_hashes[model["model_file"]] for model in models}
        return
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=REGISTRY_PATH.parent,
                                         suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(models, handle, indent=2, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, REGISTRY_PATH)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def resolve_artifact(filename: str) -> Path:
    path = artifact_path(filename)
    if not remote_storage():
        return path
    with database_registry() as row:
        read_registry()
        digest = row.artifact_hashes.get(filename)
    if digest is None:
        raise model_storage.ModelStorageUnavailable("Model is not registered.")
    # Digest-qualified cache paths cannot reuse another version after activation.
    cached = path.with_name(digest + "_" + path.name)
    if cached.is_file():
        return cached
    bundled = ARTIFACTS / filename
    content = bundled.read_bytes() if bundled.is_file() else model_storage.download_artifact(filename)
    if hashlib.sha256(content).hexdigest() != digest:
        raise model_storage.ModelStorageUnavailable("Stored model checksum does not match the registry; model was not loaded.")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=CACHE_DIRECTORY, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, cached)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return cached


def active_model_path() -> Path:
    with database_registry() if remote_storage() else nullcontext():
        return resolve_artifact(next(row["model_file"] for row in read_registry() if row["is_active"]))


def register_model(model: dict, on_uploaded=None) -> None:
    model = RegisteredModel.model_validate(model).model_dump(mode="json")
    with registry_lock():
        models = read_registry()
        if any(row["model_id"] == model["model_id"] or row["model_file"] == model["model_file"] for row in models):
            raise ValueError("Model is already registered")
        if remote_storage():
            row = _database_row.get()
            if model["model_file"] in row.pending_deletions:
                raise ValueError("Model filename is pending deletion")
            content = artifact_path(model["model_file"]).read_bytes()
            model_storage.upload_artifact(model["model_file"], content)
            row.artifact_hashes = {**row.artifact_hashes, model["model_file"]: hashlib.sha256(content).hexdigest()}
            # If the commit's outcome is uncertain, retain the uploaded object:
            # deleting it here could destroy a successfully registered model.
        if on_uploaded is not None:
            on_uploaded()
        write_registry([*models, model])


def activate_model(model_id: str) -> dict:
    from backend.ml.inference import load_model, reload_active_model

    check_training_storage()
    with registry_lock():
        models = read_registry()
        selected = next((row for row in models if row["model_id"] == model_id), None)
        if selected is None:
            raise KeyError(model_id)
        try:
            load_model(resolve_artifact(selected["model_file"]))
        except KeyError as exc:
            raise ValueError("Invalid model bundle") from exc
        updated = [{**row, "is_active": row["model_id"] == model_id} for row in models]
        write_registry(updated)
        try:
            reload_active_model()
        except Exception:
            write_registry(models)
            raise
        return next(row for row in updated if row["is_active"])


def delete_model(model_id: str) -> None:
    check_training_storage()
    with registry_lock():
        models = read_registry()
        selected = next((row for row in models if row["model_id"] == model_id), None)
        if selected is None:
            raise KeyError(model_id)
        if selected["is_active"]:
            raise ValueError("Cannot delete the currently applied model")
        if (selected["model_id"] == "hybrid_1901_5class"
                or selected["model_name"] == "Original Hybrid 1901 Five-Class Random Forest"):
            raise ValueError("Cannot delete the original baseline model")
        updated = [row for row in models if row["model_id"] != model_id]
        if remote_storage():
            row = _database_row.get()
            row.pending_deletions = [*row.pending_deletions, selected["model_file"]]
            write_registry(updated)
        else:
            write_registry(updated)
            try:
                artifact_path(selected["model_file"]).unlink(missing_ok=True)
            except OSError:
                write_registry(models)
                raise
    if remote_storage():
        try:
            retry_pending_deletions()
        except OSError:
            logging.getLogger(__name__).warning("Inactive model was removed from the registry; file cleanup remains pending.")


def retry_pending_deletions() -> None:
    """Deletion intent survives outages; run again after storage recovers."""
    with registry_lock():
        row = _database_row.get()
        if row is None:
            return
        remaining = []
        for filename in row.pending_deletions:
            if filename in row.artifact_hashes:
                raise ValueError("Cannot remove a registered artifact")
            try:
                model_storage.delete_artifact(filename)
                artifact_path(filename).unlink(missing_ok=True)
            except OSError:
                remaining.append(filename)
                logging.getLogger(__name__).warning("Inactive model file deletion is pending; retry cleanup after storage recovers.")
        row.pending_deletions = remaining
