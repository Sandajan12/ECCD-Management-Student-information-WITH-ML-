"""Local trusted artifact registry; updates are serialized and atomically replaced."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
from threading import RLock

from backend.ml.common import ARTIFACTS
from backend.schemas.ml import RegisteredModel

REGISTRY_PATH = ARTIFACTS / "model_registry.json"
_lock = RLock()


@contextmanager
def registry_lock():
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
    path = (REGISTRY_PATH.parent / filename).resolve()
    if path.parent != REGISTRY_PATH.parent.resolve() or path.suffix != ".joblib":
        raise ValueError("Invalid registered artifact path")
    return path


def read_registry() -> list[dict]:
    rows = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    models = [RegisteredModel.model_validate(row).model_dump(mode="json") for row in rows]
    if (sum(row["is_active"] for row in models) != 1
            or len({row["model_id"] for row in models}) != len(models)
            or len({row["model_file"] for row in models}) != len(models)):
        raise ValueError("Registry requires unique models and exactly one active model")
    for row in models:
        artifact_path(row["model_file"])
    return models


def write_registry(models: list[dict]) -> None:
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


def active_model_path() -> Path:
    return artifact_path(next(row["model_file"] for row in read_registry() if row["is_active"]))


def register_model(model: dict) -> None:
    model = RegisteredModel.model_validate(model).model_dump(mode="json")
    with registry_lock():
        models = read_registry()
        if any(row["model_id"] == model["model_id"] or row["model_file"] == model["model_file"] for row in models):
            raise ValueError("Model is already registered")
        write_registry([*models, model])


def activate_model(model_id: str) -> dict:
    from backend.ml.inference import load_model, reload_active_model

    with registry_lock():
        models = read_registry()
        selected = next((row for row in models if row["model_id"] == model_id), None)
        if selected is None:
            raise KeyError(model_id)
        try:
            load_model(artifact_path(selected["model_file"]))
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
    with registry_lock():
        models = read_registry()
        selected = next((row for row in models if row["model_id"] == model_id), None)
        if selected is None:
            raise KeyError(model_id)
        if selected["is_active"]:
            raise ValueError("Cannot delete the currently applied model")
        updated = [row for row in models if row["model_id"] != model_id]
        write_registry(updated)
        try:
            artifact_path(selected["model_file"]).unlink(missing_ok=True)
        except OSError:
            write_registry(models)
            raise
