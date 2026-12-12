from __future__ import annotations

from collections import Counter, deque
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from threading import Lock
from uuid import uuid4
from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings
from app.models.schemas import AnalysisResponse, InsightAlert, InsightsResponse


class ScanHistory:
    def __init__(self, max_items: int = 500) -> None:
        self._items: deque[dict] = deque(maxlen=max_items)
        self.max_items = max_items
        self._collection: Any | None = None
        self._mongo_checked = False
        self._lock = Lock()
        self.path = Path(os.environ.get("ZEROGUARD_HISTORY_DB") or
                         Path(__file__).resolve().parents[2] / "data" / "history.sqlite3")

        # A one-time snapshot from the previous memory-only API. It exposed
        # aggregate totals, ten recent summaries and only one full report.
        snapshot = self.path.with_name(self.path.stem + "-legacy.json")
        self._legacy = json.loads(snapshot.read_text()) if snapshot.exists() and not os.getenv("VERCEL") else {}

    def _legacy_summary(self):
        return self._legacy.get("summary", {}) if self._storage() == "sqlite" else {}

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("CREATE TABLE IF NOT EXISTS scans (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        return db

    def _storage(self):
        if self._mongo_collection() is not None:
            return "mongodb"
        return "memory" if os.getenv("VERCEL") else "sqlite"

    def record(self, result: AnalysisResponse) -> None:
        stamp = datetime.now(timezone.utc).isoformat()
        result.metadata.update(scan_id=uuid4().hex, scanned_at=stamp, storage=self._storage())
        top_issue = result.explanations[0].feature if result.explanations else "none"
        item = {
            "filename": result.filename,
            "language": result.language,
            "risk_label": result.risk_label,
            "risk_score": result.risk_score,
            "confidence": result.confidence,
            "severity": result.severity,
            "issue_count": len(result.explanations),
            "top_issue": top_issue,
            "issue_types": [item.feature.split(":")[0] for item in result.explanations],
            "top_features": [feature.model_dump() for feature in result.top_features],
            "explanations": [explanation.model_dump() for explanation in result.explanations],
            "remediation": result.remediation.model_dump(),
            "metadata": result.metadata,
            "scanned_at": stamp,
        }
        if self._collection is not None:
            self._collection.insert_one(item.copy())
        elif result.metadata["storage"] == "sqlite":
            with closing(self._connect()) as db, db:
                db.execute("INSERT INTO scans(payload) VALUES (?)", (json.dumps(item),))
        else:
            self._items.append(item)

    def page(self, offset=0, limit=25):
        store = self._storage()
        if store == "mongodb":
            return list(self._collection.find({}, {"_id": 0}).sort("scanned_at", -1)
                        .skip(offset).limit(limit))
        if store == "memory":
            return list(reversed(self._items))[offset:offset+limit]
        with closing(self._connect()) as db:
            rows = db.execute("SELECT payload FROM scans ORDER BY id DESC LIMIT ? OFFSET ?",
                              (limit, offset))
            result = [json.loads(row[0]) for row in rows]
            if len(result) < limit and self._legacy:
                count = db.execute("SELECT COUNT(*) FROM scans").fetchone()[0]
                start = max(0, offset - count)
                recent = self._legacy["summary"]["recent_alerts"]
                for entry in recent[start:start + limit - len(result)]:
                    if entry["scanned_at"] == self._legacy["latest"]["scanned_at"]:
                        result.append(self._legacy["latest"])
                    else:
                        result.append(dict(entry, metadata={"summary_only": True}, explanations=[]))
            return result

    def insights(self) -> InsightsResponse:
        items = self._load_items()
        prior = self._legacy_summary()
        previous = prior.get("total_scans", 0)
        total = len(items) + previous
        risky = prior.get("risky_count", 0) + sum(1 for item in items if item["risk_label"] == "risky")
        safe = total - risky
        score_sum = sum(item["risk_score"] for item in items) + previous * prior.get("average_risk_score", 0)
        average = round(score_sum / total, 4) if total else 0.0

        severity_counts = Counter(item["severity"] for item in items)
        language_counts = Counter(item["language"] for item in items)
        severity_counts.update(prior.get("severity_counts", {}))
        language_counts.update(prior.get("language_counts", {}))
        issue_counts = Counter(prior.get("issue_type_counts", {}))
        for item in items:
            issue_counts.update(item["issue_types"])

        recent = [item for item in reversed(items) if item["risk_label"] == "risky"][:10]
        recent.extend(item for item in prior.get("recent_alerts", []) if item["risk_label"] == "risky")
        return InsightsResponse(
            total_scans=total,
            risky_count=risky,
            safe_count=safe,
            average_risk_score=average,
            severity_counts={key: severity_counts.get(key, 0) for key in ["critical", "high", "medium", "low"]},
            language_counts=dict(language_counts),
            issue_type_counts=dict(issue_counts.most_common(8)),
            timeline=self._timeline(items),
            recent_alerts=[
                InsightAlert(
                    filename=item["filename"],
                    language=item["language"],
                    risk_score=item["risk_score"],
                    severity=item["severity"],
                    risk_label=item["risk_label"],
                    issue_count=item["issue_count"],
                    top_issue=item["top_issue"],
                    scanned_at=item["scanned_at"],
                )
                for item in recent[:10]
            ],
        )

    def _timeline(self, items: list[dict]) -> list[dict[str, int | str]]:
        by_day = {row["label"]: Counter({k: v for k, v in row.items() if k != "label"})
                  for row in self._legacy_summary().get("timeline", [])}
        for item in items:
            label = item["scanned_at"][:10]
            by_day.setdefault(label, Counter()).update([item["severity"]])

        if not by_day:
            today = datetime.now(timezone.utc).date().isoformat()
            return [{"label": today, "critical": 0, "high": 0, "medium": 0, "low": 0}]

        labels = sorted(by_day)[-7:]
        return [
            {
                "label": label,
                "critical": by_day[label].get("critical", 0),
                "high": by_day[label].get("high", 0),
                "medium": by_day[label].get("medium", 0),
                "low": by_day[label].get("low", 0),
            }
            for label in labels
        ]

    def storage_status(self) -> dict[str, str | bool]:
        collection = self._mongo_collection()
        settings = get_settings()
        return {
            "mongo_enabled": bool(settings.mongodb_uri),
            "mongo_connected": collection is not None,
            "database": settings.mongodb_database,
            "collection": settings.mongodb_scan_collection,
            "fallback": "memory" if os.getenv("VERCEL") else "sqlite",
            "active": self._storage(),
        }

    def latest_scan(self) -> dict | None:
        rows = self.page(limit=1)
        return rows[0] if rows else None

    def _load_items(self) -> list[dict]:
        store = self._storage()
        if store == "memory":
            return list(self._items)
        # Aggregate only the fields required for insights, not report bodies.
        fields = ("filename", "language", "risk_label", "risk_score", "severity",
                  "scanned_at", "issue_count", "top_issue", "issue_types")
        if store == "mongodb":
            return list(self._collection.find({}, {k: 1 for k in fields}).sort("scanned_at", 1))
        columns = ", ".join(f"json_extract(payload, '$.{key}')" for key in fields)
        with closing(self._connect()) as db:
            items = []
            for row in db.execute(f"SELECT {columns} FROM scans ORDER BY id"):
                item = dict(zip(fields, row))
                item["issue_types"] = json.loads(item["issue_types"])
                items.append(item)
            return items

    def _mongo_collection(self):
        with self._lock:
            return self._init_mongo()

    def _init_mongo(self):
        if self._mongo_checked:
            return self._collection

        self._mongo_checked = True
        settings = get_settings()
        if not settings.mongodb_uri or os.getenv("ZEROGUARD_HISTORY_DB") or self._legacy or self.path.exists():
            return None

        try:
            from pymongo import MongoClient

            client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=settings.mongodb_timeout_ms)
            client.admin.command("ping")
            collection = client[settings.mongodb_database][settings.mongodb_scan_collection]
            collection.create_index("scanned_at")
            collection.create_index("severity")
            collection.create_index("risk_label")
            self._collection = collection
        except Exception:
            self._collection = None
        return self._collection


scan_history = ScanHistory()
