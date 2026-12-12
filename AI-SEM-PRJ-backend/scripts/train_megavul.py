from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.ml_pipeline import train_models


DATASET_PATH = "data/datasets/megavul_full_normalized.sanitized.jsonl.gz"
ARTIFACT_PATH = Path("data/models/trained_registry.joblib")
SUMMARY_PATH = Path("app/data/megavul_training_summary.json")


def main() -> None:
    previous_artifact_hash = (
        hashlib.sha256(ARTIFACT_PATH.read_bytes()).hexdigest()
        if ARTIFACT_PATH.is_file()
        else None
    )
    result = train_models(
        include_bilstm=False,
        random_state=42,
        dataset_path=DATASET_PATH,
        use_smote=True,
        use_gan_augmentation=False,
    )
    if not ARTIFACT_PATH.is_file():
        raise RuntimeError("Training completed without writing the model artifact.")
    artifact_hash = hashlib.sha256(ARTIFACT_PATH.read_bytes()).hexdigest()
    if artifact_hash == previous_artifact_hash:
        raise RuntimeError("Training did not update the MegaVul model artifact.")
    if result.dataset_size < 300_000:
        raise RuntimeError(f"Expected full MegaVul training data; only {result.dataset_size} rows were loaded.")
    SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_PATH.write_text(result.model_dump_json(indent=2) + "\n", encoding="utf-8")
    report = {
        "dataset_size": result.dataset_size,
        "train_size": result.train_size,
        "test_size": result.test_size,
        "best_model": result.best_model,
        "metrics": [
            {
                "model": metric.model,
                "accuracy": metric.accuracy,
                "precision": metric.precision,
                "recall": metric.recall,
                "f1_score": metric.f1_score,
                "status": metric.status,
            }
            for metric in result.metrics
        ],
        "artifact_bytes": ARTIFACT_PATH.stat().st_size,
        "artifact_sha256": artifact_hash,
        "summary_path": str(SUMMARY_PATH),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
