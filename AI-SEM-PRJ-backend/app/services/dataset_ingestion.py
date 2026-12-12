from __future__ import annotations

import csv
import gzip
import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.models.schemas import DatasetIngestResponse

DATASET_DIR = Path("data/datasets")
NORMALIZED_PATH = DATASET_DIR / "normalized_dataset.jsonl"


def load_dataset_records(path: str | None = None) -> list[dict[str, Any]]:
    target = Path(path) if path else NORMALIZED_PATH
    if not target.exists():
        return []

    if target.name.lower().endswith(".jsonl.gz"):
        with gzip.open(target, "rt", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
    if target.suffix.lower() == ".jsonl":
        return [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines() if line.strip()]
    if target.suffix.lower() == ".json":
        data = json.loads(target.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("items", [])
    if target.suffix.lower() == ".csv":
        with target.open("r", encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    raise ValueError(f"Unsupported dataset format: {target.suffix}")


def ingest_dataset(
    path: str,
    code_column: str = "code",
    label_column: str = "label",
    language_column: str | None = "language",
    cwe_column: str | None = "cwe",
    source: str = "local",
) -> DatasetIngestResponse:
    rows = load_dataset_records(path)
    normalized: list[dict[str, Any]] = []
    for row in rows:
        if code_column not in row or label_column not in row:
            continue
        code = str(row[code_column] or "").strip()
        if not code:
            continue
        try:
            label = _label_to_int(row[label_column])
        except ValueError as exc:
            raise ValueError(f"Invalid label in row {len(normalized) + 1}: {exc}") from exc
        language = str(row.get(language_column, "unknown") if language_column else "unknown").lower()
        normalized.append(
            {
                "code": code,
                "language": language or "unknown",
                "label": label,
                "cwe": row.get(cwe_column) if cwe_column else None,
                "source": row.get("source", source),
            }
        )

    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    with NORMALIZED_PATH.open("w", encoding="utf-8") as handle:
        for item in normalized:
            handle.write(json.dumps(item) + "\n")

    languages = Counter(item["language"] for item in normalized)
    columns = list(rows[0].keys()) if rows else []
    return DatasetIngestResponse(
        loaded=len(normalized),
        risky=sum(item["label"] for item in normalized),
        safe=sum(1 for item in normalized if item["label"] == 0),
        languages=dict(languages),
        normalized_path=str(NORMALIZED_PATH),
        columns=columns,
    )


def _label_to_int(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "risky", "vulnerable", "vuln", "bad"}:
        return 1
    if text in {"0", "false", "no", "safe", "non-risky", "non_vulnerable", "clean", "good"}:
        return 0
    raise ValueError(f"unsupported label {value!r}; use 0/1 or a documented safe/risky label")
