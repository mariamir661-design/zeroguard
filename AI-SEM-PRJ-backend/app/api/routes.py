from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.core.config import Settings, get_settings
from app.models.schemas import (
    BatchAnalysisRequest,
    BatchAnalysisResponse,
    CodeAnalysisRequest,
    CounterfactualResponse,
    DatasetIngestRequest,
    DatasetIngestResponse,
    AnalysisResponse,
    AttentionResponse,
    HealthResponse,
    InsightsResponse,
    LLMRemediationResponse,
    ModelEvaluationResponse,
    MetadataRequest,
    MetadataResponse,
    ModelInfoResponse,
    RemediationRequest,
    TrainingRequest,
    TrainingResponse,
    XAIResponse,
)
from app.services.advanced_ai import generate_counterfactual, llm_remediation, transformer_attention
from app.services.analyzer import VulnerabilityAnalyzer
from app.services.dataset_ingestion import ingest_dataset
from app.services.metadata import extract_repo_metadata
from app.services.history import scan_history
from app.services.ml_pipeline import (
    explain_xai,
    registry,
    train_models,
    training_evaluation,
    training_summary,
)
from app.services.predictor import RiskPredictor

router = APIRouter()


def get_analyzer(settings: Settings = Depends(get_settings)) -> VulnerabilityAnalyzer:
    return VulnerabilityAnalyzer(settings)


@router.get("/health", response_model=HealthResponse)
def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(status="ok", service=settings.app_name, version=settings.version)


@router.get("/model", response_model=ModelInfoResponse)
def model_info() -> ModelInfoResponse:
    predictor = RiskPredictor()
    return ModelInfoResponse(
        name=predictor.name,
        mode="trained ML model" if registry.is_trained else predictor.mode,
        supported_languages=["python", "c", "cpp", "javascript", "java", "php"],
        features=[
            "AST metrics",
            "dangerous API calls",
            "hardcoded secrets",
            "SQL construction patterns",
            "input/file/network surfaces",
            "complexity indicators",
        ],
        upgrade_path="Tabular scikit-learn/XGBoost training and SHAP/LIME are implemented; add local CodeBERT weights for transformer fine-tuning.",
    )


@router.get("/insights", response_model=InsightsResponse)
def insights() -> InsightsResponse:
    return scan_history.insights()


@router.get("/storage")
def storage() -> dict[str, str | bool]:
    return scan_history.storage_status()


@router.get("/scans/latest")
def latest_scan() -> dict:
    return {"scan": scan_history.latest_scan()}


@router.get("/scans")
def saved_reports(request: Request, offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=50)):
    # Local single-user report archive. Do not expose all reports on a public deployment.
    if not request.client or request.client.host not in {"127.0.0.1", "::1"}:
        raise HTTPException(status_code=403, detail="Local archive only")
    rows = scan_history.page(offset, limit + 1)
    return {"scans": rows[:limit], "more": len(rows) > limit}


@router.post("/ml/train", response_model=TrainingResponse)
def train_ml(request: TrainingRequest) -> TrainingResponse:
    try:
        return train_models(
            include_bilstm=request.include_bilstm,
            random_state=request.random_state,
            dataset_path=request.dataset_path,
            use_smote=request.use_smote,
            use_gan_augmentation=request.use_gan_augmentation,
        )
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/ml/experiments", response_model=TrainingResponse)
def experiments() -> TrainingResponse:
    return training_summary()


@router.get("/ml/evaluation", response_model=ModelEvaluationResponse)
def ml_evaluation() -> ModelEvaluationResponse:
    return training_evaluation()


@router.post("/xai/explain", response_model=XAIResponse)
def explain(request: CodeAnalysisRequest) -> XAIResponse:
    return explain_xai(request.code, request.language)


@router.post("/datasets/ingest", response_model=DatasetIngestResponse)
def ingest(request: DatasetIngestRequest) -> DatasetIngestResponse:
    try:
        return ingest_dataset(
            path=request.path,
            code_column=request.code_column,
            label_column=request.label_column,
            language_column=request.language_column,
            cwe_column=request.cwe_column,
            source=request.source,
        )
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/counterfactual", response_model=CounterfactualResponse)
def counterfactual(request: CodeAnalysisRequest) -> CounterfactualResponse:
    return generate_counterfactual(request.code, request.language)


@router.post("/remediate/llm", response_model=LLMRemediationResponse)
def remediate_llm(request: RemediationRequest) -> LLMRemediationResponse:
    return llm_remediation(request.code, request.language, request.provider)


@router.post("/transformer/attention", response_model=AttentionResponse)
def attention(request: CodeAnalysisRequest) -> AttentionResponse:
    return transformer_attention(request.code)


@router.post("/metadata/repository", response_model=MetadataResponse)
def repository_metadata(request: MetadataRequest) -> MetadataResponse:
    return extract_repo_metadata(request.repo_path)


@router.post("/analyze", response_model=AnalysisResponse)
def analyze_code(
    request: CodeAnalysisRequest,
    analyzer: VulnerabilityAnalyzer = Depends(get_analyzer),
) -> AnalysisResponse:
    result = analyzer.analyze(request)
    scan_history.record(result)
    return result


@router.post("/analyze/batch", response_model=BatchAnalysisResponse)
def analyze_batch(
    request: BatchAnalysisRequest,
    analyzer: VulnerabilityAnalyzer = Depends(get_analyzer),
) -> BatchAnalysisResponse:
    result = analyzer.analyze_batch(request.items)
    for item in result.results:
        scan_history.record(item)
    return result
