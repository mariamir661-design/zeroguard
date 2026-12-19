from fastapi.testclient import TestClient

from app.main import app
from app.services.input_validation import INVALID_INPUT_MESSAGE


client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_analyze_endpoint_returns_xai_payload():
    response = client.post(
        "/api/v1/analyze",
        json={"language": "python", "code": "user = input()\neval(user)\n"},
    )

    body = response.json()
    assert response.status_code == 200
    assert body["risk_label"] == "risky"
    assert body["explanations"]
    assert body["remediation"]["summary"]


def test_analyze_accepts_short_code_in_each_supported_language():
    snippets = {
        "python": "x = 1",
        "javascript": "const x = 1;",
        "java": "int x = 1;",
        "c": "int x = 1;",
        "cpp": "int x = 1;",
        "php": "$x = 1;",
    }
    for language, code in snippets.items():
        response = client.post("/api/v1/analyze", json={"language": language, "code": code})
        assert response.status_code == 200, (language, response.text)

    response = client.post(
        "/api/v1/analyze",
        json={"language": "cpp", "code": "#include<iostream>"},
    )
    assert response.status_code == 200, response.text


def test_analyze_rejects_invalid_code_and_language():
    before = client.get("/api/v1/insights").json()["total_scans"]
    invalid_codes = ["", "   \n\t", "12345", "hello", "a"]
    for code in invalid_codes:
        response = client.post("/api/v1/analyze", json={"language": "python", "code": code})
        assert response.status_code == 422, (code, response.text)
        assert INVALID_INPUT_MESSAGE in response.text

    response = client.post("/api/v1/analyze", json={"language": "ruby", "code": "puts 'hello'"})
    assert response.status_code == 422
    assert INVALID_INPUT_MESSAGE in response.text
    after = client.get("/api/v1/insights").json()["total_scans"]
    assert after == before


def test_insights_endpoint_tracks_scans():
    client.post(
        "/api/v1/analyze",
        json={"language": "c", "filename": "danger.c", "code": "void f(char *x){ char b[8]; strcpy(b, x); }"},
    )
    response = client.get("/api/v1/insights")
    body = response.json()

    assert response.status_code == 200
    assert body["total_scans"] >= 1
    assert body["risky_count"] >= 1
    assert body["recent_alerts"]


def test_ml_training_and_xai_endpoints():
    train_response = client.post("/api/v1/ml/train", json={"include_bilstm": False, "random_state": 7})
    train_body = train_response.json()

    assert train_response.status_code == 200
    assert train_body["best_model"] != "not trained"
    assert train_body["selected_features"]
    assert any(item["model"] in {"Logistic Regression", "Random Forest", "XGBoost", "SVM"} for item in train_body["metrics"])

    explain_response = client.post(
        "/api/v1/xai/explain",
        json={"language": "python", "code": "import os\ncmd=input()\nos.system(cmd)\n"},
    )
    explain_body = explain_response.json()

    assert explain_response.status_code == 200
    assert explain_body["shap_values"] or explain_body["lime_values"]


def test_dataset_counterfactual_and_advanced_endpoints():
    ingest_response = client.post(
        "/api/v1/datasets/ingest",
        json={"path": "data/datasets/sample_real_format.jsonl"},
    )
    ingest_body = ingest_response.json()
    assert ingest_response.status_code == 200
    assert ingest_body["loaded"] == 6

    train_response = client.post(
        "/api/v1/ml/train",
        json={"include_bilstm": False, "dataset_path": "data/datasets/normalized_dataset.jsonl", "use_smote": True},
    )
    assert train_response.status_code == 200

    cf_response = client.post(
        "/api/v1/counterfactual",
        json={"language": "python", "code": "import os\ncmd=input()\nos.system(cmd)\n"},
    )
    cf_body = cf_response.json()
    assert cf_response.status_code == 200
    assert cf_body["edits"]

    remediation_response = client.post(
        "/api/v1/remediate/llm",
        json={"language": "python", "code": "eval(input())", "provider": "template"},
    )
    assert remediation_response.status_code == 200
    assert remediation_response.json()["summary"]

    gemini_response = client.post(
        "/api/v1/remediate/llm",
        json={"language": "python", "code": "eval(input())", "provider": "gemini"},
    )
    assert gemini_response.status_code == 200
    assert gemini_response.json()["provider"] == "gemini"
    assert gemini_response.json()["summary"]

    attention_response = client.post(
        "/api/v1/transformer/attention",
        json={"language": "python", "code": "eval(input())"},
    )
    assert attention_response.status_code == 200
    assert attention_response.json()["status"]
