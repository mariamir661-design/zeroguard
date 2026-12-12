# AI-Based Zero-Day Vulnerability Prediction Backend

Backend for an AI semester project that predicts risky source-code patterns, explains why a snippet is risky, and returns remediation suggestions.

The implementation is intentionally demo-friendly: it runs offline using explainable static-analysis features and a deterministic risk model. A trained ML model can be plugged in later through the `RiskPredictor` interface.

## Features

- FastAPI REST backend with OpenAPI docs at `/docs`
- Flask compatibility app for lightweight Flask demos
- Python AST feature extraction
- Risk classification and continuous risk score
- XAI-style local explanations with feature contributions
- Real scikit-learn/XGBoost training and model comparison endpoints
- Information Gain-style feature selection using mutual information
- SHAP and LIME explanations for the active trained tabular model
- Lightweight BiLSTM experiment support through TensorFlow
- Transformer stack support through PyTorch and HuggingFace Transformers
- Remediation text and safer code patch templates
- Batch analysis endpoint
- Deterministic logic checks for common arithmetic, boundary, and validation mistakes
- Persistent local scan history with SQLite and in-memory history on Vercel
- Health and model-info endpoints
- Pytest test suite

## Quick Start

```bash
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```

The default requirements install the API, static analyzer, and tabular model tools. Larger optional integrations (XGBoost, SHAP, transformers, provider SDKs, and dataset tooling) are in `requirements-advanced.txt`; install that file only when you need those features. The optional BiLSTM dependency is installed only on Python versions below 3.11.

Open:

- FastAPI docs: http://127.0.0.1:8010/docs
- Health check: http://127.0.0.1:8010/api/v1/health
- Storage check: http://127.0.0.1:8010/api/v1/storage
- Train ML models: `POST /api/v1/ml/train`
- View experiment metrics: `GET /api/v1/ml/experiments`
- Generate SHAP/LIME explanation: `POST /api/v1/xai/explain`

To serve the frontend from the project root in a second terminal:

```powershell
python -m http.server 5500 --directory zeroguard-frontend
```

Then open `http://127.0.0.1:5500/zeroday.html`. The frontend defaults to the local API above. For another deployment, define `window.ZEROGUARD_API_BASE_URL` before `zeroday.js` loads, including the `/api/v1` path.

The Model Lab header counts successful scans for the current day in Asia/Karachi time using this browser's local storage. That count survives page refreshes in the same browser, but it is not shared across devices and is cleared if browser storage is removed. Local backend scan history is saved to `data/history.sqlite3` (override with `ZEROGUARD_HISTORY_DB`); Vercel uses temporary in-memory history because its function filesystem is not durable.

Model training uses labeled examples from `data/datasets/normalized_dataset.jsonl` by default. Training will return a clear error if the file is missing, has invalid labels, or does not include enough examples from both classes; it no longer silently substitutes generated demo examples. Metrics from datasets with fewer than 500 examples are marked as demonstration-only in the response.

The `/api/v1/storage` endpoint reports the active backend history store and whether it is persistent. No MongoDB connection or credential is required.

## Flask Compatibility

```bash
python flask_app.py
```

Then use:

- http://127.0.0.1:5000/api/v1/health
- http://127.0.0.1:5000/api/v1/analyze

## Example Request

```bash
curl -X POST http://127.0.0.1:8010/api/v1/analyze ^
  -H "Content-Type: application/json" ^
  -d "{\"code\":\"import os\nuser=input()\nos.system(user)\",\"language\":\"python\"}"
```

## Project Structure

```text
app/
  api/routes.py              REST endpoints
  core/config.py             app settings
  models/schemas.py          request/response models
  services/analyzer.py       orchestration layer
  services/features.py       AST and pattern features
  services/predictor.py      risk scoring model interface
  services/ml_pipeline.py    ML training, metrics, SHAP, LIME
  services/remediation.py    explanations and fixes
  main.py                    FastAPI app factory
flask_app.py                 Flask compatibility server
tests/                       unit/API tests
```
