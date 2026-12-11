from app.core.config import get_settings
from app.models.schemas import CodeAnalysisRequest
from app.services.analyzer import VulnerabilityAnalyzer


def test_safe_code_scores_lower_than_dangerous_code():
    analyzer = VulnerabilityAnalyzer(get_settings())

    safe = analyzer.analyze(CodeAnalysisRequest(code="def add(a, b):\n    return a + b\n"))
    dangerous = analyzer.analyze(
        CodeAnalysisRequest(code="import os\ncmd = input()\nos.system(cmd)\n")
    )

    assert safe.risk_score < dangerous.risk_score
    assert dangerous.risk_label == "risky"
    assert dangerous.explanations


def test_hardcoded_secret_has_remediation():
    analyzer = VulnerabilityAnalyzer(get_settings())
    result = analyzer.analyze(CodeAnalysisRequest(code="api_key = 'super-secret-token'\n"))

    assert result.risk_label == "risky"
    assert "secret" in result.remediation.summary.lower()


def test_c_buffer_overflow_sample_is_supported():
    analyzer = VulnerabilityAnalyzer(get_settings())
    result = analyzer.analyze(
        CodeAnalysisRequest(
            language="c",
            code="void process(char *input) { char buffer[64]; strcpy(buffer, input); }",
        )
    )

    assert result.risk_label == "risky"
    assert any("buffer" in item.evidence.lower() for item in result.explanations)


def test_auth_otp_flow_gets_line_level_explanation():
    analyzer = VulnerabilityAnalyzer(get_settings())
    result = analyzer.analyze(
        CodeAnalysisRequest(
            language="python",
            filename="patient_controller.py",
            code=(
                "async def verify_otp(self, request):\n"
                "    result = await patient_service.verify_otp(request)\n"
                "    if not result[\"success\"]:\n"
                "        return AuthResponse(success=False, message=result[\"message\"])\n"
                "    return AuthResponse(success=True, message=result[\"message\"])\n"
            ),
        )
    )

    assert result.risk_label == "risky"
    assert result.severity in {"medium", "high", "critical"}
    assert any("line" in item.evidence.lower() for item in result.explanations)
    assert "auth" in result.remediation.summary.lower()
