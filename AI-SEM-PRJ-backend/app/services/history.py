from __future__ import annotations

from collections import Counter, deque
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from threading import Lock
from zoneinfo import ZoneInfo

from app.models.schemas import AnalysisResponse, InsightAlert, InsightsResponse


class ScanHistory:
    def __init__(self, max_items: int = 500) -> None:
        self._items: deque[dict] = deque(maxlen=max_items)
        self.max_items = max_items
        self._lock = Lock()
        self.path = Path(
            os.environ.get("ZEROGUARD_HISTORY_DB")
            or Path(__file__).resolve().parents[2] / "data" / "history.sqlite3"
        )

    @property
    def _is_ephemeral(self) -> bool:
        # Vercel's function filesystem is temporary; use memory there.
        return bool(os.getenv("VERCEL"))

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("CREATE TABLE IF NOT EXISTS scans (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        return db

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
        if self._is_ephemeral:
            self._items.append(item)
        else:
            with self._lock, closing(self._connect()) as db, db:
                db.execute("INSERT INTO scans(payload) VALUES (?)", (json.dumps(item),))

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

    def storage_status(self) -> dict[str, str | bool]:
        storage = "memory" if self._is_ephemeral else "sqlite"
        return {"storage": storage, "persistent": storage == "sqlite"}

    def latest_scan(self) -> dict | None:
        if self._is_ephemeral:
            return self._items[-1] if self._items else None
        with self._lock, closing(self._connect()) as db:
            row = db.execute("SELECT payload FROM scans ORDER BY id DESC LIMIT 1").fetchone()
        return json.loads(row[0]) if row else None

    def _load_items(self) -> list[dict]:
        if self._is_ephemeral:
            return list(self._items)
        with self._lock, closing(self._connect()) as db:
            rows = db.execute("SELECT payload FROM scans ORDER BY id").fetchall()
        return [json.loads(row[0]) for row in rows]


scan_history = ScanHistory()
