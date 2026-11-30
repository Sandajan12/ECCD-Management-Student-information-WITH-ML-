"""Private ML runtime state, independent of school records and school backups."""
from sqlalchemy import CheckConstraint, Column, Integer, JSON
from sqlalchemy.orm import declarative_base

# Keep runtime model state outside the school backup/restore metadata.
RegistryBase = declarative_base()


class MLModelRegistry(RegistryBase):
    __tablename__ = "ml_model_registry"
    __table_args__ = (CheckConstraint("registry_id = 1", name="ck_ml_registry_singleton"),)

    registry_id = Column(Integer, primary_key=True, autoincrement=False)
    models = Column(JSON, nullable=False)
    artifact_hashes = Column(JSON, nullable=False)
    pending_deletions = Column(JSON, nullable=False)
