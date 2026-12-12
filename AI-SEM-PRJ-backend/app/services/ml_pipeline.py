from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from app.models.schemas import (
    CodeAnalysisRequest,
    EvaluationCase,
    ModelEvaluationResponse,
    ModelMetric,
    TrainingResponse,
    XAIResponse,
)
from app.services.dataset_ingestion import load_dataset_records
from app.services.features import extract_features


BACKEND_ROOT = Path(__file__).resolve().parents[2]
MODEL_ARTIFACT_PATH = BACKEND_ROOT / "data" / "models" / "trained_registry.joblib"
TRAINING_SUMMARY_PATH = BACKEND_ROOT / "data" / "datasets" / "megavul_full_training_summary.json"
SAVED_BENCHMARK_PATH = BACKEND_ROOT / "app" / "data" / "megavul_training_summary.json"

FEATURE_NAMES = [
    "parse_error",
    "line_count",
    "node_count",
    "max_depth",
    "function_count",
    "branch_count",
    "loop_count",
    "exception_handler_count",
    "import_count",
    "call_count",
    "dangerous_call_count",
    "input_call_count",
    "hardcoded_secret_count",
    "network_or_file_count",
    "broad_exception_count",
    "assert_count",
    "eval_like_count",
    "sql_pattern_count",
    "complexity_score",
]


@dataclass
class MLRegistry:
    trained_at: str | None = None
    best_model_name: str | None = None
    best_model: Any | None = None
    selected_features: list[str] = field(default_factory=list)
    metrics: list[ModelMetric] = field(default_factory=list)
    transformer_status: dict[str, str] = field(default_factory=dict)
    background: np.ndarray | None = None
    lime_explainer: Any | None = None
    dataset_size: int = 0
    train_size: int = 0
    test_size: int = 0
    augmentation_notes: list[str] = field(default_factory=list)
    evaluation_cases: list[EvaluationCase] = field(default_factory=list)
    evaluation_total_test_cases: int = 0
    evaluation_total_errors: int = 0
    evaluation_errors_truncated: bool = False

    @property
    def is_trained(self) -> bool:
        return self.best_model is not None


registry = MLRegistry()


def train_models(
    include_bilstm: bool = True,
    random_state: int = 42,
    dataset_path: str | None = None,
    use_smote: bool = True,
    use_gan_augmentation: bool = False,
) -> TrainingResponse:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.feature_selection import SelectKBest, mutual_info_classif
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.linear_model import SGDClassifier
    from sklearn.metrics import (
        accuracy_score,
        average_precision_score,
        brier_score_loss,
        f1_score,
        matthews_corrcoef,
        precision_score,
        recall_score,
        roc_auc_score,
    )
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC

    try:
        from xgboost import XGBClassifier
    except Exception:  # pragma: no cover - depends on binary availability
        XGBClassifier = None

    samples = _dataset_samples(dataset_path)
    if not samples:
        requested = dataset_path or "data/datasets/normalized_dataset.jsonl"
        raise ValueError(f"No valid labeled code samples were found in {requested!r}.")
    X = np.array([_feature_vector(item["code"], item["language"]) for item in samples], dtype=float)
    y = np.array([item["label"] for item in samples], dtype=int)
    texts = [item["code"] for item in samples]
    languages = [item["language"] for item in samples]

    class_counts = np.bincount(y, minlength=2)
    if len(np.unique(y)) != 2 or int(class_counts.min()) < 2:
        raise ValueError("Training requires at least two safe and two risky code samples.")

    class_count = len(np.unique(y))
    test_count = max(class_count, int(np.ceil(len(samples) * 0.25)))
    if len(samples) - test_count < class_count:
        raise ValueError("The dataset is too small to split into stratified training and test sets.")

    X_train, X_test, y_train, y_test, text_train, text_test, _, language_test = train_test_split(
        X,
        y,
        texts,
        languages,
        test_size=test_count,
        random_state=random_state,
        stratify=y,
    )
    augmentation_notes: list[str] = []
    if dataset_path and "model_lab_demo" in dataset_path.lower():
        augmentation_notes.append(
            f"The bundled Kaggle CVE Fix Pairs demo sample has {len(samples)} labeled rows; these metrics are for demonstration and are not a MegaVul or real-world accuracy estimate."
        )
    elif len(samples) < 500:
        augmentation_notes.append(
            f"Only {len(samples)} labeled examples were used; these metrics are for demonstration and are not a reliable estimate of real-world accuracy."
        )
    if use_smote and len(set(y_train)) == 2:
        try:
            from imblearn.over_sampling import SMOTE

            neighbors = max(1, min(5, np.bincount(y_train).min() - 1))
            before = len(X_train)
            X_train, y_train = SMOTE(random_state=random_state, k_neighbors=neighbors).fit_resample(X_train, y_train)
            augmentation_notes.append(f"SMOTE balancing changed training rows from {before:,} to {len(X_train):,}.")
        except Exception:
            before = len(X_train)
            try:
                X_train, y_train = _smote_resample_fallback(X_train, y_train, random_state)
                augmentation_notes.append(
                    f"SMOTE balancing used the scikit-learn fallback and changed training rows from {before:,} to {len(X_train):,}."
                )
            except Exception as exc:
                augmentation_notes.append(f"SMOTE balancing could not be applied: {type(exc).__name__}: {exc}")
    if use_gan_augmentation and len(set(y_train)) == 2:
        before = len(X_train)
        X_train, y_train, gan_note = _feature_space_gan_augment(X_train, y_train, random_state=random_state)
        augmentation_notes.append(gan_note or f"Feature-space GAN-style augmentation changed training rows from {before} to {len(X_train)}.")
    k = min(12, X_train.shape[1])

    large_dataset = len(samples) >= 50_000
    if large_dataset:
        candidates: dict[str, Any] = {
            "Logistic Regression": LogisticRegression(
                max_iter=200,
                solver="lbfgs",
                class_weight="balanced",
                n_jobs=-1,
                random_state=random_state,
            ),
            "Random Forest": RandomForestClassifier(
                n_estimators=35,
                max_depth=14,
                min_samples_leaf=4,
                class_weight="balanced_subsample",
                n_jobs=-1,
                random_state=random_state,
            ),
            "Linear SVM": SGDClassifier(
                loss="modified_huber",
                alpha=0.0005,
                class_weight="balanced",
                random_state=random_state,
            ),
            "Gradient Boosting": HistGradientBoostingClassifier(
                max_iter=60,
                learning_rate=0.08,
                max_leaf_nodes=31,
                random_state=random_state,
            ),
        }
    else:
        candidates = {
            "Logistic Regression": LogisticRegression(max_iter=1000, class_weight="balanced", random_state=random_state),
            "Random Forest": RandomForestClassifier(
                n_estimators=200,
                max_depth=20,
                class_weight="balanced",
                random_state=random_state,
            ),
            "SVM": SVC(kernel="rbf", C=1.0, probability=True, class_weight="balanced", random_state=random_state),
        }
        if XGBClassifier is not None:
            candidates["XGBoost"] = XGBClassifier(
                n_estimators=120,
                max_depth=4,
                learning_rate=0.08,
                eval_metric="logloss",
                random_state=random_state,
            )

    trained: dict[str, Any] = {}
    metrics: list[ModelMetric] = []
    selector_for_names = None
    for name, estimator in candidates.items():
        pipe = Pipeline(
            [
                ("scale", StandardScaler()),
                ("select", SelectKBest(mutual_info_classif, k=k)),
                ("model", estimator),
            ]
        )
        pipe.fit(X_train, y_train)
        trained[name] = pipe
        selector_for_names = pipe.named_steps["select"]
        metrics.append(_metric_row(name, pipe, X_test, y_test))

    if include_bilstm:
        metrics.append(_train_bilstm_metric(text_train, text_test, y_train, y_test, random_state))

    metrics.append(_codebert_status_metric())

    trained_metrics = [metric for metric in metrics if metric.status == "trained"]
    best_metric = max(trained_metrics, key=lambda row: row.f1_score)
    selected_features = _selected_feature_names(selector_for_names)
    best_model = trained[best_metric.model]
    test_probabilities = best_model.predict_proba(X_test)[:, 1]
    test_predictions = (test_probabilities >= 0.5).astype(int)
    error_indices = np.flatnonzero(test_predictions != y_test)
    correct_indices = np.flatnonzero(test_predictions == y_test)
    max_error_cases = 200
    selected_case_indices = [int(index) for index in error_indices[:max_error_cases]]
    selected_case_indices.extend(int(index) for index in correct_indices[:10])
    evaluation_cases: list[EvaluationCase] = []
    for index in selected_case_indices:
        true_label = "risky" if int(y_test[index]) == 1 else "safe"
        predicted_label = "risky" if int(test_predictions[index]) == 1 else "safe"
        error_type = None
        if true_label != predicted_label:
            error_type = "FN" if true_label == "risky" else "FP"
        snippet = _redact_evaluation_snippet(text_test[index])
        if len(snippet) > 4000:
            snippet = snippet[:4000] + "... [truncated]"
        evaluation_cases.append(
            EvaluationCase(
                case_id=f"EVAL-{index + 1:05d}",
                language=language_test[index],
                true_label=true_label,
                predicted_label=predicted_label,
                predicted_probability=round(float(test_probabilities[index]), 4),
                error_type=error_type,
                code_snippet=snippet,
            )
        )

    registry.trained_at = datetime.now(timezone.utc).isoformat()
    registry.best_model_name = best_metric.model
    registry.best_model = best_model
    registry.selected_features = selected_features
    registry.metrics = metrics
    registry.transformer_status = _transformer_status()
    registry.background = X_train[: min(20, len(X_train))]
    registry.lime_explainer = _build_lime_explainer(X_train)
    registry.dataset_size = len(samples)
    registry.train_size = len(X_train)
    registry.test_size = len(X_test)
    registry.augmentation_notes = augmentation_notes
    registry.evaluation_cases = evaluation_cases
    registry.evaluation_total_test_cases = int(len(y_test))
    registry.evaluation_total_errors = int(len(error_indices))
    registry.evaluation_errors_truncated = len(error_indices) > max_error_cases
    if dataset_path and any(source in dataset_path.lower() for source in ("megavul", "model_lab_demo")):
        _persist_registry()

    return training_summary()


def training_summary() -> TrainingResponse:
    if not registry.is_trained:
        _load_persisted_registry()
    if not registry.is_trained:
        saved_benchmark = _load_saved_benchmark_summary()
        if saved_benchmark is not None:
            return saved_benchmark
    return TrainingResponse(
        trained_at=registry.trained_at or "",
        summary_source="trained_run",
        dataset_size=registry.dataset_size,
        train_size=registry.train_size,
        test_size=registry.test_size,
        selected_features=registry.selected_features,
        best_model=registry.best_model_name or "not trained",
        metrics=registry.metrics,
        transformer_status=registry.transformer_status or _transformer_status(),
        augmentation_notes=registry.augmentation_notes,
        evaluation=training_evaluation() if registry.is_trained else None,
    )


def load_mega_vul_model() -> TrainingResponse:
    """Load the bundled, full-corpus MegaVul model instead of demo-training data."""
    _load_persisted_registry()
    if not registry.is_trained or registry.dataset_size < 500:
        raise ValueError("The saved MegaVul model artifact is unavailable or is a demo-sized model.")
    return training_summary()


def _load_saved_benchmark_summary() -> TrainingResponse | None:
    try:
        data = json.loads(SAVED_BENCHMARK_PATH.read_text(encoding="utf-8"))
        data["summary_source"] = "saved_benchmark"
        return TrainingResponse(**data)
    except (OSError, ValueError):
        return None


def training_evaluation() -> ModelEvaluationResponse:
    if not registry.is_trained:
        _load_persisted_registry()
    return ModelEvaluationResponse(
        trained=registry.is_trained,
        model=registry.best_model_name or "not trained",
        total_test_cases=registry.evaluation_total_test_cases,
        total_errors=registry.evaluation_total_errors,
        included_cases=len(registry.evaluation_cases),
        errors_truncated=registry.evaluation_errors_truncated,
        cases=registry.evaluation_cases,
    )


def predict_ml(code: str, language: str) -> dict[str, float | str] | None:
    if not registry.is_trained:
        _load_persisted_registry()
    if not registry.is_trained:
        return None
    X = np.array([_feature_vector(code, language)], dtype=float)
    proba = registry.best_model.predict_proba(X)[0][1]
    return {
        "model": registry.best_model_name or "trained model",
        "risk_score": round(float(proba), 4),
        "risk_label": "risky" if proba >= 0.5 else "safe",
        "confidence": round(float(max(proba, 1 - proba)), 4),
    }


def explain_xai(code: str, language: str) -> XAIResponse:
    if not registry.is_trained:
        _load_persisted_registry()
    if not registry.is_trained:
        return XAIResponse(
            model="untrained",
            selected_features=[],
            shap_values=[],
            lime_values=[],
            notes=["No trained ML model is available. Train a model on labeled data before requesting SHAP/LIME explanations."],
        )

    notes: list[str] = []

    X = np.array([_feature_vector(code, language)], dtype=float)
    shap_values: list[dict[str, float | str]] = []
    lime_values: list[dict[str, float | str]] = []

    try:
        import shap

        background = registry.background if registry.background is not None else X
        explainer = shap.KernelExplainer(lambda rows: registry.best_model.predict_proba(rows)[:, 1], background)
        values = explainer.shap_values(X, nsamples=60)
        values = np.array(values).reshape(-1)
        shap_values = _rank_values(values)
    except Exception as exc:  # pragma: no cover - third-party numerical edge cases
        notes.append(f"SHAP explanation failed: {exc}")

    try:
        if registry.lime_explainer is None:
            registry.lime_explainer = _build_lime_explainer(registry.background if registry.background is not None else X)
        if registry.lime_explainer is None:
            notes.append("LIME explanation unavailable; install requirements-advanced.txt to enable it.")
        else:
            explanation = registry.lime_explainer.explain_instance(
                X[0],
                registry.best_model.predict_proba,
                num_features=8,
            )
            lime_values = [
                {"feature": str(feature), "contribution": round(float(weight), 4)}
                for feature, weight in explanation.as_list()
            ]
    except Exception as exc:  # pragma: no cover
        notes.append(f"LIME explanation failed: {exc}")

    return XAIResponse(
        model=registry.best_model_name or "not trained",
        selected_features=registry.selected_features,
        shap_values=shap_values,
        lime_values=lime_values,
        notes=notes,
    )


def _persist_registry() -> None:
    try:
        import joblib

        MODEL_ARTIFACT_PATH.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "trained_at": registry.trained_at,
            "best_model_name": registry.best_model_name,
            "best_model": registry.best_model,
            "selected_features": registry.selected_features,
            "metrics": [metric.model_dump() for metric in registry.metrics],
            "transformer_status": registry.transformer_status,
            "background": registry.background,
            "dataset_size": registry.dataset_size,
            "train_size": registry.train_size,
            "test_size": registry.test_size,
            "augmentation_notes": registry.augmentation_notes,
            "evaluation_cases": [case.model_dump() for case in registry.evaluation_cases],
            "evaluation_total_test_cases": registry.evaluation_total_test_cases,
            "evaluation_total_errors": registry.evaluation_total_errors,
            "evaluation_errors_truncated": registry.evaluation_errors_truncated,
        }
        joblib.dump(payload, MODEL_ARTIFACT_PATH)
        TRAINING_SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)
        TRAINING_SUMMARY_PATH.write_text(training_summary().model_dump_json(indent=2), encoding="utf-8")
    except Exception:
        pass


def _load_persisted_registry() -> None:
    if not MODEL_ARTIFACT_PATH.exists():
        return
    try:
        import joblib

        payload = joblib.load(MODEL_ARTIFACT_PATH)
        registry.trained_at = payload.get("trained_at")
        registry.best_model_name = payload.get("best_model_name")
        registry.best_model = payload.get("best_model")
        registry.selected_features = list(payload.get("selected_features") or [])
        registry.metrics = [ModelMetric(**metric) for metric in payload.get("metrics", [])]
        registry.transformer_status = _transformer_status()
        registry.background = payload.get("background")
        registry.dataset_size = int(payload.get("dataset_size") or 0)
        registry.train_size = int(payload.get("train_size") or 0)
        registry.test_size = int(payload.get("test_size") or 0)
        registry.augmentation_notes = list(payload.get("augmentation_notes") or [])
        registry.evaluation_cases = [
            EvaluationCase(**case) for case in payload.get("evaluation_cases", [])
        ]
        registry.evaluation_total_test_cases = int(payload.get("evaluation_total_test_cases") or 0)
        registry.evaluation_total_errors = int(payload.get("evaluation_total_errors") or 0)
        registry.evaluation_errors_truncated = bool(payload.get("evaluation_errors_truncated"))
        if registry.background is not None:
            registry.lime_explainer = _build_lime_explainer(registry.background)
    except Exception:
        registry.best_model = None


def _feature_vector(code: str, language: str) -> list[float]:
    features = extract_features(code, language).as_numeric_dict()
    return [float(features[name]) for name in FEATURE_NAMES]


def _smote_resample_fallback(X: np.ndarray, y: np.ndarray, random_state: int) -> tuple[np.ndarray, np.ndarray]:
    """SMOTE interpolation fallback for deployments without imbalanced-learn."""
    from sklearn.neighbors import NearestNeighbors

    counts = np.bincount(y.astype(int), minlength=2)
    minority_label = int(np.argmin(counts))
    majority_count = int(counts.max())
    minority_X = X[y == minority_label]
    required = majority_count - len(minority_X)
    if required <= 0:
        return X, y
    if len(minority_X) < 2:
        raise ValueError("at least two minority-class rows are required")

    neighbor_count = min(6, len(minority_X))
    neighbors = NearestNeighbors(n_neighbors=neighbor_count, n_jobs=-1).fit(minority_X)
    neighbor_indices = neighbors.kneighbors(minority_X, return_distance=False)[:, 1:]
    if neighbor_indices.shape[1] == 0:
        raise ValueError("could not find minority-class neighbors")

    rng = np.random.default_rng(random_state)
    base_indices = rng.integers(0, len(minority_X), size=required)
    neighbor_choices = rng.integers(0, neighbor_indices.shape[1], size=required)
    partner_indices = neighbor_indices[base_indices, neighbor_choices]
    alphas = rng.random((required, 1))
    synthetic_X = minority_X[base_indices] + alphas * (minority_X[partner_indices] - minority_X[base_indices])
    synthetic_y = np.full(required, minority_label, dtype=y.dtype)
    return np.vstack((X, synthetic_X)), np.concatenate((y, synthetic_y))


def _redact_evaluation_snippet(code: str) -> str:
    """Remove common credential values and contact details before storing code examples."""
    code = re.sub(
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----.*?-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        "[REDACTED PRIVATE KEY]",
        code,
        flags=re.DOTALL,
    )
    code = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[REDACTED EMAIL]", code)
    code = re.sub(
        r"(?i)\b(api[_-]?key|secret|client[_-]?secret|access[_-]?token|password|passwd)\b(\s*[:=]\s*)(['\"]?)([^'\"\s,;)}]+)",
        r"\1\2\3[REDACTED]",
        code,
    )
    code = re.sub(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|AIza[A-Za-z0-9_-]{30,})\b", "[REDACTED TOKEN]", code)
    return code


def _metric_row(name: str, model: Any, X_test: np.ndarray, y_test: np.ndarray) -> ModelMetric:
    from sklearn.metrics import (
        accuracy_score,
        average_precision_score,
        brier_score_loss,
        f1_score,
        matthews_corrcoef,
        precision_score,
        recall_score,
        roc_auc_score,
    )

    y_pred = model.predict(X_test)
    y_prob = model.predict_proba(X_test)[:, 1]
    return ModelMetric(
        model=name,
        accuracy=round(float(accuracy_score(y_test, y_pred)), 4),
        precision=round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        recall=round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        f1_score=round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        roc_auc=round(float(roc_auc_score(y_test, y_prob)), 4),
        pr_auc=round(float(average_precision_score(y_test, y_prob)), 4),
        brier_score=round(float(brier_score_loss(y_test, y_prob)), 4),
        mcc=round(float(matthews_corrcoef(y_test, y_pred)), 4),
    )


def _feature_space_gan_augment(X_train: np.ndarray, y_train: np.ndarray, random_state: int) -> tuple[np.ndarray, np.ndarray, str]:
    rng = np.random.default_rng(random_state)
    synthetic_X: list[np.ndarray] = []
    synthetic_y: list[int] = []
    min_values = X_train.min(axis=0)
    max_values = X_train.max(axis=0)

    for label in sorted(set(int(value) for value in y_train)):
        class_rows = X_train[y_train == label]
        if len(class_rows) < 2:
            continue
        target_count = len(class_rows)
        noise_scale = np.maximum(class_rows.std(axis=0), 1e-3) * 0.08
        for _ in range(target_count):
            a, b = class_rows[rng.choice(len(class_rows), size=2, replace=True)]
            blend = rng.uniform(0.25, 0.75)
            generated = (blend * a) + ((1 - blend) * b) + rng.normal(0, noise_scale)
            synthetic_X.append(np.clip(generated, min_values, max_values))
            synthetic_y.append(label)

    if not synthetic_X:
        return X_train, y_train, "Feature-space GAN-style augmentation was requested but skipped because there were not enough class samples."

    augmented_X = np.vstack([X_train, np.array(synthetic_X, dtype=float)])
    augmented_y = np.concatenate([y_train, np.array(synthetic_y, dtype=int)])
    return (
        augmented_X,
        augmented_y,
        (
            "Feature-space GAN-style augmentation generated "
            f"{len(synthetic_X)} synthetic training rows from numeric code features. "
            "Evaluation is still performed on the original held-out test set."
        ),
    )


def _train_bilstm_metric(text_train: list[str], text_test: list[str], y_train: np.ndarray, y_test: np.ndarray, random_state: int) -> ModelMetric:
    try:
        import tensorflow as tf

        tf.random.set_seed(random_state)
        vectorizer = tf.keras.layers.TextVectorization(max_tokens=1000, output_sequence_length=80)
        vectorizer.adapt(text_train)
        model = tf.keras.Sequential(
            [
                vectorizer,
                tf.keras.layers.Embedding(1000, 24),
                tf.keras.layers.Bidirectional(tf.keras.layers.LSTM(16)),
                tf.keras.layers.Dense(1, activation="sigmoid"),
            ]
        )
        model.compile(optimizer="adam", loss="binary_crossentropy", metrics=["accuracy"])
        model.fit(np.array(text_train), y_train, epochs=2, batch_size=8, verbose=0)
        y_prob = model.predict(np.array(text_test), verbose=0).reshape(-1)
        y_pred = (y_prob >= 0.5).astype(int)
        return ModelMetric(
            model="BiLSTM",
            accuracy=round(float((y_pred == y_test).mean()), 4),
            precision=round(float(_safe_precision(y_test, y_pred)), 4),
            recall=round(float(_safe_recall(y_test, y_pred)), 4),
            f1_score=round(float(_safe_f1(y_test, y_pred)), 4),
            roc_auc=round(float(_safe_auc(y_test, y_prob)), 4),
            status="trained",
        )
    except Exception as exc:
        return ModelMetric(model="BiLSTM", accuracy=0, precision=0, recall=0, f1_score=0, status=f"unavailable: {exc}")


def _codebert_status_metric() -> ModelMetric:
    status = _transformer_status()["codebert"]
    return ModelMetric(model="CodeBERT", accuracy=0, precision=0, recall=0, f1_score=0, status=status)


def _transformer_status() -> dict[str, str]:
    return {
        "codebert": (
            "CodeBERT is not trained in this deployment. The active MegaVul model is the bundled "
            "scikit-learn Gradient Boosting model; transformer weights and fine-tuning are not configured."
        )
    }


def _build_lime_explainer(X_train: np.ndarray) -> Any:
    try:
        from lime.lime_tabular import LimeTabularExplainer
    except ImportError:
        return None

    return LimeTabularExplainer(
        X_train,
        feature_names=FEATURE_NAMES,
        class_names=["safe", "risky"],
        mode="classification",
        discretize_continuous=True,
    )


def _selected_feature_names(selector: Any | None) -> list[str]:
    if selector is None:
        return FEATURE_NAMES
    mask = selector.get_support()
    return [name for name, keep in zip(FEATURE_NAMES, mask) if keep]


def _rank_values(values: np.ndarray) -> list[dict[str, float | str]]:
    ranked = sorted(zip(FEATURE_NAMES, values), key=lambda item: abs(item[1]), reverse=True)[:8]
    return [{"feature": name, "contribution": round(float(value), 4)} for name, value in ranked]


def _safe_precision(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    from sklearn.metrics import precision_score

    return float(precision_score(y_true, y_pred, zero_division=0))


def _safe_recall(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    from sklearn.metrics import recall_score

    return float(recall_score(y_true, y_pred, zero_division=0))


def _safe_f1(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    from sklearn.metrics import f1_score

    return float(f1_score(y_true, y_pred, zero_division=0))


def _safe_auc(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    from sklearn.metrics import roc_auc_score

    try:
        return float(roc_auc_score(y_true, y_prob))
    except ValueError:
        return 0.0


def _synthetic_samples() -> list[dict[str, Any]]:
    vulnerable = [
        ("python", "import os\ncmd=input()\nos.system(cmd)", 1),
        ("python", "user=input()\neval(user)", 1),
        ("python", "import pickle\ndata=pickle.loads(payload)", 1),
        ("python", "api_key='super-secret-token'\nprint(api_key)", 1),
        ("python", "query = f\"SELECT * FROM users WHERE id={user_id}\"", 1),
        ("python", "try:\n    risky()\nexcept Exception:\n    pass", 1),
        ("c", "void f(char *x){ char b[8]; strcpy(b,x); }", 1),
        ("c", "int main(){ char b[8]; gets(b); system(b); }", 1),
        ("c", "void f(char *x){ char q[128]; sprintf(q,\"%s\",x); }", 1),
        ("php", "$id=$_GET['id']; mysqli_query($db,\"SELECT * FROM users WHERE id=$id\");", 1),
        ("javascript", "const x = eval(req.body.code);", 1),
        ("java", "Runtime.getRuntime().exec(userInput);", 1),
    ]
    safe = [
        ("python", "def add(a,b):\n    return a+b", 0),
        ("python", "import json\ndata=json.loads(payload)\nprint(data.get('name'))", 0),
        ("python", "if not username.isalnum():\n    raise ValueError('bad input')", 0),
        ("python", "cursor.execute('SELECT * FROM users WHERE id=?', (user_id,))", 0),
        ("python", "token = os.environ['API_TOKEN']", 0),
        ("c", "void f(char *x){ char b[64]; snprintf(b,sizeof(b),\"%s\",x); }", 0),
        ("c", "int main(){ char b[32]; fgets(b,sizeof(b),stdin); }", 0),
        ("php", "$stmt=$db->prepare('SELECT * FROM users WHERE id=?');", 0),
        ("javascript", "const parsed = JSON.parse(body);", 0),
        ("java", "PreparedStatement ps = conn.prepareStatement(sql);", 0),
    ]
    base = vulnerable + safe
    samples: list[dict[str, Any]] = []
    for i in range(4):
        for language, code, label in base:
            samples.append({"language": language, "code": f"{code}\n# sample {i}" if language == "python" else f"{code}\n/* sample {i} */", "label": label})
    return samples


def _dataset_samples(path: str | None) -> list[dict[str, Any]]:
    rows = load_dataset_records(path)
    samples: list[dict[str, Any]] = []
    for row in rows:
        if "code" not in row or "label" not in row:
            continue
        samples.append(
            {
                "code": str(row["code"]),
                "language": str(row.get("language", "unknown")).lower(),
                "label": int(row["label"]),
            }
        )
    return samples
