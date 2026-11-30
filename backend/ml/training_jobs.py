"""Durable, fenced training jobs shared by HTTP callers and worker processes."""
import hashlib
import logging
import uuid
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from threading import Event, Thread

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.config.database import SessionLocal
from backend.ml import model_registry as registry
from backend.ml import model_storage
from backend.ml.retraining import train_candidate
from backend.models.ml_training_job import MLTrainingJob as Job
from backend.schemas.ml import RetrainOptions, TrainingJobResponse

ACTIVE = ("queued", "running")
STALE_AFTER = timedelta(minutes=5)
logger = logging.getLogger(__name__)


class TrainingBusy(ValueError):
    pass


class JobInterrupted(RuntimeError):
    pass


def now():
    return datetime.now(timezone.utc)


def response(row):
    values = {key: getattr(row, key) for key in TrainingJobResponse.model_fields}
    for key in ("created_at", "started_at", "finished_at", "heartbeat_at"):
        if values[key] is not None and values[key].tzinfo is None:
            values[key] = values[key].replace(tzinfo=timezone.utc)
    return TrainingJobResponse.model_validate(values)


def fence_stale():
    with SessionLocal.begin() as db:
        db.execute(update(Job).where(Job.state.in_(ACTIVE), Job.heartbeat_at < now() - STALE_AFTER).values(
            state="interrupted", stage="Training interrupted", finished_at=now(),
            error_message="Training stopped reporting progress. Submit again manually; the applied model was preserved."))


def cleanup_csvs():
    with SessionLocal() as db:
        pending = [(row.job_id, row.csv_key) for row in db.scalars(
            select(Job).where(Job.state.not_in(ACTIVE), Job.csv_key.is_not(None)))]
    for job_id, key in pending:
        try:
            model_storage.delete_training_csv(key)
            with SessionLocal.begin() as db:
                db.execute(update(Job).where(Job.job_id == job_id, Job.csv_key == key).values(csv_key=None))
        except OSError:
            logger.warning("Private training CSV cleanup pending; worker will retry.")


def create_job(owner_id: int, raw: bytes, options: RetrainOptions, *, background: bool = True) -> TrainingJobResponse:
    registry.check_training_storage()
    fence_stale()
    job_id = uuid.uuid4().hex
    key = f"training-{job_id}.csv"
    try:
        with SessionLocal.begin() as db:
            db.add(Job(job_id=job_id, owner_user_id=owner_id, state="queued", stage="Queued", percentage=0,
                       created_at=now(), heartbeat_at=now(), csv_key=key, csv_ready=False,
                       csv_sha256=hashlib.sha256(raw).hexdigest(), options=options.model_dump()))
    except IntegrityError:
        raise TrainingBusy("A model training job is already active. Wait for it to finish.") from None
    try:
        model_storage.upload_training_csv(key, raw)
        with SessionLocal.begin() as db:
            row = db.get(Job, job_id, with_for_update=True)
            interrupted = row.state != "queued"
            # A late upload may finish after stale-job cleanup; retain its deletion intent.
            row.csv_key = key
            if not interrupted:
                row.csv_ready = background
                row.heartbeat_at = now()
            result = response(row)
        if interrupted:
            raise JobInterrupted()
        return result
    except Exception:
        fail_job(job_id, "Training dataset storage is unavailable. Submit again manually.")
        with SessionLocal.begin() as db:
            db.execute(update(Job).where(Job.job_id == job_id, Job.state.not_in(ACTIVE)).values(csv_key=key))
        cleanup_csvs()
        raise


def get_job(owner_id: int, job_id: str | None = None):
    fence_stale()
    with SessionLocal() as db:
        query = select(Job).where(Job.owner_user_id == owner_id)
        query = query.where(Job.job_id == job_id) if job_id else query.order_by(Job.created_at.desc()).limit(1)
        row = db.scalar(query)
        return response(row) if row else None


def fail_job(job_id: str, message: str, *, interrupted: bool = False):
    with SessionLocal.begin() as db:
        db.execute(update(Job).where(Job.job_id == job_id, Job.state.in_(ACTIVE)).values(
            state="interrupted" if interrupted else "failed",
            stage="Training interrupted" if interrupted else "Training failed", error_message=message, finished_at=now()))


def progress(job_id: str, percentage: int, stage: str):
    with SessionLocal.begin() as db:
        changed = db.execute(update(Job).where(Job.job_id == job_id, Job.state == "running",
            Job.heartbeat_at >= now() - STALE_AFTER).values(
                percentage=percentage, stage=stage, heartbeat_at=now()))
        if changed.rowcount != 1:
            raise JobInterrupted()


def heartbeat(job_id: str, stop: Event):
    while not stop.wait(15):
        try:
            with SessionLocal.begin() as db:
                changed = db.execute(update(Job).where(Job.job_id == job_id, Job.state == "running",
                    Job.heartbeat_at >= now() - STALE_AFTER).values(heartbeat_at=now()))
                if changed.rowcount != 1:
                    return
        except SQLAlchemyError:
            logger.warning("Training heartbeat unavailable; stale registration remains fenced.")


def register_result(job_id: str, entry: dict):
    # The job lock fences stale workers; production registry + success commit together.
    with SessionLocal.begin() as db:
        row = db.get(Job, job_id, with_for_update=True)
        stamp = row.heartbeat_at.replace(tzinfo=timezone.utc) if row.heartbeat_at.tzinfo is None else row.heartbeat_at
        if row.state != "running" or stamp < now() - STALE_AFTER:
            raise JobInterrupted()
        def uploaded():
            row.percentage, row.stage = 99, "Model uploaded"
            row.heartbeat_at = now()
            db.flush()
        with registry.database_registry(lock=True, session=db) if registry.remote_storage() else nullcontext():
            registry.register_model(entry, on_uploaded=uploaded)
            row.model_id = entry["model_id"]
            row.state, row.percentage, row.stage = "succeeded", 100, "Model registered (inactive)"
            row.finished_at = row.heartbeat_at = now()


def run_job(job_id: str | None = None, *, propagate: bool = False):
    fence_stale()
    with SessionLocal.begin() as db:
        query = select(Job).where(Job.state == "queued")
        if job_id:
            query = query.where(Job.job_id == job_id)
        else:
            query = query.where(Job.csv_ready.is_(True))
        row = db.scalar(query.with_for_update(skip_locked=True).limit(1))
        if row is None:
            if job_id:
                raise JobInterrupted()
            return None
        job_id, key, digest, options = row.job_id, row.csv_key, row.csv_sha256, row.options
        row.state, row.stage = "running", "Validating dataset"
        row.started_at = row.heartbeat_at = now()
    stop = Event()
    pulse = Thread(target=heartbeat, args=(job_id, stop), daemon=True)
    pulse.start()
    try:
        raw = model_storage.download_training_csv(key)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Training CSV checksum mismatch; submit again manually.")
        result = train_candidate(raw.decode("utf-8-sig"), RetrainOptions.model_validate(options),
            progress=lambda pct, stage: progress(job_id, pct, stage) if pct < 100 else None,
            register=lambda entry: register_result(job_id, entry))
        return result
    except JobInterrupted:
        fail_job(job_id, "Training stopped reporting progress. Submit again manually; the applied model was preserved.", interrupted=True)
        if propagate:
            raise
        return None
    except Exception:
        fail_job(job_id, "Model training could not complete. The applied model was preserved; submit again manually.")
        if propagate:
            raise
        logger.warning("Model training stopped; safe status is available to its owner.")
        return None
    finally:
        stop.set()
        pulse.join(timeout=2)
        cleanup_csvs()
