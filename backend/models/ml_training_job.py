"""Private runtime jobs: deliberately excluded from school backup metadata."""
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Index,
    Integer,
    String,
    text,
)

from backend.models.ml_registry import RegistryBase


class MLTrainingJob(RegistryBase):
    __tablename__ = "ml_training_jobs"
    __table_args__ = (
        CheckConstraint("state IN ('queued','running','succeeded','failed','interrupted')", name="ck_training_job_state"),
        CheckConstraint("percentage BETWEEN 0 AND 100", name="ck_training_job_percentage"),
        Index("ux_training_job_active", text("(1)"), unique=True,
              postgresql_where=text("state IN ('queued','running')"),
              sqlite_where=text("state IN ('queued','running')")),
        Index("ix_training_job_owner_created", "owner_user_id", "created_at"),
    )

    job_id = Column(String(32), primary_key=True)
    owner_user_id = Column(Integer, nullable=False)
    state = Column(String(16), nullable=False)
    stage = Column(String(100), nullable=False)
    percentage = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    started_at = Column(DateTime(timezone=True))
    finished_at = Column(DateTime(timezone=True))
    heartbeat_at = Column(DateTime(timezone=True), nullable=False)
    model_id = Column(String(100))
    error_message = Column(String(500))
    csv_key = Column(String(100))
    csv_sha256 = Column(String(64), nullable=False)
    csv_ready = Column(Boolean, nullable=False, default=False)
    options = Column(JSON, nullable=False)
