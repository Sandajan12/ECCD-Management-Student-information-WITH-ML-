"""024: private durable training jobs. Explicit --check / --apply only."""
import argparse

from sqlalchemy import inspect, text

from backend.config.database import engine
from backend.migrations.phase1 import LEDGER, MigrationError, select_schema
from backend.models.ml_training_job import MLTrainingJob

VERSION = "024_ml_training_jobs"
TABLE = MLTrainingJob.__table__


def check_ml_training_jobs(connection, schema="public"):
    select_schema(connection, schema)
    inspector = inspect(connection)
    if not inspector.has_table(TABLE.name, schema=schema):
        raise MigrationError("Explicitly apply backend.migrations.ml_training_jobs --apply before training models")
    columns = {column["name"]: column for column in inspector.get_columns(TABLE.name, schema=schema)}
    checks = {item["name"] for item in inspector.get_check_constraints(TABLE.name, schema=schema)}
    indexes = {item["name"]: item for item in inspector.get_indexes(TABLE.name, schema=schema)}
    active = indexes.get("ux_training_job_active", {})
    predicate = str(active.get("dialect_options", {}).get("postgresql_where", ""))
    if (set(columns) != set(TABLE.columns.keys())
            or any(columns[col.name]["nullable"] != col.nullable
                   or str(columns[col.name]["type"].compile(dialect=connection.dialect)) != str(col.type.compile(dialect=connection.dialect))
                   for col in TABLE.columns)
            or inspector.get_pk_constraint(TABLE.name, schema=schema)["constrained_columns"] != ["job_id"]
            or not {"ck_training_job_state", "ck_training_job_percentage"} <= checks
            or not active.get("unique") or active.get("column_names") != [None]
            or [expr.strip("() ") for expr in active.get("expressions", [])] != ["1"]
            or "queued" not in predicate or "running" not in predicate):
        raise MigrationError("Training job schema differs from migration 024")
    if not connection.execute(text("SELECT relrowsecurity FROM pg_class WHERE oid=to_regclass('ml_training_jobs')")).scalar_one():
        raise MigrationError("Training jobs require RLS")
    if connection.execute(text("SELECT EXISTS(SELECT 1 FROM pg_policy WHERE polrelid=to_regclass('ml_training_jobs'))")).scalar_one():
        raise MigrationError("Training jobs must have no public API policies")
    for role in ("anon", "authenticated"):
        if (connection.execute(text("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:role)"), {"role": role}).scalar_one()
                and any(connection.execute(text("SELECT has_table_privilege(:role, 'ml_training_jobs', :privilege)"),
                    {"role": role, "privilege": privilege}).scalar_one() for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"))):
            raise MigrationError("Training jobs must deny public API roles")
    if not connection.execute(text(f"SELECT EXISTS(SELECT 1 FROM {LEDGER} WHERE version=:version)"), {"version": VERSION}).scalar_one():
        raise MigrationError("Migration 024 is not recorded")


def apply_ml_training_jobs(connection, schema="public"):
    select_schema(connection, schema)
    connection.execute(text("SET LOCAL lock_timeout='5s'"))
    connection.execute(text(f"LOCK TABLE {LEDGER} IN EXCLUSIVE MODE"))
    if connection.execute(text(f"SELECT EXISTS(SELECT 1 FROM {LEDGER} WHERE version=:version)"), {"version": VERSION}).scalar_one():
        check_ml_training_jobs(connection, schema)
        return False
    if inspect(connection).has_table(TABLE.name, schema=schema):
        raise MigrationError("Unrecorded training jobs table exists; review before applying 024")
    TABLE.create(connection)
    connection.execute(text("ALTER TABLE ml_training_jobs ENABLE ROW LEVEL SECURITY"))
    connection.execute(text("REVOKE ALL ON ml_training_jobs FROM PUBLIC"))
    for role in ("anon", "authenticated"):
        if connection.execute(text("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:role)"), {"role": role}).scalar_one():
            connection.execute(text(f'REVOKE ALL ON ml_training_jobs FROM "{role}"'))
    connection.execute(text(f"INSERT INTO {LEDGER}(version) VALUES (:version)"), {"version": VERSION})
    check_ml_training_jobs(connection, schema)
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
            (apply_ml_training_jobs if args.apply else check_ml_training_jobs)(connection, args.schema)
        print("Migration 024 verified.")
        return 0
    except MigrationError as error:
        print(f"Migration 024 stopped: {error}. No changes committed.")
    except Exception as error:  # noqa: BLE001 - Sanitize provider errors at the CLI boundary.
        print(f"Migration 024 stopped ({type(error).__name__}). No changes committed.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
