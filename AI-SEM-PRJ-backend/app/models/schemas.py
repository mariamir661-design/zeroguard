from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator
from app.services.input_validation import normalize_language, validate_source_code


Language = Literal["python", "c", "cpp", "javascript", "java", "php", "unknown"]


class CodeAnalysisRequest(BaseModel):
    language: str = Field(default="python", description="Programming language.")
    code: str = Field(..., description="Source code snippet to analyze.")
    filename: str | None = Field(default=None, description="Optional file name for reports.")

    @field_validator("language", mode="before")
    @classmethod
    def supported_language(cls, value: str) -> str:
        return normalize_language(value)

    @field_validator("code")
    @classmethod
    def valid_source(cls, value: str, info) -> str:
        language = info.data.get("language", "python")
        validate_source_code(value, language)
        return value


class BatchAnalysisRequest(BaseModel):
    items: list[CodeAnalysisRequest] = Field(..., min_length=1, max_length=50)


class FeatureValue(BaseModel):
    name: str
    value: int | float | str | bool
    description: str


class ExplanationItem(BaseModel):
    title: str | None = None
    line: int | None = None
    feature: str
    contribution: float
    severity: Literal["low", "medium", "high", "critical"]
    evidence: str
    recommendation: str


class Remediation(BaseModel):
    summary: str
    patch_template: str | None = None
    secure_pattern: str | None = None
    references: list[str] = Field(default_factory=list)


class AnalysisResponse(BaseModel):
    filename: str | None
    language: Language
    risk_label: Literal["safe", "risky"]
    risk_score: float = Field(..., ge=0, le=1)
    confidence: float = Field(..., ge=0, le=1)
    severity: Literal["low", "medium", "high", "critical"]
    top_features: list[FeatureValue]
    explanations: list[ExplanationItem]
    remediation: Remediation
    metadata: dict[str, Any] = Field(default_factory=dict)


class BatchAnalysisResponse(BaseModel):
    results: list[AnalysisResponse]
    risky_count: int
    average_risk_score: float


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str


class ModelInfoResponse(BaseModel):
    name: str
    mode: str
    supported_languages: list[str]
    features: list[str]
    upgrade_path: str


class TrainingRequest(BaseModel):
    include_bilstm: bool = Field(default=True, description="Train the lightweight BiLSTM experiment.")
    random_state: int = Field(default=42, ge=0)
    dataset_path: str | None = Field(default=None, description="Optional CSV/JSONL dataset path.")
    use_smote: bool = Field(default=True, description="Balance numeric training features with SMOTE when possible.")
    use_gan_augmentation: bool = Field(
        default=False,
        description="Add feature-space GAN-style synthetic training samples before model fitting.",
    )


class ModelMetric(BaseModel):
    model: str
    accuracy: float
    precision: float
    recall: float
    f1_score: float
    roc_auc: float | None = None
    pr_auc: float | None = None
    brier_score: float | None = None
    mcc: float | None = None
    status: str = "trained"


class TrainingResponse(BaseModel):
    active_models: list[str] = Field(default_factory=list)
    trained_at: str
    summary_source: str = "trained_run"
    dataset_size: int
    train_size: int
    test_size: int
    selected_features: list[str]
    best_model: str
    metrics: list[ModelMetric]
    transformer_status: dict[str, str]
    augmentation_notes: list[str] = Field(default_factory=list)


class EvaluationCase(BaseModel):
    case_id: str
    language: str
    true_label: str
    predicted_label: str
    predicted_probability: float
    error_type: str | None = None
    code_snippet: str


class ModelEvaluationResponse(BaseModel):
    reconstructed: bool = False
    trained: bool
    model: str
    total_test_cases: int
    total_errors: int
    included_cases: int
    errors_truncated: bool = False
    cases: list[EvaluationCase] = Field(default_factory=list)


class XAIResponse(BaseModel):
    model: str
    selected_features: list[str]
    shap_values: list[dict[str, float | str]]
    lime_values: list[dict[str, float | str]]
    notes: list[str] = Field(default_factory=list)


class DatasetIngestRequest(BaseModel):
    path: str = Field(..., description="CSV or JSONL file path containing code and label columns.")
    code_column: str = "code"
    label_column: str = "label"
    language_column: str | None = "language"
    cwe_column: str | None = "cwe"
    source: str = "local"


class DatasetIngestResponse(BaseModel):
    loaded: int
    risky: int
    safe: int
    languages: dict[str, int]
    normalized_path: str
    columns: list[str]


class CounterfactualResponse(BaseModel):
    original_score: float
    counterfactual_score: float
    changed_label: bool
    edits: list[str]
    patched_code: str


class RemediationRequest(CodeAnalysisRequest):
    provider: Literal["template", "openai", "gemini"] = "template"


class LLMRemediationResponse(BaseModel):
    provider: str
    summary: str
    patch_template: str | None = None
    secure_pattern: str | None = None
    status: str


class AttentionResponse(BaseModel):
    model: str
    status: str
    tokens: list[str] = Field(default_factory=list)
    attention: list[float] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class MetadataRequest(BaseModel):
    repo_path: str = "."


class MetadataResponse(BaseModel):
    repo_path: str
    commit_count: int
    recent_commit_count: int
    tracked_files: int
    dependency_files: list[str]
    dependencies: list[str]
    status: str


class InsightAlert(BaseModel):
    filename: str | None
    language: str
    risk_score: float
    severity: str
    risk_label: str
    issue_count: int
    top_issue: str
    scanned_at: str


class InsightsResponse(BaseModel):
    total_scans: int
    risky_count: int
    safe_count: int
    average_risk_score: float
    severity_counts: dict[str, int]
    language_counts: dict[str, int]
    issue_type_counts: dict[str, int]
    timeline: list[dict[str, int | str]]
    recent_alerts: list[InsightAlert]
