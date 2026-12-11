from __future__ import annotations

from app.models.schemas import ExplanationItem, FeatureValue, Remediation
from app.services.features import CodeFeatures, PatternHit


FEATURE_DESCRIPTIONS = {
    "dangerous_call_count": "Calls that can execute code, shell commands, or deserialize unsafe data.",
    "hardcoded_secret_count": "Credential-like values stored directly in source code.",
    "sql_pattern_count": "SQL strings that appear to mix query text with dynamic values.",
    "input_call_count": "Direct user-input entry points.",
    "network_or_file_count": "File or network operations that increase attack surface.",
    "broad_exception_count": "Exception handlers that may hide security errors.",
    "assert_count": "Assertions used as runtime validation.",
    "complexity_score": "Approximate cyclomatic and structural complexity score.",
    "max_depth": "Maximum AST nesting depth.",
    "call_count": "Total function or method calls.",
}


def top_feature_values(features: CodeFeatures) -> list[FeatureValue]:
    numeric = features.as_numeric_dict()
    interesting = [
        key
        for key in FEATURE_DESCRIPTIONS
        if numeric.get(key, 0) not in {0, 0.0}
    ]
    ranked = sorted(interesting, key=lambda key: float(numeric[key]), reverse=True)
    return [
        FeatureValue(name=key, value=numeric[key], description=FEATURE_DESCRIPTIONS[key])
        for key in ranked[:8]
    ]


def build_explanations(features: CodeFeatures, contributions: dict[str, float]) -> list[ExplanationItem]:
    items: list[ExplanationItem] = []
    for hit in features.pattern_hits:
        items.append(_from_pattern_hit(hit))

    for feature, contribution in sorted(contributions.items(), key=lambda item: item[1], reverse=True):
        if contribution <= 0.001:
            continue
        if feature == "pattern_evidence" and items:
            continue
        if any(item.feature == feature for item in items):
            continue
        items.append(
            ExplanationItem(
                feature=feature,
                contribution=round(contribution, 4),
                severity=_severity_from_contribution(contribution),
                evidence=_generic_evidence(feature),
                recommendation=_generic_recommendation(feature),
            )
        )
    return items[:10]


def build_remediation(features: CodeFeatures) -> Remediation:
    keys = {hit.key for hit in features.pattern_hits}

    if any(key.startswith("dangerous_call:os.system") or "subprocess" in key for key in keys):
        return Remediation(
            summary="Command execution risk detected. Validate inputs and avoid shell interpretation.",
            patch_template="subprocess.run([allowed_command, safe_arg], check=True, shell=False)",
            secure_pattern="Use allowlisted commands, pass arguments as a list, and reject unexpected characters.",
            references=["OWASP Command Injection", "Python subprocess security considerations"],
        )

    if any(key.startswith("dangerous_call:eval") or key.startswith("dangerous_call:exec") for key in keys):
        return Remediation(
            summary="Dynamic code execution risk detected. Replace runtime execution with explicit parsing or safe dispatch.",
            patch_template="handlers = {'known_action': handle_known_action}\nhandlers[user_action]()",
            secure_pattern="Never execute raw user-controlled strings as Python code.",
            references=["OWASP Code Injection", "Python ast.literal_eval documentation"],
        )

    if "sql_injection_pattern" in keys:
        return Remediation(
            summary="Possible SQL injection pattern detected.",
            patch_template="cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))",
            secure_pattern="Use parameterized queries supplied by your database driver.",
            references=["OWASP SQL Injection Prevention Cheat Sheet"],
        )

    if "hardcoded_secret" in keys:
        return Remediation(
            summary="Hardcoded secret detected. Move credentials outside source control.",
            patch_template="api_key = os.environ['API_KEY']",
            secure_pattern="Load secrets from environment variables or a secret manager.",
            references=["OWASP Secrets Management Cheat Sheet"],
        )

    if any(key.startswith("auth_") or key.startswith("jwt_") for key in keys):
        return Remediation(
            summary="Authentication or authorization control-flow risk detected. Review the login/OTP path for fail-open behavior.",
            patch_template=(
                "if not result or result.get('success') is not True:\n"
                "    raise HTTPException(status_code=401, detail='Authentication failed')\n"
                "# issue short-lived signed token only after explicit success\n"
                "return AuthResponse(success=True, access_token=create_access_token(subject=user_id))"
            ),
            secure_pattern=(
                "Fail closed by default, handle missing/ambiguous service results, add OTP retry limits, "
                "log failed attempts, and issue tokens only after verified authentication."
            ),
            references=["OWASP Authentication Cheat Sheet", "OWASP API Security Top 10"],
        )

    if features.pattern_hits:
        first = features.pattern_hits[0]
        return Remediation(
            summary=first.recommendation,
            patch_template=None,
            secure_pattern="Apply least privilege, explicit validation, and clear error handling.",
            references=["OWASP Secure Coding Practices"],
        )

    return Remediation(
        summary="No major risky pattern was detected by the baseline model.",
        patch_template=None,
        secure_pattern="Continue using validation, parameterized APIs, dependency scanning, and code review.",
        references=["OWASP Secure Coding Practices"],
    )


def _from_pattern_hit(hit: PatternHit) -> ExplanationItem:
    location = f"line {hit.line}" if hit.line else "unknown line"
    return ExplanationItem(
        feature=hit.key,
        contribution=round(hit.weight, 4),
        severity=hit.severity,  # type: ignore[arg-type]
        evidence=f"{hit.evidence} ({location})",
        recommendation=hit.recommendation,
    )


def _severity_from_contribution(contribution: float) -> str:
    if contribution >= 0.22:
        return "critical"
    if contribution >= 0.14:
        return "high"
    if contribution >= 0.07:
        return "medium"
    return "low"


def _generic_evidence(feature: str) -> str:
    return {
        "complexity": "Higher complexity makes security review harder and increases hidden-path risk.",
        "untrusted_input_surface": "The snippet accepts input or touches external resources.",
        "pattern_evidence": "Multiple static-analysis signals contributed to the score.",
    }.get(feature, "This feature increased the model risk score.")


def _generic_recommendation(feature: str) -> str:
    return {
        "complexity": "Split complex code paths and add focused validation tests.",
        "untrusted_input_surface": "Validate, normalize, and constrain all external input before use.",
        "pattern_evidence": "Review the highlighted risky lines and apply the suggested secure patterns.",
    }.get(feature, "Review this feature and reduce exposure where practical.")
