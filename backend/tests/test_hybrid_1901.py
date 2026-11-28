"""Direct-table checks for the isolated five-category research builder."""
import hashlib
import json

import pandas as pd
import pytest

from backend.ml.build_hybrid_1901 import (
    LABELS, TABLE_PATH, age_months, bracket, build_synthetic, load_real, score,
)
from backend.ml.common import DOMAINS, FEATURES


@pytest.mark.parametrize("text,months,expected", [
    ("3.1", 37, "AGE 3.1 - 4.0"), ("4.0", 48, "AGE 3.1 - 4.0"),
    ("4.1", 49, "AGE 4.1 - 5.0"), ("5.0", 60, "AGE 4.1 - 5.0"),
    ("5.1", 61, "AGE 5.1 - 5.11"), ("5.10", 70, "AGE 5.1 - 5.11"),
    ("5.11", 71, "AGE 5.1 - 5.11"),
])
def test_age_boundaries(text, months, expected):
    assert age_months(text) == months
    assert bracket(months) == expected


@pytest.mark.parametrize("text", ["5.12", "5", "5.100", "-1.2"])
def test_invalid_age(text):
    with pytest.raises(ValueError):
        age_months(text)


def test_all_generated_rows_follow_tables_and_ceilings():
    tables = json.loads(TABLE_PATH.read_text())
    frame = build_synthetic(tables)
    pd.testing.assert_frame_equal(frame, build_synthetic(tables))
    assert len(frame) == 1500
    assert frame.post_interpretation.value_counts().to_dict() == dict.fromkeys(LABELS, 300)
    assert set(FEATURES) <= set(frame.columns)
    assert frame.source.eq("synthetic").all() and frame.is_synthetic.all()
    assert not {"student_id", "name", "lrn", "birth_date"} & set(frame.columns)
    for row in frame.to_dict("records"):
        assert 3 <= row["age_months_post"] - row["age_months_pre"] <= 8
        for period in ("pre", "post"):
            months = row[f"age_months_{period}"]
            assert age_months(row[f"{period}_age_text"]) == months
            raw = {c: row[f"{p}_{period}_raw"] for c, (p, _) in DOMAINS.items()}
            actual = score(raw, months, tables)
            assert row[f"{period}_age_bracket"] == bracket(months)
            assert row[f"{period}_standard_score"] == actual["standardScore"]
            assert row[f"{period}_interpretation"] == actual["interpretation"]
            assert row[f"{period}_total_scaled"] == actual["sum"]
            for code, (prefix, _) in DOMAINS.items():
                assert row[f"{prefix}_{period}_scaled"] == actual["scaled"][code]
        for prefix, _ in DOMAINS.values():
            assert row[f"{prefix}_post_raw"] >= row[f"{prefix}_pre_raw"]
        total, std, label = (row[k] for k in ("post_total_scaled", "post_standard_score", "post_interpretation"))
        index = LABELS.index(label)
        lower, upper = [(0, 51), (52, 58), (59, 85), (86, 92), (93, 98)][index]
        assert lower <= total <= upper
        assert LABELS[next((i for i, upper in enumerate([69, 79, 119, 129]) if std <= upper), 4)] == label
        if label == "Highly Advance":
            assert row["age_months_post"] <= 48
        if label == "Slight Advance":
            assert row["age_months_post"] <= 60


def test_real_adapter_preserves_observations(tmp_path):
    # Schema/checksum contract can be checked without private school records.
    raw = {"sex": ["BABAE"] * 401, "pr_age_months": [70] * 401,
           "pr_is_5plus": [1] * 401, "pr_sum": [70] * 401,
           "pr_std": [100] * 401, "po_std": [100] * 401}
    for period in ("pr", "po"):
        raw.update({f"{period}_{p}_scaled": [10] * 401 for p, _ in DOMAINS.values()})
    path = tmp_path / "paired.csv"
    pd.DataFrame(raw).to_csv(path, index=False)
    audit = tmp_path / "audit.json"
    audit.write_text(json.dumps({"paired_count": 401, "csv_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}))
    frame = load_real(path, audit)
    assert frame.post_interpretation.eq("Average").all()
    assert frame.pre_standard_score.eq(100).all()
    assert frame.source.eq("real").all() and not frame.is_synthetic.any()
    assert frame.handedness.isna().all()
    with path.open("a") as stream:
        stream.write("\n")
    with pytest.raises(ValueError, match="verified"):
        load_real(path, audit)
