from __future__ import annotations

from collections import Counter, deque
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from app.core.config import get_settings
from app.models.schemas import AnalysisResponse, InsightAlert, InsightsResponse


class ScanHistory:
    def __init__(self, max_items: int = 500) -> None:
        self._items: deque[dict] = deque(maxlen=max_items)
        self.max_items = max_items
        self._collection: Any | None = None
        self._mongo_checked = False
        self._mongo_error: str | None = None

    def record(self, result: AnalysisResponse) -> None:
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
            "scanned_at": datetime.now(timezone.utc).isoformat(),
        }
        self._items.append(item)
        collection = self._mongo_collection()
        if collection is not None:
            try:
                collection.insert_one(item.copy())
            except Exception as exc:
                self._collection = None
                self._mongo_error = type(exc).__name__

    def insights(self) -> InsightsResponse:
        items = self._load_items()
        total = len(items)
        risky = sum(1 for item in items if item["risk_label"] == "risky")
        safe = total - risky
        average = round(sum(item["risk_score"] for item in items) / total, 4) if total else 0.0

        severity_counts = Counter(item["severity"] for item in items)
        language_counts = Counter(item["language"] for item in items)
        issue_counts: Counter[str] = Counter()
        for item in items:
            issue_counts.update(item["issue_types"])

        return InsightsResponse(
            total_scans=total,
            daily_scans=self._daily_scan_count(items),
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
                for item in reversed(items[-10:])
            ],
        )

    def _daily_scan_count(self, items: list[dict]) -> int:
        local_tz = ZoneInfo("Asia/Karachi")
        today = datetime.now(local_tz).date()
        start_local = datetime.combine(today, datetime.min.time(), tzinfo=local_tz)
        end_local = start_local + timedelta(days=1)
        start_utc = start_local.astimezone(timezone.utc).isoformat()
        end_utc = end_local.astimezone(timezone.utc).isoformat()

        collection = self._mongo_collection()
        if collection is not None:
            try:
                return int(collection.count_documents({"scanned_at": {"$gte": start_utc, "$lt": end_utc}}))
            except Exception as exc:
                self._collection = None
                self._mongo_error = type(exc).__name__

        return sum(
            1
            for item in items
            if datetime.fromisoformat(item["scanned_at"].replace("Z", "+00:00")).astimezone(local_tz).date() == today
        )

    def _timeline(self, items: list[dict]) -> list[dict[str, int | str]]:
        by_day: dict[str, Counter[str]] = {}
        for item in items:
            label = datetime.fromisoformat(item["scanned_at"].replace("Z", "+00:00")).astimezone(
                ZoneInfo("Asia/Karachi")
            ).date().isoformat()
            by_day.setdefault(label, Counter()).update([item["severity"]])

        if not by_day:
            today = datetime.now(ZoneInfo("Asia/Karachi")).date().isoformat()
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

    def storage_status(self) -> dict[str, str | bool | None]:
        collection = self._mongo_collection()
        settings = get_settings()
        return {
            "mongo_enabled": bool(settings.mongodb_uri),
            "mongo_connected": collection is not None,
            "mongo_error": self._mongo_error,
            "database": settings.mongodb_database,
            "collection": settings.mongodb_scan_collection,
            "fallback": "memory",
        }

    def latest_scan(self) -> dict | None:
        collection = self._mongo_collection()
        if collection is not None:
            try:
                return collection.find_one({}, {"_id": 0}, sort=[("scanned_at", -1)])
            except Exception as exc:
                self._collection = None
                self._mongo_error = type(exc).__name__
        return self._items[-1] if self._items else None

    def _load_items(self) -> list[dict]:
        collection = self._mongo_collection()
        if collection is None:
            return list(self._items)

        try:
            docs = list(
                collection.find({}, {"_id": 0})
                .sort("scanned_at", -1)
                .limit(self.max_items)
            )
            return list(reversed(docs))
        except Exception as exc:
            self._collection = None
            self._mongo_error = type(exc).__name__
            return list(self._items)

    def _mongo_collection(self) -> Any | None:
        if self._mongo_checked:
            return self._collection

        self._mongo_checked = True
        settings = get_settings()
        if not settings.mongodb_uri:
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
        except Exception as exc:
            self._collection = None
            self._mongo_error = type(exc).__name__
        else:
            self._mongo_error = None
        return self._collection


scan_history = ScanHistory()
