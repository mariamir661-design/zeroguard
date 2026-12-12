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
- Persistent local scan reports with SQLite or MongoDB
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

Model training uses labeled examples from `data/datasets/normalized_dataset.jsonl` by default. Training will return a clear error if the file is missing, has invalid labels, or does not include enough examples from both classes; it no longer silently substitutes generated demo examples. Metrics from datasets with fewer than 500 examples are marked as demonstration-only in the response.

## MongoDB Persistence

For local use run ../open-dashboard.cmd and visit http://127.0.0.1:8827/. The local archive is shared by everyone using this backend. A new installation tries MongoDB and falls back to data/history.sqlite3. An existing SQLite database or history-legacy.json snapshot keeps the local database selected across restarts. Set ZEROGUARD_HISTORY_DB to explicitly select a SQLite file. GET /api/v1/storage reports the active backend. On Vercel configure persistent MongoDB or history will be temporary. The local paginated archive is intended for loopback use only.

Default MongoDB settings:

```text
MONGODB_URI=mongodb://localhost:27017
MONGODB_DATABASE=zeroguard
MONGODB_SCAN_COLLECTION=scans
```

The `/api/v1/storage` endpoint reports whether MongoDB is connected. Scan data is saved in the `zeroguard.scans` collection and powers Dashboard counters, Insights, Alerts, and recent report data.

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
