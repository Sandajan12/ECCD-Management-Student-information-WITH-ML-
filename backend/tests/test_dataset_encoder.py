"""Read-only dataset contracts using disposable SQLite and invented learners only."""
import csv
from datetime import date, datetime, timezone
import hashlib
from io import StringIO
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pandas as pd
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.config.database import get_db
from backend.ml import dataset_encoder as encoder
from backend.ml.audit_real_401 import learner_hash
from backend.ml.build_hybrid_1901 import LABELS, TABLE_PATH, build_synthetic
from backend.ml.common import DOMAINS, FEATURES
from backend.models import Base, EccdDomain, EccdQuestion, Student, StudentEccdEvaluation, User
from backend.models.eccd import EccdAnswer, TestingPeriod as Period
from backend.models.home_observation import ParentHomeObservation
from backend.models.user import UserRole
from backend.routes.ml import router
from backend.schemas.ml import DatasetOptions
from backend.utils.deps import get_current_user
from backend.utils.http_middleware import RequestLimitsMiddleware
from backend.utils.rate_limits import limits
from backend.utils.uploads import JSON_LIMIT


@pytest.fixture(scope="module")
def synthetic():
    return build_synthetic(json.loads(TABLE_PATH.read_text()))


def add_months(value, months):
    total = value.year * 12 + value.month - 1 + int(months)
    return date(total // 12, total % 12 + 1, value.day)


@pytest.fixture
def cohort(tmp_path, monkeypatch, synthetic):
    # Historical fixture exercises the real checksum/schema adapter, never private data.
    raw = {"sex": ["BABAE"] * 401, "pr_age_months": [70] * 401, "pr_is_5plus": [1] * 401,
           "pr_sum": [70] * 401, "pr_std": [100] * 401, "po_std": [100] * 401}
    for period in ("pr", "po"):
        raw.update({f"{period}_{prefix}_scaled": [10] * 401 for prefix, _ in DOMAINS.values()})
    path = tmp_path / "real_401_paired.csv"
    pd.DataFrame(raw).to_csv(path, index=False)
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    (tmp_path / "real_401_audit.json").write_text(json.dumps({"paired_count": 401, "csv_sha256": checksum}))
    hashes = [learner_hash(f"Fixture{index}, Historical") for index in range(401)]
    hashes[0] = learner_hash("Overlap, Learner")
    (tmp_path / "real_401_identity_hashes.json").write_text(json.dumps({"csv_sha256": checksum, "learner_hashes": hashes}))
    monkeypatch.setattr(encoder, "DATA", tmp_path)
    monkeypatch.setattr(encoder, "build_synthetic", lambda tables: synthetic)
    encoder.synthetic_records.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        questions = []
        for domain_id, (code, (_, capacity)) in enumerate(DOMAINS.items(), 1):
            db.add(EccdDomain(domain_id=domain_id, domain_name=code))
            for sequence in range(1, capacity + 1):
                q = EccdQuestion(question_id=len(questions) + 1, domain_id=domain_id,
                                 sequence_order=sequence, question_text=f"Fixture skill {sequence}")
                questions.append(q)
                db.add(q)
        db.flush()
        for student_id in range(1, 11):
            label = LABELS[(student_id - 1) % 5]
            profile = synthetic[synthetic.post_interpretation == label].iloc[0].to_dict()
            pre_date = date(2025, 1, 15)
            student = Student(student_id=student_id, first_name=f"Fixture{student_id}", last_name="Invented",
                              gender="Female", date_of_birth=add_months(pre_date, -profile["age_months_pre"]))
            if student_id == 7:
                student.first_name, student.last_name = "Learner", "Overlap"
            if student_id == 8:
                student.first_name = "Fixture1"  # Same learner in another DB record.
            if student_id == 10:
                student.date_of_birth = date(1970, 1, 1)
            db.add(student)
            for period in ("pre", "post"):
                if student_id == 6 and period == "post":
                    continue
                tested = add_months(pre_date, profile[f"age_months_{period}"] - profile["age_months_pre"])
                for question in questions:
                    if student_id == 9 and period == "post" and question.question_id == len(questions):
                        continue
                    prefix = list(DOMAINS.values())[question.domain_id - 1][0]
                    answer = EccdAnswer.KAYA if question.sequence_order <= profile[f"{prefix}_{period}_raw"] else EccdAnswer.DI_KAYA
                    db.add(StudentEccdEvaluation(student_id=student_id, question_id=question.question_id,
                                                testing_period=Period(period.upper()), answer=answer,
                                                evaluation_date=tested, teacher_evaluation_date=tested, evaluator_role="teacher"))
        db.commit()
        yield db, tmp_path
    encoder.synthetic_records.cache_clear()
    engine.dispose()


@pytest.mark.parametrize("historical,synthetic_enabled,expected,new_count,duplicate_count", [
    (True, True, 1906, 5, 2), (True, False, 406, 5, 2),
    (False, True, 1506, 6, 1), (False, False, 6, 6, 1),
])
def test_flags_counts_categories_privacy_and_read_only(cohort, historical, synthetic_enabled, expected, new_count, duplicate_count):
    db, _ = cohort
    statements = []
    def check_statement(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement.split()[0].upper())
    event.listen(db.bind, "before_cursor_execute", check_statement)
    try:
        rows, summary = encoder.build_dataset(db, DatasetOptions(include_historical_401=historical, include_synthetic_1500=synthetic_enabled))
    finally:
        event.remove(db.bind, "before_cursor_execute", check_statement)
    assert set(statements) == {"SELECT"}
    assert summary.total_rows == expected == len(rows)
    assert summary.new_db_real_count == new_count
    assert summary.historical_401_available is True
    assert summary.historical_401_notice is None
    assert summary.historical_real_count == (401 if historical else 0)
    assert summary.synthetic_count == (1500 if synthetic_enabled else 0)
    assert summary.skipped_incomplete_count == 3
    assert summary.skipped_duplicate_count == duplicate_count
    assert len({row["learner_hash"] for row in rows}) == expected
    assert set(rows[0]) == set(encoder.COLUMNS)
    assert len(FEATURES) == 18
    assert not {"student_id", "first_name", "last_name", "lrn", "date_of_birth", "parent_name"} & set(rows[0])
    exported = encoder.dataset_csv(rows)
    assert "Invented" not in exported and "Overlap" not in exported and "1970-01-01" not in exported
    for label in LABELS:
        category = summary.category_counts[label]
        assert category.synthetic_count == (300 if synthetic_enabled else 0)
        assert category.historical_real_count == (401 if historical and label == "Average" else 0)
        assert category.new_db_real_count == (2 if not historical and label == "Slight Delay" else 1)
        assert category.total_rows == sum(row["post_interpretation"] == label for row in rows)
        assert category.real_count == category.new_db_real_count + category.historical_real_count
    assert summary.missing_categories == [] and not summary.single_class_warning


def test_base_export_idempotent_and_switches_honor_source_selection(cohort):
    db, _ = cohort
    rows, first = encoder.build_dataset(db)
    content = encoder.dataset_csv(rows)
    updated, second = encoder.build_dataset(db, base_csv=content)
    assert updated == rows
    assert second.total_rows == first.total_rows
    assert second.skipped_duplicate_count == first.skipped_duplicate_count + len(rows)
    db_only, summary = encoder.build_dataset(db, DatasetOptions(include_historical_401=False, include_synthetic_1500=False), content)
    assert len(db_only) == summary.total_rows == 6
    assert summary.historical_real_count == summary.synthetic_count == 0
    assert all(row["source"] == "real" for row in db_only)


def test_pending_unconfirmed_and_incomplete_domains_do_not_become_targets(cohort):
    db, _ = cohort
    mark = db.query(StudentEccdEvaluation).filter_by(student_id=1, testing_period=Period.POST).first()
    mark.evaluator_role, mark.teacher_evaluation_date = "parent", None
    db.add(ParentHomeObservation(student_id=1, question_id=mark.question_id, testing_period="POST",
                                 answer=mark.answer.value, submitted_at=datetime.now(timezone.utc),
                                 status="pending", evaluation_id=mark.evaluation_id))
    # Remove every POST mark in one domain for the duplicate record as well.
    question_ids = [q.question_id for q in db.query(EccdQuestion).filter_by(domain_id=7)]
    db.query(StudentEccdEvaluation).filter(StudentEccdEvaluation.student_id == 8,
        StudentEccdEvaluation.testing_period == Period.POST, StudentEccdEvaluation.question_id.in_(question_ids)).delete(synchronize_session=False)
    db.commit()
    rows, summary = encoder.build_dataset(db, DatasetOptions(include_historical_401=False, include_synthetic_1500=False))
    assert len(rows) == 5 and summary.skipped_incomplete_count == 5
    assert learner_hash("Invented, Fixture1") not in {row["learner_hash"] for row in rows}
    mark.home_review.status = "accepted"
    db.commit()
    assert encoder.build_dataset(db, DatasetOptions(include_historical_401=False, include_synthetic_1500=False))[1].total_rows == 6


def test_missing_categories_and_average_only_warning(cohort):
    db, _ = cohort
    keep = {3}  # The only complete DB learner left has Average POST.
    db.query(StudentEccdEvaluation).filter(~StudentEccdEvaluation.student_id.in_(keep)).delete(synchronize_session=False)
    db.commit()
    _, summary = encoder.build_dataset(db, DatasetOptions(include_synthetic_1500=False))
    assert summary.total_rows == 402
    assert summary.category_counts["Average"].total_rows == 402
    assert summary.single_class_warning and summary.missing_categories == [label for label in LABELS if label != "Average"]
    db.query(StudentEccdEvaluation).delete(synchronize_session=False)
    db.commit()
    _, empty = encoder.build_dataset(db, DatasetOptions(include_historical_401=False, include_synthetic_1500=False))
    assert empty.total_rows == 0 and empty.single_class_warning and empty.missing_categories == LABELS


def test_historical_index_failure_is_closed_and_optional(cohort):
    db, path = cohort
    index = path / "real_401_identity_hashes.json"
    data = json.loads(index.read_text())
    data["csv_sha256"] = "0" * 64
    index.write_text(json.dumps(data))
    with pytest.raises(encoder.DatasetUnavailable):
        encoder.build_dataset(db)
    index.unlink()
    _, summary = encoder.build_dataset(db)
    assert summary.total_rows == 1506 and summary.historical_real_count == 0
    assert summary.historical_401_available is False
    assert summary.historical_401_notice == encoder.HISTORICAL_401_NOTICE
    assert encoder.build_dataset(db, DatasetOptions(include_historical_401=False))[1] == summary


@pytest.fixture
def client(cohort, monkeypatch):
    monkeypatch.setattr(limits, "hit", lambda *args: 0)
    db, _ = cohort
    app = FastAPI()
    app.add_middleware(RequestLimitsMiddleware)
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as client:
        yield client, app, db


def test_endpoints_require_staff_and_match_download_summary(client):
    client, app, db = client
    preview = "/api/ml/dataset/preview?include_historical_401=false&include_synthetic_1500=false"
    export = "/api/ml/dataset/export-updated"
    assert client.get(preview).status_code in (401, 403)
    assert client.post(export).status_code in (401, 403)
    for role in (UserRole.USER, UserRole.ADMIN, UserRole.SUPER_ADMIN):
        app.dependency_overrides[get_current_user] = lambda: User(user_id=1, role=role)
        response = client.get(preview)
        if role == UserRole.USER:
            assert response.status_code == 403
            assert client.post(export).status_code == 403
            continue
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        downloaded = client.post(export, data={"include_historical_401": "false", "include_synthetic_1500": "false"})
        assert downloaded.status_code == 200, downloaded.text
        result = downloaded.json()
        assert result["summary"] == response.json()
        assert result["filename"] == "ames_eccd_training_dataset.csv"
        assert len(list(csv.DictReader(StringIO(result["csv_content"])))) == 6
        json_export = client.post(export, json={"include_historical_401": False, "include_synthetic_1500": False})
        assert json_export.status_code == 200 and json_export.json()["summary"] == response.json()
        merged = client.post(export, data={"include_historical_401": "false", "include_synthetic_1500": "false"},
                             files={"base_csv": ("previous.csv", result["csv_content"], "text/csv")})
        assert merged.status_code == 200 and merged.json()["summary"]["total_rows"] == 6
    bad = client.post(export, files={"base_csv": ("unsafe.csv", "first_name,lrn\nSENSITIVE,PRIVATE", "text/csv")})
    assert bad.status_code == 422 and "SENSITIVE" not in bad.text
    assert client.get("/api/ml/dataset/preview?include_historical_401=invalid").status_code == 422
    assert client.post(export, data={"include_historical_401": "invalid"}).status_code == 422
    assert client.post(export, json={"include_historical_401": "invalid"}).status_code == 422


@pytest.mark.parametrize("missing", ["real_401_paired.csv", "real_401_audit.json", "real_401_identity_hashes.json", "all"])
def test_offline_archive_preview_and_exports_keep_db_and_synthetic_rows(client, missing):
    session, app, db = client
    previous_rows, _ = encoder.build_dataset(db)
    previous_csv = encoder.dataset_csv(previous_rows)
    for name in ("real_401_paired.csv", "real_401_audit.json", "real_401_identity_hashes.json"):
        if missing in (name, "all"):
            (encoder.DATA / name).unlink()
    notice = encoder.HISTORICAL_401_NOTICE
    for role in (UserRole.ADMIN, UserRole.SUPER_ADMIN):
        app.dependency_overrides[get_current_user] = lambda: User(user_id=1, role=role)
        for historical in (True, False):
            preview = session.get("/api/ml/dataset/preview", params={"include_historical_401": historical})
            assert preview.status_code == 200, preview.text
            assert preview.headers["cache-control"] == "no-store"
            summary = preview.json()
            assert summary["historical_401_available"] is False
            assert summary["historical_401_notice"] == notice
            assert summary["historical_real_count"] == 0
            assert summary["new_db_real_count"] == 6
            assert summary["synthetic_count"] == 1500
            assert summary["total_rows"] == 1506
            assert not summary["missing_categories"] and not summary["single_class_warning"]
            assert len(summary["category_counts"]) == 5
            assert all(counts["historical_real_count"] == 0 and counts["synthetic_count"] == 300
                       for counts in summary["category_counts"].values())
            assert str(encoder.DATA) not in preview.text
        for request in ({}, {"json": {}}, {"data": {"include_historical_401": "true"},
                        "files": {"base_csv": ("previous.csv", previous_csv, "text/csv")}}):
            exported = session.post("/api/ml/dataset/export-updated", **request)
            assert exported.status_code == 200, exported.text
            assert exported.headers["cache-control"] == "no-store"
            result = exported.json()
            assert result["summary"]["historical_401_available"] is False
            assert result["summary"]["historical_401_notice"] == notice
            assert result["summary"]["historical_real_count"] == 0
            assert result["summary"]["total_rows"] == 1506
            assert len(list(csv.DictReader(StringIO(result["csv_content"])))) == 1506
            assert all(row["record_id"] != encoder.record_hash(row["learner_hash"], "historical")
                       for row in csv.DictReader(StringIO(result["csv_content"])))
    db_only = session.post("/api/ml/dataset/export-updated", json={"include_synthetic_1500": False})
    assert db_only.status_code == 200 and db_only.json()["summary"]["total_rows"] == 6


def test_present_but_corrupt_archive_still_returns_503(client):
    session, app, _ = client
    app.dependency_overrides[get_current_user] = lambda: User(user_id=1, role=UserRole.SUPER_ADMIN)
    index = encoder.DATA / "real_401_identity_hashes.json"
    index.write_text("{}")
    for response in (session.get("/api/ml/dataset/preview"), session.post("/api/ml/dataset/export-updated")):
        assert response.status_code == 503
        assert str(encoder.DATA) not in response.text


def test_base_csv_over_json_limit_passes_middleware(client):
    session, app, db = client
    app.dependency_overrides[get_current_user] = lambda: User(user_id=1, role=UserRole.SUPER_ADMIN)
    rows, summary = encoder.build_dataset(db)
    content = encoder.dataset_csv(rows)
    assert JSON_LIMIT < len(content.encode("utf-8")) < encoder.MAX_CSV_BYTES
    response = session.post("/api/ml/dataset/export-updated",
                            files={"base_csv": ("previous.csv", content, "text/csv")})
    assert response.status_code == 200, response.text
    assert response.json()["summary"]["total_rows"] == summary.total_rows
    assert response.json()["csv_content"] == content


def test_export_keeps_csv_file_limit(client):
    session, app, _ = client
    app.dependency_overrides[get_current_user] = lambda: User(user_id=1, role=UserRole.SUPER_ADMIN)
    response = session.post("/api/ml/dataset/export-updated",
                            files={"base_csv": ("large.csv", b"x" * (encoder.MAX_CSV_BYTES + 1), "text/csv")})
    assert response.status_code == 413
    assert response.json()["detail"] == "Base CSV exceeds the 5 MiB limit."


def test_supplementary_questions_and_domains_never_block_or_enter_x(cohort):
    db, _ = cohort
    before, _ = encoder.build_dataset(db, DatasetOptions(include_historical_401=False, include_synthetic_1500=False))
    db.add(EccdDomain(domain_id=8, domain_name="Supplementary"))
    db.add_all([EccdQuestion(question_id=110, domain_id=1, sequence_order=14, question_text="Extra official-domain item"),
                EccdQuestion(question_id=111, domain_id=8, sequence_order=1, question_text="Custom domain item")])
    db.commit()
    after, _ = encoder.build_dataset(db, DatasetOptions(include_historical_401=False, include_synthetic_1500=False))
    assert before == after


@pytest.mark.parametrize("failure", ["no_date", "reversed_dates", "pre_age_too_young", "post_age_too_old", "missing_question"])
def test_invalid_official_profiles_are_skipped(cohort, failure):
    db, _ = cohort
    if failure == "missing_question":
        db.query(StudentEccdEvaluation).filter_by(question_id=109).delete(synchronize_session=False)
        db.query(EccdQuestion).filter_by(question_id=109).delete(synchronize_session=False)
    elif failure == "pre_age_too_young":
        db.get(Student, 2).date_of_birth = date(2023, 1, 15)
    elif failure == "post_age_too_old":
        db.query(StudentEccdEvaluation).filter_by(student_id=2, testing_period=Period.POST).update(
            {"teacher_evaluation_date": add_months(db.get(Student, 2).date_of_birth, 72)})
    else:
        db.query(StudentEccdEvaluation).filter_by(student_id=2, testing_period=Period.POST).update(
            {"teacher_evaluation_date": None if failure == "no_date" else date(2024, 1, 15)})
    db.commit()
    rows, summary = encoder.build_dataset(db, DatasetOptions(include_historical_401=False, include_synthetic_1500=False))
    assert learner_hash("Invented, Fixture2") not in {row["learner_hash"] for row in rows}
    assert summary.total_rows == (0 if failure == "missing_question" else 5)


def test_base_retains_previously_encoded_learners_and_rejects_extra_pii_columns(cohort):
    db, _ = cohort
    rows, _ = encoder.build_dataset(db, DatasetOptions(include_historical_401=False, include_synthetic_1500=False))
    saved = encoder.dataset_csv(rows)
    (encoder.DATA / "real_401_identity_hashes.json").unlink()
    db.query(StudentEccdEvaluation).delete(synchronize_session=False)
    db.commit()
    retained, summary = encoder.build_dataset(db, DatasetOptions(include_historical_401=False, include_synthetic_1500=False), saved)
    assert retained == rows and summary.total_rows == len(rows)
    assert summary.skipped_incomplete_count == 10
    with pytest.raises(ValueError):
        encoder.build_dataset(db, base_csv=saved.replace("record_id,", "student_name,record_id,", 1))


@pytest.mark.parametrize("field,value", [("gender", "=FORMULA"), ("post_interpretation", "unsupported"),
                                         ("pre_total_scaled", "999"), ("record_id", "bad"),
                                         ("age_months_pre", "95"), ("pre_standard_score", "199")])
def test_base_rejects_invalid_values_without_echoing_them(cohort, field, value):
    db, _ = cohort
    rows, _ = encoder.build_dataset(db, DatasetOptions(include_historical_401=False, include_synthetic_1500=False))
    row = {**rows[0], field: value}
    with pytest.raises(ValueError, match="values withheld"):
        encoder.build_dataset(db, base_csv=encoder.dataset_csv([row]))


@pytest.fixture
def frozen_baseline(cohort, monkeypatch, synthetic):
    db, path = cohort
    historical = encoder.historical_records()
    content = pd.DataFrame([*synthetic.to_dict("records"), *historical]).to_csv(index=False)
    baseline = path / "hybrid_1901_5class.csv"
    baseline.write_text(content, encoding="utf-8")
    monkeypatch.setattr(encoder, "BASELINE_SHA256", hashlib.sha256(baseline.read_bytes()).hexdigest())
    for name in ("real_401_paired.csv", "real_401_identity_hashes.json", "real_401_audit.json"):
        (path / name).unlink()
    return db, baseline


@pytest.mark.parametrize("historical,synthetic_enabled,total", [
    (True, True, 1907), (True, False, 407), (False, True, 1506), (False, False, 6),
])
def test_frozen_baseline_flags_ids_and_database_only_deduplication(frozen_baseline, historical, synthetic_enabled, total):
    db, _ = frozen_baseline
    options = DatasetOptions(include_historical_401=historical, include_synthetic_1500=synthetic_enabled)
    rows, summary = encoder.build_dataset(db, options)
    assert summary.historical_401_available is True and summary.historical_401_notice is None
    assert summary.historical_real_count == (401 if historical else 0)
    assert summary.synthetic_count == (1500 if synthetic_enabled else 0)
    assert summary.new_db_real_count == 6  # No name comparison with the frozen cohort.
    assert summary.skipped_duplicate_count == 1
    assert len(rows) == summary.total_rows == total
    if historical:
        assert [row["learner_hash"] for row in rows[:401]] == [f"student_{i}" for i in range(1, 402)]
    if synthetic_enabled:
        assert [row["learner_hash"] for row in rows if row["source"] == "synthetic"] == [
            f"synthetic_{i}" for i in range(1, 1501)
        ]
    updated, merged = encoder.build_dataset(db, options, encoder.dataset_csv(rows))
    assert updated == rows and merged.total_rows == total
    assert merged.skipped_duplicate_count == summary.skipped_duplicate_count + total


def test_frozen_baseline_preview_export_and_retraining_input(client, frozen_baseline):
    from backend.ml.retraining import training_frame

    session, app, _ = client
    db, _ = frozen_baseline
    db.query(StudentEccdEvaluation).delete(synchronize_session=False)
    db.commit()
    app.dependency_overrides[get_current_user] = lambda: User(user_id=1, role=UserRole.SUPER_ADMIN)
    preview = session.get("/api/ml/dataset/preview")
    exported = session.post("/api/ml/dataset/export-updated", json={})
    assert preview.status_code == exported.status_code == 200
    result = exported.json()
    assert result["summary"] == preview.json()
    assert result["summary"]["historical_401_available"] is True
    assert result["summary"]["historical_real_count"] == 401
    assert result["summary"]["total_rows"] == 1901
    frame = training_frame(result["csv_content"], include_synthetic_anchor=True)
    assert len(frame) == 1901
    assert frame["source"].value_counts().to_dict() == {"synthetic": 1500, "real": 401}


def test_frozen_baseline_replaces_legacy_historical_base_exports(cohort, frozen_baseline):
    db, _ = cohort
    # A previous authorized export can still contain the old name-derived hashes.
    legacy = encoder.encode_row(encoder.historical_records()[0], learner_hash("Historical, Invented"), historical=True)
    rows, summary = encoder.build_dataset(db, base_csv=encoder.dataset_csv([legacy]))
    assert summary.historical_real_count == 401 and len(rows) == 1907
    assert legacy["learner_hash"] not in {row["learner_hash"] for row in rows}


def test_legacy_synthetic_ids_merge_without_duplicating_anchor(cohort):
    db, _ = cohort
    current = encoder.synthetic_records()[0]
    legacy = encoder.encode_row(current, hashlib.sha256(b"ames:synthetic:seed42:v1:0").hexdigest())
    rows, summary = encoder.build_dataset(db, base_csv=encoder.dataset_csv([legacy]))
    assert summary.synthetic_count == 1500
    assert sum(row["learner_hash"] == "synthetic_1" for row in rows) == 1


def test_corrupt_frozen_baseline_returns_503_and_can_be_deselected(client, frozen_baseline):
    session, app, _ = client
    _, baseline = frozen_baseline
    baseline.write_bytes(baseline.read_bytes() + b"\n")
    app.dependency_overrides[get_current_user] = lambda: User(user_id=1, role=UserRole.SUPER_ADMIN)
    for response in (session.get("/api/ml/dataset/preview"), session.post("/api/ml/dataset/export-updated")):
        assert response.status_code == 503
        assert str(baseline) not in response.text
    response = session.post("/api/ml/dataset/export-updated", json={"include_historical_401": False})
    assert response.status_code == 200 and response.json()["summary"]["total_rows"] == 1506


@pytest.mark.parametrize("identity,source,historical", [
    ("student_0", "real", True), ("student_402", "real", True),
    ("student_1", "real", False), ("student_1", "synthetic", False),
    ("synthetic_0", "synthetic", False), ("synthetic_1501", "synthetic", False),
    ("synthetic_1", "real", True), ("student_01", "real", True),
])
def test_fixed_ids_are_bounded_and_source_specific(synthetic, identity, source, historical):
    row = {**synthetic.iloc[0].to_dict(), "source": source}
    with pytest.raises(ValueError, match="values withheld"):
        encoder.encode_row(row, identity, historical=historical)


def test_committed_baseline_matches_original_training_checksum():
    baseline = Path(__file__).resolve().parents[1] / "ml/data/hybrid_1901_5class.csv"
    assert hashlib.sha256(baseline.read_bytes()).hexdigest() == encoder.BASELINE_SHA256
    frame = pd.read_csv(baseline)
    assert len(frame) == 1901
    assert frame["source"].value_counts().to_dict() == {"synthetic": 1500, "real": 401}
    assert not {"record_id", "learner_hash", "student_id", "first_name", "last_name", "lrn", "date_of_birth"} & set(frame)


def test_actual_frozen_baseline_preserves_all_401_observations_without_sidecar(cohort):
    db, path = cohort
    original = Path(__file__).resolve().parents[1] / "ml/data/hybrid_1901_5class.csv"
    (path / "hybrid_1901_5class.csv").write_bytes(original.read_bytes())
    (path / "real_401_identity_hashes.json").unlink()
    rows, summary = encoder.build_dataset(db)
    assert summary.historical_401_available is True and summary.historical_real_count == 401
    assert summary.total_rows == 1907 and summary.skipped_duplicate_count == 1
    baseline = pd.read_csv(original)
    expected = baseline.loc[baseline["source"] == "real", FEATURES].reset_index(drop=True)
    observed = pd.DataFrame(rows[:401])[FEATURES]
    pd.testing.assert_frame_equal(observed.fillna("missing"), expected.fillna("missing"), check_dtype=False)
