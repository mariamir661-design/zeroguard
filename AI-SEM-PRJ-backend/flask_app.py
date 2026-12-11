from flask import Flask, jsonify, request
from pydantic import ValidationError

from app.core.config import get_settings
from app.models.schemas import BatchAnalysisRequest, CodeAnalysisRequest
from app.services.analyzer import VulnerabilityAnalyzer
from app.services.history import scan_history
from app.services.ml_pipeline import explain_xai, train_models, training_summary


def create_flask_app() -> Flask:
    flask_app = Flask(__name__)
    settings = get_settings()
    analyzer = VulnerabilityAnalyzer(settings)

    @flask_app.get("/api/v1/health")
    def health():
        return jsonify({"status": "ok", "service": settings.app_name, "version": settings.version})

    @flask_app.post("/api/v1/analyze")
    def analyze():
        try:
            payload = CodeAnalysisRequest.model_validate(request.get_json(force=True))
        except ValidationError as exc:
            return jsonify({"detail": exc.errors()}), 422
        result = analyzer.analyze(payload)
        scan_history.record(result)
        return jsonify(result.model_dump())

    @flask_app.post("/api/v1/analyze/batch")
    def analyze_batch():
        try:
            payload = BatchAnalysisRequest.model_validate(request.get_json(force=True))
        except ValidationError as exc:
            return jsonify({"detail": exc.errors()}), 422
        result = analyzer.analyze_batch(payload.items)
        for item in result.results:
            scan_history.record(item)
        return jsonify(result.model_dump())

    @flask_app.get("/api/v1/insights")
    def insights():
        return jsonify(scan_history.insights().model_dump())

    @flask_app.post("/api/v1/ml/train")
    def train_ml():
        payload = request.get_json(silent=True) or {}
        result = train_models(
            include_bilstm=bool(payload.get("include_bilstm", True)),
            random_state=int(payload.get("random_state", 42)),
        )
        return jsonify(result.model_dump())

    @flask_app.get("/api/v1/ml/experiments")
    def experiments():
        return jsonify(training_summary().model_dump())

    @flask_app.post("/api/v1/xai/explain")
    def explain():
        try:
            payload = CodeAnalysisRequest.model_validate(request.get_json(force=True))
        except ValidationError as exc:
            return jsonify({"detail": exc.errors()}), 422
        return jsonify(explain_xai(payload.code, payload.language).model_dump())

    return flask_app


app = create_flask_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
