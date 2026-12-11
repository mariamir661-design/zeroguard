from __future__ import annotations

import math
from dataclasses import dataclass

from app.services.features import CodeFeatures


@dataclass(frozen=True)
class Prediction:
    risk_score: float
    confidence: float
    label: str
    severity: str
    contributions: dict[str, float]


class RiskPredictor:
    """Model interface for current heuristic and future trained models."""

    name = "Explainable Static-Risk Ensemble"
    mode = "offline heuristic baseline"

    def predict(self, features: CodeFeatures, risk_threshold: float) -> Prediction:
        contributions = self._contributions(features)
        raw_score = sum(contributions.values())
        score = max(0.0, min(1.0, 1 - math.exp(-raw_score)))
        score = round(score, 4)
        confidence = round(min(0.95, 0.55 + abs(score - risk_threshold) * 0.75 + len(features.pattern_hits) * 0.03), 4)

        if score >= 0.82:
            severity = "critical"
        elif score >= 0.65:
            severity = "high"
        elif score >= 0.35:
            severity = "medium"
        else:
            severity = "low"

        hit_severities = {hit.severity for hit in features.pattern_hits}
        if score >= risk_threshold and "critical" in hit_severities:
            severity = "critical"
        elif score >= risk_threshold and "high" in hit_severities and severity in {"low", "medium"}:
            severity = "high"

        return Prediction(
            risk_score=score,
            confidence=confidence,
            label="risky" if score >= risk_threshold else "safe",
            severity=severity,
            contributions=contributions,
        )

    def _contributions(self, features: CodeFeatures) -> dict[str, float]:
        pattern_score = sum(hit.weight for hit in features.pattern_hits)
        return {
            "dangerous_calls": min(0.65, features.dangerous_call_count * 0.22),
            "hardcoded_secrets": min(0.35, features.hardcoded_secret_count * 0.2),
            "sql_injection_patterns": min(0.4, features.sql_pattern_count * 0.24),
            "untrusted_input_surface": min(0.22, features.input_call_count * 0.07 + features.network_or_file_count * 0.05),
            "broad_exception_handling": min(0.2, features.broad_exception_count * 0.09),
            "assert_validation": min(0.16, features.assert_count * 0.08),
            "complexity": min(0.22, max(0.0, (features.complexity_score - 4.0) * 0.035)),
            "parse_quality": 0.1 if features.parse_error else 0.0,
            "pattern_evidence": min(0.75, pattern_score),
        }
