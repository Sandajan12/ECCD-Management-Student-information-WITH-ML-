import logging
import time
from contextlib import asynccontextmanager

import socketio
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from backend.config.database import SessionLocal, database_ready, engine
from backend.config.settings import settings as runtime_settings
from backend.migrations.adviser_takeover import check_adviser_takeover
from backend.migrations.auth_security_version import check_auth_security_version
from backend.migrations.eccd_evaluator_tracking import check_eccd_evaluator_tracking
from backend.migrations.eccd_question_sequence import check_eccd_question_sequence
from backend.migrations.email_only_identity import check_email_only_identity
from backend.migrations.ml_model_registry import check_ml_model_registry
from backend.migrations.ml_training_jobs import check_ml_training_jobs
from backend.migrations.optional_student_lrn import check_optional_student_lrn
from backend.migrations.parent_assessment_access import check_parent_assessment_access
from backend.migrations.parent_eccd_marks import check_parent_eccd_marks
from backend.migrations.parent_home_observations import check_parent_home_observations
from backend.migrations.parent_linking import check_parent_linking
from backend.migrations.parent_predictions import check_parent_predictions
from backend.migrations.parity_batch2 import check_batch2
from backend.migrations.phase1 import MigrationError
from backend.migrations.phase2 import check_phase2
from backend.migrations.refresh_cookie_sessions import check_refresh_cookie_sessions
from backend.migrations.system_name import check_system_name
from backend.migrations.teacher_marked_at import check_teacher_marked_at
from backend.ml.inference import warm_inference
from backend.ml.model_storage import check_bucket as check_model_bucket
from backend.ml.training_worker import ensure_fallback, stop_fallback
from backend.routes import (
    analytics,
    auth,
    backup,
    chairman,
    eccd,
    eccd_config,
    messages,
    ml,
    parents,
    sections,
    settings,
    students,
    teachers,
)
from backend.routes.home_observations import router as home_observations_router
from backend.schemas.common import MessageResult
from backend.schemas.health import HealthResponse, ReadinessResponse
from backend.utils.http_middleware import (
    RequestLimitsMiddleware,
    SecurityHeadersMiddleware,
    UnreadPollingFilter,
    security_headers,
)
from backend.utils.realtime import SocketHandshakeMiddleware, sio
from backend.utils.reference_data import seed_reference_data

access_logger = logging.getLogger("uvicorn.access")
if not any(isinstance(item, UnreadPollingFilter) for item in access_logger.filters):
    access_logger.addFilter(UnreadPollingFilter())


def check_evaluator_tracking_readiness(connection, schema):
    """Inspect provenance before the generic schema check; never apply upgrades."""
    required = {"parent_id", "evaluator_role", "teacher_evaluation_date", "parent_submitted_at"}
    inspector = inspect(connection)
    columns = (
        {column["name"] for column in inspector.get_columns("student_eccd_evaluations", schema=schema)}
        if inspector.has_table("student_eccd_evaluations", schema=schema) else set()
    )
    try:
        missing = required - columns
        if missing:
            raise MigrationError("student_eccd_evaluations missing columns: " + ", ".join(sorted(missing)))
        check_eccd_evaluator_tracking(connection, schema)
    except MigrationError as error:
        diagnostic = (
            f"ECCD evaluator tracking schema is not ready: {error}. "
            "Administrator: run python -m backend.migrations.eccd_evaluator_tracking --apply"
        )
        logging.getLogger("uvicorn.error").error(diagnostic)
        raise MigrationError(diagnostic) from None


def initialize_runtime():
    # Schema checks never apply migrations; upgrades require explicit maintenance commands.
    with engine.begin() as connection:
        schema = connection.execute(text("SELECT current_schema()")).scalar_one()
        check_evaluator_tracking_readiness(connection, schema)
        check_teacher_marked_at(connection, schema)
        check_adviser_takeover(connection, schema)
        check_parent_assessment_access(connection, schema)
        check_parent_eccd_marks(connection, schema)
        check_parent_predictions(connection, schema)
        check_parent_linking(connection, schema)
        check_auth_security_version(connection, schema)
        check_email_only_identity(connection, schema)
        check_refresh_cookie_sessions(connection, schema)
        check_parent_home_observations(connection, schema)
        check_system_name(connection, schema)
        check_phase2(connection, schema)
        check_optional_student_lrn(connection, schema)
        check_eccd_question_sequence(connection, schema)
        check_batch2(connection, schema)
    with SessionLocal() as db:
        seed_reference_data(db)
    try:
        with engine.begin() as connection:
            check_ml_training_jobs(connection, schema)
        ensure_fallback()
    except (OSError, ValueError, MigrationError):
        logging.getLogger("uvicorn.error").error("Model training jobs unavailable; explicitly check migration 024. No schema changes applied.")
    try:
        if runtime_settings.ML_MODEL_STORAGE == "supabase":
            with engine.begin() as connection:
                check_ml_model_registry(connection, schema)
            check_model_bucket()
        warm_inference()
        if runtime_settings.ML_MODEL_STORAGE == "supabase":
            logging.getLogger("uvicorn.error").info("[ML] Supabase model registry and private bucket ready.")
    except (OSError, ValueError, KeyError, TypeError, MigrationError):
        logging.getLogger("uvicorn.error").error("ML research artifacts unavailable; prediction endpoints will return 503.")


@asynccontextmanager
async def lifespan(api):
    await run_in_threadpool(initialize_runtime)
    if runtime_settings.otp_enabled:
        logging.getLogger("uvicorn.error").info("[AUTH] Email OTP enabled; %s delivery active.", runtime_settings.EMAIL_TRANSPORT)
    else:
        logging.getLogger("uvicorn.error").info("[DEV] OTP bypass enabled; SMTP delivery skipped.")
    yield
    stop_fallback()

api = FastAPI(title="AMES System", lifespan=lifespan)

api.add_middleware(GZipMiddleware, minimum_size=500)
api.add_middleware(RequestLimitsMiddleware)
api.add_middleware(SecurityHeadersMiddleware)

# Configure CORS for the Vite/React frontend
api.add_middleware(
    CORSMiddleware,
    allow_origins=runtime_settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Device-Token"],
    expose_headers=["Content-Disposition", "Retry-After", "Date"],
)

# Mount Routers
for router in (auth.router, eccd.router, sections.router, students.router,
               students.message_router, students.chairman_router, settings.router, settings.chairman_router,
               analytics.router, analytics.legacy_router, teachers.router, teachers.student_router, messages.router, backup.router,
               backup.chairman_router, eccd_config.router, eccd_config.chairman_router,
               chairman.router, parents.router, ml.router, home_observations_router):
    api.include_router(router)

@api.get("/", response_model=MessageResult)
def root():
    return {"message": "Welcome to the AMES System API"}


@api.get("/healthz", response_model=HealthResponse)
@api.get("/api/health", response_model=HealthResponse)
def health():
    return {"status": "ok", "timestamp": int(time.time() * 1000)}


@api.get("/ready", response_model=ReadinessResponse, response_model_exclude_none=True, responses={503: {"model": ReadinessResponse}})
def ready():
    timestamp = int(time.time() * 1000)
    try:
        database_ready()
    except Exception:  # noqa: BLE001 - Readiness must return a sanitized failure for any database error.
        return JSONResponse(status_code=503, content={"status": "unready", "database": "disconnected", "timestamp": timestamp, "error": "Database unavailable"})
    return {"status": "ready", "database": "connected", "timestamp": timestamp}


@api.exception_handler(HTTPException)
async def http_error(request: Request, error: HTTPException):
    content = {"success": False, "detail": error.detail, "message": error.detail}
    if getattr(error, "code", None):
        content["code"] = error.code
    return JSONResponse(status_code=error.status_code, content=content, headers=error.headers)


@api.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError):
    # Passwords, challenge tokens and student identifiers must not be echoed in
    # validation responses. Retain FastAPI's location/type/message information.
    details = [{"loc": item["loc"], "type": item["type"], "msg": item["msg"]} for item in error.errors()]
    return JSONResponse(status_code=422, content={"success": False, "detail": details, "message": "Invalid request data."})


@api.exception_handler(Exception)
async def unexpected_error(request: Request, error: Exception):
    # Do not log raw exception strings: SQL/driver errors may contain secrets.
    logging.getLogger("uvicorn.error").error("Unhandled application error (%s).", type(error).__name__)
    headers = security_headers()
    if request.headers.get("origin") in runtime_settings.allowed_origins:
        headers.update({"Access-Control-Allow-Origin": request.headers["origin"], "Access-Control-Allow-Credentials": "true", "Vary": "Origin"})
    return JSONResponse(status_code=500, content={"success": False, "message": "Internal server error"}, headers=headers)


app = SecurityHeadersMiddleware(SocketHandshakeMiddleware(socketio.ASGIApp(sio, other_asgi_app=api)))
