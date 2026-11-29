"""Read-only, private research exports. Only the explicit CSV allowlist leaves RAM."""
from __future__ import annotations

import csv
import hashlib
from io import StringIO
import json
import re
from datetime import date
from functools import lru_cache

import pandas as pd
from sqlalchemy.orm import Session, load_only, selectinload

from backend.ml.audit_real_401 import learner_hash
from backend.ml.build_hybrid_1901 import LABELS, TABLE_PATH, bracket, build_synthetic, load_real, score
from backend.ml.common import DATA, DOMAINS, FEATURES, TARGET
from backend.models import EccdQuestion, FamilyAccess, Parent, Student, StudentEccdEvaluation
from backend.models.eccd import TestingPeriod
from backend.schemas.ml import DatasetOptions, DatasetSummary, MLFeatures
from backend.utils.eccd_dates import get_official_testing_date
from backend.utils.eccd_scorer import scoring_data

COLUMNS = ["record_id", "learner_hash", *FEATURES, TARGET, "source"]
EDUCATIONS = {v.casefold(): v for v in ("Elementary", "High School", "Vocational", "College")}
HASH_PATTERN = re.compile(r"[0-9a-f]{64}")
FIXED_ID_PATTERN = re.compile(r"(student|synthetic)_([1-9][0-9]*)")
BASELINE_SHA256 = "382eca0a14355b090e6d54a0bb0a5dc0351dbb02c16d5b04d4cc1e4f736465db"
MAX_CSV_BYTES = 5 * 1024 * 1024
HISTORICAL_401_NOTICE = "The historical student archive and frozen 1,901-row baseline are unavailable on this server."


class DatasetUnavailable(ValueError):
    """Required private historical assets are absent or inconsistent."""


def demographic_features(student: Student, links: list) -> dict:
    # Free-text occupations have no reviewed model mapping.
    education = {}
    for link in sorted(links, key=lambda item: item.id):
        relation = (link.relationship_type or "").casefold()
        if relation in ("father", "mother"):
            education[f"{relation}_education_level"] = EDUCATIONS.get((link.parent.educational_attainment or "").strip().casefold())
    ordinal = re.fullmatch(r"([1-9][0-9]*)(?:st|nd|rd|th)?", (student.birth_order or "").strip(), re.IGNORECASE)
    birth_order = int(ordinal[1]) if ordinal and int(ordinal[1]) <= 31 else None
    siblings = student.num_of_siblings
    return {"gender": student.gender.value.upper() if student.gender else None,
            "handedness": student.handedness.value if student.handedness else None,
            "father_education_level": education.get("father_education_level"),
            "mother_education_level": education.get("mother_education_level"),
            "household_occupation_tier": None,
            "num_siblings": siblings if siblings is not None and 0 <= siblings <= 30 else None,
            "birth_order": birth_order}


def record_hash(identity: str, origin: str) -> str:
    return hashlib.sha256(f"ames:record:v1:{origin}:{identity}".encode()).hexdigest()


def encode_row(values: dict, identity: str, *, historical: bool = False) -> dict:
    features = MLFeatures.model_validate({key: None if pd.isna(values.get(key)) else values[key] for key in FEATURES}).model_dump()
    fixed = FIXED_ID_PATTERN.fullmatch(identity)
    fixed_valid = fixed is not None and (
        (fixed[1] == "student" and historical and values["source"] == "real" and int(fixed[2]) <= 401)
        or (fixed[1] == "synthetic" and values["source"] == "synthetic" and int(fixed[2]) <= 1500)
    )
    if (features["pre_total_scaled"] != sum(features[f"{prefix}_pre_scaled"] for prefix, _ in DOMAINS.values())
            or features["pre_delayed_domains_count"] != sum(features[f"{prefix}_pre_scaled"] <= 6 for prefix, _ in DOMAINS.values())
            or values[TARGET] not in LABELS or values["source"] not in ("real", "synthetic")
            or not (HASH_PATTERN.fullmatch(identity) or fixed_valid)):
        raise ValueError("Invalid encoded row (values withheld).")
    if not historical:
        table = scoring_data[bracket(features["age_months_pre"])]
        standard = table["standardScores"].get(str(features["pre_total_scaled"]))
        if (standard is None or standard["standardScore"] != features["pre_standard_score"]
                or any(features[f"{prefix}_pre_scaled"] not in table["domains"][code].values()
                       for code, (prefix, _) in DOMAINS.items())):
            raise ValueError("Invalid PRE norm scores (values withheld).")
    return {"record_id": record_hash(identity, "historical" if historical else values["source"]), "learner_hash": identity,
            **{key: features[key] for key in FEATURES}, TARGET: values[TARGET], "source": values["source"]}


def historical_records() -> list[dict]:
    """Use the private index when present; otherwise use the frozen baseline order."""
    try:
        if not (DATA / "real_401_identity_hashes.json").is_file():
            content = (DATA / "hybrid_1901_5class.csv").read_bytes()
            if hashlib.sha256(content).hexdigest() != BASELINE_SHA256:
                raise ValueError("Frozen baseline checksum mismatch")
            frame = pd.read_csv(StringIO(content.decode("utf-8")))
            if (len(frame) != 1901 or frame["source"].value_counts().to_dict() != {"synthetic": 1500, "real": 401}):
                raise ValueError("Unexpected frozen baseline composition")
            real = frame.loc[frame["source"] == "real"].to_dict("records")
            return [encode_row(row, f"student_{i}", historical=True) for i, row in enumerate(real, 1)]
        path = DATA / "real_401_paired.csv"
        frame = load_real(path, DATA / "real_401_audit.json")
        index = json.loads((DATA / "real_401_identity_hashes.json").read_text(encoding="utf-8"))
        hashes = index["learner_hashes"]
        if (index["csv_sha256"] != hashlib.sha256(path.read_bytes()).hexdigest()
                or len(hashes) != 401 or len(set(hashes)) != 401):
            raise ValueError("Invalid historical identity index")
        return [encode_row(row, identity, historical=True) for row, identity in zip(frame.to_dict("records"), hashes)]
    except (OSError, ValueError, KeyError, TypeError):
        raise DatasetUnavailable("Verified historical archive or frozen baseline unavailable or inconsistent; disable include_historical_401 or restore the verified assets.") from None


@lru_cache(maxsize=1)
def synthetic_records() -> tuple[dict, ...]:
    tables = json.loads(TABLE_PATH.read_text(encoding="utf-8"))
    rows = build_synthetic(tables).to_dict("records")
    return tuple(encode_row(row, f"synthetic_{i}") for i, row in enumerate(rows, 1))


def database_records(db: Session) -> tuple[list[dict], int]:
    """Require all 109 official positions, saved answers and teacher period dates."""
    questions = db.query(EccdQuestion).filter(EccdQuestion.domain_id.between(1, 7)).all()
    official = {}
    configured = True
    for domain_id, (code, (_, capacity)) in enumerate(DOMAINS.items(), 1):
        domain = [q for q in questions if q.domain_id == domain_id and 1 <= q.sequence_order <= capacity]
        configured &= {q.sequence_order for q in domain} == set(range(1, capacity + 1))
        official.update({q.question_id: code for q in domain})
    students = db.query(Student).options(
        load_only(Student.student_id, Student.first_name, Student.middle_name, Student.last_name,
                  Student.date_of_birth, Student.gender, Student.handedness, Student.num_of_siblings, Student.birth_order),
        selectinload(Student.parents).selectinload(FamilyAccess.parent).load_only(Parent.educational_attainment),
    ).order_by(Student.student_id).all()
    records = db.query(StudentEccdEvaluation).options(selectinload(StudentEccdEvaluation.home_review)).filter(
        StudentEccdEvaluation.testing_period.in_([TestingPeriod.PRE, TestingPeriod.POST]),
        StudentEccdEvaluation.question_id.in_(official),
    ).all()
    grouped: dict[int, dict[str, list]] = {}
    for record in records:
        review = record.home_review
        if (record.evaluator_role != "teacher" and record.teacher_evaluation_date is None
                and (review is None or review.status != "accepted" or review.answer != record.answer.value)):
            continue
        grouped.setdefault(record.student_id, {}).setdefault(record.testing_period, []).append(record)
    tables = json.loads(TABLE_PATH.read_text(encoding="utf-8"))
    rows, skipped = [], 0
    for student in students:
        periods = grouped.get(student.student_id, {})
        try:
            if not configured or not student.first_name or not student.last_name or student.date_of_birth is None:
                raise ValueError("Missing official inputs")
            scores, dates, ages = {}, {}, {}
            for period in (TestingPeriod.PRE, TestingPeriod.POST):
                marks = periods.get(period, [])
                if {r.question_id for r in marks} != set(official):
                    raise ValueError("Incomplete official assessment")
                tested = get_official_testing_date(marks, period)
                birth = student.date_of_birth
                if tested is None or tested > date.today() or tested <= birth:
                    raise ValueError("Invalid assessment date")
                months = (tested.year - birth.year) * 12 + tested.month - birth.month - (tested.day < birth.day)
                raw = dict.fromkeys(DOMAINS, 0)
                for record in marks:
                    if record.answer.value not in ("KAYA", "DI-KAYA"):
                        raise ValueError("Invalid saved answer")
                    raw[official[record.question_id]] += record.answer.value == "KAYA"
                scores[period] = score(raw, months, tables)
                dates[period], ages[period] = tested, months
            if dates[TestingPeriod.POST] <= dates[TestingPeriod.PRE]:
                raise ValueError("POST must follow PRE")
            pre, post = scores[TestingPeriod.PRE], scores[TestingPeriod.POST]
            links = [link for link in student.parents if link.status == "SYNCED"]
            values = {f"{prefix}_pre_scaled": pre["scaled"][code] for code, (prefix, _) in DOMAINS.items()}
            values.update(pre_total_scaled=pre["sum"], pre_standard_score=pre["standardScore"],
                          pre_delayed_domains_count=sum(v <= 6 for v in pre["scaled"].values()),
                          age_months_pre=ages[TestingPeriod.PRE], post_interpretation=post["interpretation"],
                          source="real", **demographic_features(student, links))
            name = f"{student.last_name}, {student.first_name} {student.middle_name or ''}"
            rows.append(encode_row(values, learner_hash(name)))
        except (ValueError, KeyError, TypeError):
            skipped += 1
    return rows, skipped


def read_base_csv(content: str) -> list[dict]:
    try:
        if len(content.encode("utf-8")) > MAX_CSV_BYTES:
            raise ValueError("CSV too large")
        reader = csv.DictReader(StringIO(content.lstrip("\ufeff")), strict=True)
        if reader.fieldnames is None or len(reader.fieldnames) != len(COLUMNS) or set(reader.fieldnames) != set(COLUMNS):
            raise ValueError("Unexpected columns")
        rows = []
        legacy_synthetic_ids = {
            hashlib.sha256(f"ames:synthetic:seed42:v1:{i}".encode()).hexdigest(): f"synthetic_{i + 1}"
            for i in range(1500)
        }
        for row in reader:
            if set(row) != set(COLUMNS) or any(value is None for value in row.values()):
                raise ValueError("Invalid row")
            historical = row["source"] == "real" and row["record_id"] == record_hash(row["learner_hash"], "historical")
            encoded = encode_row({key: None if value == "" else value for key, value in row.items()},
                                 row["learner_hash"], historical=historical)
            if encoded["record_id"] != row["record_id"]:
                raise ValueError("Invalid record hash")
            if row["source"] == "synthetic" and row["learner_hash"] in legacy_synthetic_ids:
                encoded = encode_row(encoded, legacy_synthetic_ids[row["learner_hash"]])
            rows.append(encoded)
        return rows
    except (ValueError, TypeError, KeyError, csv.Error):
        raise ValueError("Base CSV must be a valid encoder export with exactly the allowed columns, hashes, features, categories and sources; values withheld.") from None


def build_dataset(db: Session, options: DatasetOptions | None = None, base_csv: str | None = None) -> tuple[list[dict], DatasetSummary]:
    options = options or DatasetOptions()
    base = read_base_csv(base_csv) if base_csv is not None else []
    private_available = all((DATA / name).is_file() for name in (
        "real_401_paired.csv", "real_401_audit.json", "real_401_identity_hashes.json",
    ))
    historical_401_available = private_available or (
        not (DATA / "real_401_identity_hashes.json").is_file()
        and (DATA / "hybrid_1901_5class.csv").is_file()
    )
    include_historical = options.include_historical_401 and historical_401_available
    historical = historical_records() if include_historical else []
    with db.no_autoflush:
        current, incomplete = database_records(db)
    groups = [(row, "historical_real_count") for row in historical]
    groups += [(row, "new_db_real_count") for row in current]
    if options.include_synthetic_1500:
        groups += [(row, "synthetic_count") for row in synthetic_records()]
    replaced_historical = 0
    for row in base:
        key = ("synthetic_count" if row["source"] == "synthetic" else
               "historical_real_count" if row["record_id"] == record_hash(row["learner_hash"], "historical") else "new_db_real_count")
        if key == "synthetic_count" and not options.include_synthetic_1500:
            continue
        if key == "historical_real_count" and not include_historical:
            continue
        if key == "historical_real_count" and historical:
            # The complete fixed cohort replaces historical snapshots, including legacy hashes.
            replaced_historical += 1
            continue
        groups.append((row, key))
    counts = {label: dict(new_db_real_count=0, historical_real_count=0, synthetic_count=0, real_count=0, total_rows=0) for label in LABELS}
    totals = dict(new_db_real_count=0, historical_real_count=0, synthetic_count=0)
    unique, duplicates = {}, replaced_historical
    for row, key in groups:
        identity = row["learner_hash"]
        if identity in unique:
            if unique[identity]["source"] != row["source"]:
                raise ValueError("Base CSV has conflicting learner sources (values withheld).")
            duplicates += 1
            continue
        unique[identity] = row
        totals[key] += 1
        category = counts[row[TARGET]]
        category[key] += 1
        category["total_rows"] += 1
        category["real_count"] += row["source"] == "real"
    missing = [label for label in LABELS if counts[label]["total_rows"] == 0]
    summary = DatasetSummary(**totals, total_rows=len(unique), skipped_incomplete_count=incomplete,
                             skipped_duplicate_count=duplicates, category_counts=counts,
                             missing_categories=missing, single_class_warning=len(missing) > 3,
                             historical_401_available=historical_401_available,
                             historical_401_notice=None if historical_401_available else HISTORICAL_401_NOTICE)
    return list(unique.values()), summary


def dataset_csv(rows: list[dict]) -> str:
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()
