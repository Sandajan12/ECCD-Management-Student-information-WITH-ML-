"""023: add private durable ML registry state; never alter school tables."""
import argparse
import hashlib
import json

from sqlalchemy import inspect, select, text

from backend.config.database import engine
from backend.migrations.phase1 import LEDGER, MigrationError, select_schema
from backend.ml.common import ARTIFACTS
from backend.ml.model_registry import validate_registry
from backend.models.ml_registry import MLModelRegistry

VERSION = "023_ml_model_registry"
TABLE = MLModelRegistry.__table__


def check_ml_model_registry(connection, schema="public"):
    select_schema(connection, schema)
    inspector = inspect(connection)
    if not inspector.has_table(TABLE.name, schema=schema):
        raise MigrationError("Explicitly apply backend.migrations.ml_model_registry --apply before enabling Supabase model storage")
    columns = {column["name"]: column for column in inspector.get_columns(TABLE.name, schema=schema)}
    if (set(columns) != set(TABLE.columns.keys())
            or any(columns[column.name]["nullable"] != column.nullable
                   or str(columns[column.name]["type"]) != str(column.type) for column in TABLE.columns)
            or inspector.get_pk_constraint(TABLE.name, schema=schema)["constrained_columns"] != ["registry_id"]
            or "ck_ml_registry_singleton" not in {c["name"] for c in inspector.get_check_constraints(TABLE.name, schema=schema)}):
        raise MigrationError("ML registry schema differs from migration 023")
    if not connection.execute(text("SELECT relrowsecurity FROM pg_class WHERE oid=to_regclass('ml_model_registry')")).scalar_one():
        raise MigrationError("ML registry requires RLS")
    if connection.execute(text("SELECT EXISTS(SELECT 1 FROM pg_policy WHERE polrelid=to_regclass('ml_model_registry'))")).scalar_one():
        raise MigrationError("ML registry must have no public API policies")
    for role in ("anon", "authenticated"):
        if connection.execute(text("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:role)"), {"role": role}).scalar_one():
            if any(connection.execute(text("SELECT has_table_privilege(:role, 'ml_model_registry', :privilege)"),
                                      {"role": role, "privilege": privilege}).scalar_one()
                   for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE")):
                raise MigrationError("ML registry must deny public API roles")
    rows = list(connection.execute(select(TABLE)).mappings())
    if len(rows) != 1 or rows[0]["registry_id"] != 1:
        raise MigrationError("ML registry requires its singleton row")
    try:
        models = validate_registry(rows[0]["models"])
        hashes = rows[0]["artifact_hashes"]
        if (set(hashes) != {model["model_file"] for model in models}
                or any(len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest) for digest in hashes.values())
                or not isinstance(rows[0]["pending_deletions"], list)):
            raise ValueError()
    except (ValueError, TypeError):
        raise MigrationError("ML registry data is invalid; existing state was preserved") from None
    if not connection.execute(text(f"SELECT EXISTS(SELECT 1 FROM {LEDGER} WHERE version=:version)"), {"version": VERSION}).scalar_one():
        raise MigrationError("Migration 023 is not recorded")


def apply_ml_model_registry(connection, schema="public"):
    select_schema(connection, schema)
    connection.execute(text("SET LOCAL lock_timeout='5s'"))
    connection.execute(text(f"LOCK TABLE {LEDGER} IN EXCLUSIVE MODE"))
    if connection.execute(text(f"SELECT EXISTS(SELECT 1 FROM {LEDGER} WHERE version=:version)"), {"version": VERSION}).scalar_one():
        check_ml_model_registry(connection, schema)
        return False
    if inspect(connection).has_table(TABLE.name, schema=schema):
        raise MigrationError("Unrecorded ML registry table exists; review before applying 023")
    models = validate_registry(json.loads((ARTIFACTS / "model_registry.json").read_text(encoding="utf-8")))
    hashes = {model["model_file"]: hashlib.sha256((ARTIFACTS / model["model_file"]).read_bytes()).hexdigest() for model in models}
    TABLE.create(connection)
    connection.execute(text("ALTER TABLE ml_model_registry ENABLE ROW LEVEL SECURITY"))
    connection.execute(text("REVOKE ALL ON ml_model_registry FROM PUBLIC"))
    for role in ("anon", "authenticated"):
        if connection.execute(text("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:role)"), {"role": role}).scalar_one():
            connection.execute(text(f'REVOKE ALL ON ml_model_registry FROM "{role}"'))
    connection.execute(TABLE.insert().values(registry_id=1, models=models, artifact_hashes=hashes, pending_deletions=[]))
    connection.execute(text(f"INSERT INTO {LEDGER}(version) VALUES (:version)"), {"version": VERSION})
    check_ml_model_registry(connection, schema)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--schema", default="public")
    args = parser.parse_args()
    try:
        with engine.begin() as connection:
            (apply_ml_model_registry if args.apply else check_ml_model_registry)(connection, args.schema)
        print("Migration 023 verified.")
        return 0
    except MigrationError as error:
        print(f"Migration 023 stopped: {error}. No changes committed.")
    except Exception as error:
        print(f"Migration 023 stopped ({type(error).__name__}). No changes committed.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
