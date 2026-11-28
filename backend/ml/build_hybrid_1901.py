"""Offline five-category dataset; never replaces the deployed classifier/artifacts.

Run: uv run --no-project --python .venv312 python -m backend.ml.build_hybrid_1901
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd

from backend.ml.common import DATA, DOMAINS, FEATURES, SEED

TABLE_PATH = Path(__file__).resolve().parents[1] / "eccd_scoring_data.json"
LABELS = ["Delay", "Slight Delay", "Average", "Slight Advance", "Highly Advance"]


def age_months(value: str) -> int:
    """Years.months is text, never a decimal fraction of a year."""
    match = re.fullmatch(r"(\d+)\.(\d{1,2})", value)
    if not match or int(match[2]) > 11:
        raise ValueError("Expected years.months with month component 0..11")
    return int(match[1]) * 12 + int(match[2])


def bracket(months: int) -> str:
    if 37 <= months <= 48:
        return "AGE 3.1 - 4.0"
    if 49 <= months <= 60:
        return "AGE 4.1 - 5.0"
    if 61 <= months <= 71:
        return "AGE 5.1 - 5.11"
    raise ValueError("Synthetic age outside published 37..71 month norms")


def score(raw: dict[str, int], months: int, tables: dict) -> dict:
    table = tables[bracket(months)]
    if set(raw) != set(DOMAINS):
        raise ValueError("Expected seven official domains")
    scaled = {}
    for code, (_, capacity) in DOMAINS.items():
        value = raw[code]
        if not isinstance(value, int) or not 0 <= value <= capacity:
            raise ValueError("Invalid raw domain score")
        scaled[code] = table["domains"][code][str(value)]
    total = sum(scaled.values())
    return {"scaled": scaled, "sum": total, **table["standardScores"][str(total)]}


def add_period(row: dict, period: str, raw: dict, months: int, tables: dict) -> None:
    result = score(raw, months, tables)
    row[f"age_months_{period}"] = months
    row[f"{period}_age_text"] = f"{months // 12}.{months % 12}"
    row[f"{period}_age_bracket"] = bracket(months)
    for code, (prefix, _) in DOMAINS.items():
        row[f"{prefix}_{period}_raw"] = raw[code]
        row[f"{prefix}_{period}_scaled"] = result["scaled"][code]
    row[f"{period}_total_scaled"] = result["sum"]
    row[f"{period}_standard_score"] = result["standardScore"]
    row[f"{period}_interpretation"] = result["interpretation"]
    if period == "pre":
        row["pre_delayed_domains_count"] = sum(v <= 6 for v in result["scaled"].values())


def build_synthetic(tables: dict, per_class: int = 300) -> pd.DataFrame:
    """Independent correlated raw profiles with nonnegative raw-count growth.

    These are illustrative trajectories, not estimated school/household effects.
    Quotas are applied only after scoring. No real records anchor generation.
    """
    if per_class < 1:
        raise ValueError("per_class must be positive")
    rng = np.random.default_rng(SEED)
    counts = dict.fromkeys(LABELS, 0)
    records = []
    sizes = np.array([size for _, size in DOMAINS.values()])
    for _ in range(500_000):
        pre_age = int(rng.integers(37, 66))
        post_age = pre_age + int(rng.integers(3, min(8, 71 - pre_age) + 1))
        readiness = rng.uniform(0, 1)
        fractions = np.clip(readiness + rng.normal(0, .09, 7), 0, 1)
        pre = np.rint(fractions * sizes).astype(int)
        growth = np.clip(rng.uniform(0, .4) + rng.normal(0, .035, 7), 0, .45)
        post = np.rint(pre + growth * (sizes - pre)).astype(int)
        row = dict.fromkeys(FEATURES, None)
        row.update(source="synthetic", is_synthetic=True,
                   gender=str(rng.choice(["MALE", "FEMALE"])))
        try:
            for period, raw, months in (("pre", pre, pre_age), ("post", post, post_age)):
                add_period(row, period, dict(zip(DOMAINS, map(int, raw))), months, tables)
        except KeyError:
            # Very low raw profiles can sum below the first published SS row.
            # Reject rather than clamp or invent a standard score.
            continue
        label = row["post_interpretation"]
        if counts[label] == per_class:
            continue
        counts[label] += 1
        records.append(row)
        if all(n == per_class for n in counts.values()):
            return pd.DataFrame(records)
    raise RuntimeError("Unable to fill class quotas without changing official scoring")


def load_real(path: Path, audit_path: Path) -> pd.DataFrame:
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    if audit["paired_count"] != 401 or hashlib.sha256(path.read_bytes()).hexdigest() != audit["csv_sha256"]:
        raise ValueError("Real CSV differs from verified 401-row audit")
    frame = pd.read_csv(path)
    allowed = {"sex", "pr_age_months", "pr_is_5plus", "pr_sum", "pr_std", "po_std"}
    allowed |= {f"{period}_{prefix}_scaled" for period in ("pr", "po") for prefix, _ in DOMAINS.values()}
    if len(frame) != 401 or set(frame.columns) != allowed or frame.isna().any().any():
        raise ValueError("Unexpected real CSV count/schema/missing values")
    if not set(frame.sex) <= {"LALAKI", "BABAE"}:
        raise ValueError("Unknown real sex value")
    rows = []
    for original in frame.to_dict("records"):
        row = dict.fromkeys(FEATURES, None)
        row.update(source="real", is_synthetic=False,
                   gender={"LALAKI": "MALE", "BABAE": "FEMALE"}[original["sex"]],
                   age_months_pre=original["pr_age_months"])
        for old, new in (("pr", "pre"), ("po", "post")):
            values = [original[f"{old}_{p}_scaled"] for p, _ in DOMAINS.values()]
            for (prefix, _), value in zip(DOMAINS.values(), values):
                row[f"{prefix}_{new}_scaled"] = value
            total = sum(values)
            if old == "pr" and total != original["pr_sum"]:
                raise ValueError("Real PRE sum mismatch")
            std = original[f"{old}_std"]
            row[f"{new}_total_scaled"] = total
            row[f"{new}_standard_score"] = std
            row[f"{new}_interpretation"] = LABELS[int(np.searchsorted([69, 79, 119, 129], std))]
            if old == "pr":
                row["pre_delayed_domains_count"] = sum(v <= 6 for v in values)
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    tables = json.loads(TABLE_PATH.read_text(encoding="utf-8"))
    real_path = DATA / "real_401_paired.csv"
    if not real_path.exists():
        from backend.ml.audit_real_401 import main as rebuild_real
        rebuild_real()
    real = load_real(real_path, DATA / "real_401_audit.json")
    synthetic = build_synthetic(tables)
    hybrid = pd.concat([synthetic, real], ignore_index=True)
    DATA.mkdir(exist_ok=True)
    outputs = {}
    for name, frame in (("synthetic_1500_5class", synthetic), ("hybrid_1901_5class", hybrid)):
        path = DATA / f"{name}.csv"
        frame.to_csv(path, index=False)
        outputs[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    distribution = pd.DataFrame({name: frame.post_interpretation.value_counts().reindex(LABELS, fill_value=0)
                                for name, frame in (("Synthetic", synthetic), ("Real", real), ("Hybrid", hybrid))})
    summary = {"seed": SEED, "counts": distribution.to_dict(), "output_sha256": outputs,
               "real_csv_sha256": hashlib.sha256(real_path.read_bytes()).hexdigest(),
               "scoring_sha256": hashlib.sha256(TABLE_PATH.read_bytes()).hexdigest(),
               "generation": "Independent illustrative raw profiles; shared readiness plus domain noise; nonnegative growth; post-score quota sampling",
               "limitations": ["Class balance is not population prevalence; age and outcome are structurally associated by norm ceilings.",
                               "Real raw scores and POST ages are unavailable; cached observed scaled/standard scores are preserved.",
                               "Handedness and household fields are missing, never fabricated.",
                               "All real POST outcomes are Average; delay/advanced accuracy cannot be assessed on this cohort.",
                               "Split real learners before fitting/tuning; exclude source, flags and every POST field from X."]}
    (DATA / "hybrid_1901_5class_audit.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(distribution.to_string())
    print(f"Total: {len(synthetic)} synthetic + {len(real)} real = {len(hybrid)}")


if __name__ == "__main__":
    main()
