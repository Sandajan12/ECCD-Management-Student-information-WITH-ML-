"""Public teacher and privacy-scoped parent educational research contracts."""
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

ScaledScore = Annotated[int, Field(ge=0, le=19)]
Education = Literal["Elementary", "High School", "Vocational", "College"]
Occupation = Literal["Unemployed", "Informal_Daily_Wage", "Skilled_Regular", "Professional"]
PostCategory = Literal["Delay", "Slight Delay", "Average", "Slight Advance", "Highly Advance"]


class DatasetOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    include_historical_401: bool = True
    include_synthetic_1500: bool = True


class DatasetCategoryCounts(BaseModel):
    new_db_real_count: int
    historical_real_count: int
    synthetic_count: int
    real_count: int
    total_rows: int


class DatasetSummary(BaseModel):
    historical_401_available: bool
    historical_401_notice: str | None
    new_db_real_count: int
    historical_real_count: int
    synthetic_count: int
    total_rows: int
    skipped_incomplete_count: int
    skipped_duplicate_count: int
    category_counts: dict[PostCategory, DatasetCategoryCounts]
    missing_categories: list[PostCategory]
    single_class_warning: bool


class DatasetExportResponse(BaseModel):
    summary: DatasetSummary
    filename: Literal["ames_eccd_training_dataset.csv"] = "ames_eccd_training_dataset.csv"
    csv_content: str


class MLFeatures(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    pre_standard_score: Annotated[int, Field(ge=0, le=200)]
    pre_total_scaled: Annotated[int, Field(ge=0, le=133)]
    pre_delayed_domains_count: Annotated[int, Field(ge=0, le=7)]
    gm_pre_scaled: ScaledScore
    fm_pre_scaled: ScaledScore
    sh_pre_scaled: ScaledScore
    rl_pre_scaled: ScaledScore
    el_pre_scaled: ScaledScore
    cog_pre_scaled: ScaledScore
    se_pre_scaled: ScaledScore
    age_months_pre: Annotated[int, Field(ge=1, le=216)]
    gender: Literal["MALE", "FEMALE"] | None = None
    handedness: Literal["Left", "Right"] | None = None
    father_education_level: Education | None = None
    household_occupation_tier: Occupation | None = None
    mother_education_level: Education | None = None
    num_siblings: Annotated[int, Field(ge=0, le=30)] | None = None
    birth_order: Annotated[int, Field(ge=1, le=31)] | None = None


class SandboxRawScores(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    GM: Annotated[int, Field(ge=0, le=13)]
    FM: Annotated[int, Field(ge=0, le=11)]
    SH: Annotated[int, Field(ge=0, le=27)]
    RL: Annotated[int, Field(ge=0, le=5)]
    EL: Annotated[int, Field(ge=0, le=8)]
    C: Annotated[int, Field(ge=0, le=21)]
    SE: Annotated[int, Field(ge=0, le=24)]


class SandboxPredictionRequest(MLFeatures):
    # Public sandbox policy only; student/parent inference keeps MLFeatures.
    age_months_pre: Annotated[int, Field(strict=True, ge=36, le=71)]
    raw_scores: SandboxRawScores | None = None


class BaselineDomain(BaseModel):
    domain: str
    name: str
    pre_scaled_score: float
    tier: Literal["Delay", "Slight Delay", "Average"]


class Intervention(BaselineDomain):
    di_kaya_items: list[int]
    unmarked_items: list[int]
    trigger: list[str]
    goal: str
    curriculum_area: str
    practice: str
    scaffolding: str
    review_days: int
    classroom_activity: str
    home_activity: str
    success_check: str
    source_url: str


class ForecastResponse(BaseModel):
    prediction_status: Literal["available"]
    support_reason: None
    predicted_post_interpretation: PostCategory | None
    confidence_percentages: dict[PostCategory, float]
    confidence_percentage: float | None
    unsupported_classes: list[str]
    pre_interpretation: str | None


class PredictionResponse(ForecastResponse):
    student_id: int | None = None
    student_name: str | None = None
    assessment_date: date | None = None
    class_probabilities: dict[PostCategory, float]
    baseline_domains: list[BaselineDomain]
    features: MLFeatures
    imputed_fields: list[str]
    interventions: list[Intervention]
    interpretation_note: str
    research_notice: str


class MLStudentOption(BaseModel):
    student_id: int
    student_name: str
    pre_complete: bool
    readiness_note: str


class ParentMLReadiness(MLStudentOption):
    allow_parent_predictions: bool
    is_published: bool


class HomeIntervention(BaselineDomain):
    goal: str
    home_activity: str
    practice: str
    scaffolding: str
    review_days: int
    success_check: str
    source_url: str


class ParentPredictionResponse(ForecastResponse):
    """Parent projection excludes family model inputs and individual checklist marks."""
    student_id: int
    student_name: str
    assessment_date: date
    baseline_domains: list[BaselineDomain]
    interventions: list[HomeIntervention]
    interpretation_note: str
    research_notice: str


class EvaluationScope(BaseModel):
    n: int
    accuracy: float


class ClassEvaluation(BaseModel):
    precision: float
    recall: float
    f1: float
    support: int


class RetrainOptions(BaseModel):
    model_name: str | None = Field(default=None, min_length=1, max_length=120)
    include_synthetic_anchor: bool = True


class TrainingJobResponse(BaseModel):
    job_id: str
    state: Literal["queued", "running", "succeeded", "failed", "interrupted"]
    stage: str
    percentage: int = Field(ge=0, le=100)
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    heartbeat_at: datetime
    model_id: str | None
    error_message: str | None


class CalibrationScores(BaseModel):
    # Multiclass Brier is the mean sum of squared class-probability errors.
    brier_score: float
    log_loss: float
    ece_10_bins: float


class RegisteredModelMetrics(BaseModel):
    overall_oof_accuracy: float
    macro_f1: float
    weighted_f1: float
    real_student_accuracy: float | None
    per_class: dict[PostCategory, ClassEvaluation]
    calibration: CalibrationScores


class RegisteredModel(BaseModel):
    model_id: str
    model_name: str
    model_file: str
    created_at: datetime
    is_active: bool
    real_count: int
    synthetic_count: int
    class_distribution: dict[PostCategory, int]
    metrics: RegisteredModelMetrics


class ModelDeleteResponse(BaseModel):
    model_id: str
    deleted: Literal[True] = True


class ModelEvaluationResponse(BaseModel):
    model_file: str
    model_sha256: str
    supported_classes: list[PostCategory]
    features: list[str]
    dataset_n: int
    hybrid: EvaluationScope
    real: EvaluationScope
    synthetic: EvaluationScope
    macro_f1: float
    classification_report: dict[PostCategory, ClassEvaluation]
    confusion_matrix: list[list[int]]
    plots: list[str]
    research_notice: str
