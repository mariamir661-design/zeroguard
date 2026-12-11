from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class PatternHit:
    key: str
    title: str
    severity: str
    line: int | None
    evidence: str
    recommendation: str
    weight: float


@dataclass
class CodeFeatures:
    parse_error: str | None = None
    line_count: int = 0
    node_count: int = 0
    max_depth: int = 0
    function_count: int = 0
    branch_count: int = 0
    loop_count: int = 0
    exception_handler_count: int = 0
    import_count: int = 0
    call_count: int = 0
    dangerous_call_count: int = 0
    input_call_count: int = 0
    hardcoded_secret_count: int = 0
    network_or_file_count: int = 0
    broad_exception_count: int = 0
    assert_count: int = 0
    eval_like_count: int = 0
    sql_pattern_count: int = 0
    complexity_score: float = 0.0
    pattern_hits: list[PatternHit] = field(default_factory=list)

    def as_numeric_dict(self) -> dict[str, float]:
        return {
            "parse_error": 1.0 if self.parse_error else 0.0,
            "line_count": float(self.line_count),
            "node_count": float(self.node_count),
            "max_depth": float(self.max_depth),
            "function_count": float(self.function_count),
            "branch_count": float(self.branch_count),
            "loop_count": float(self.loop_count),
            "exception_handler_count": float(self.exception_handler_count),
            "import_count": float(self.import_count),
            "call_count": float(self.call_count),
            "dangerous_call_count": float(self.dangerous_call_count),
            "input_call_count": float(self.input_call_count),
            "hardcoded_secret_count": float(self.hardcoded_secret_count),
            "network_or_file_count": float(self.network_or_file_count),
            "broad_exception_count": float(self.broad_exception_count),
            "assert_count": float(self.assert_count),
            "eval_like_count": float(self.eval_like_count),
            "sql_pattern_count": float(self.sql_pattern_count),
            "complexity_score": float(self.complexity_score),
        }


DANGEROUS_CALLS = {
    "eval": ("Code execution", "Avoid eval; parse expected values explicitly.", 0.22),
    "exec": ("Code execution", "Avoid exec; use safe dispatch tables or validated parsers.", 0.24),
    "compile": ("Dynamic compilation", "Avoid compiling untrusted strings.", 0.16),
    "os.system": ("Shell command execution", "Use subprocess with argument lists and strict allowlists.", 0.24),
    "subprocess.call": ("Process execution", "Use subprocess.run with shell=False and validated arguments.", 0.2),
    "subprocess.Popen": ("Process execution", "Use subprocess.run with shell=False and validated arguments.", 0.2),
    "pickle.load": ("Unsafe deserialization", "Use JSON or signed data formats for untrusted input.", 0.22),
    "pickle.loads": ("Unsafe deserialization", "Use JSON or signed data formats for untrusted input.", 0.22),
    "yaml.load": ("Unsafe YAML parsing", "Use yaml.safe_load for untrusted YAML.", 0.18),
}

SECRET_RE = re.compile(
    r"(?i)(api[_-]?key|secret|password|passwd|token)\s*=\s*['\"][^'\"]{6,}['\"]"
)
SQL_RE = re.compile(r"(?i)(select|insert|update|delete)\s+.+\s+\+|f['\"].*(select|insert|update|delete)")
GENERIC_DANGEROUS_PATTERNS = [
    (
        re.compile(r"\b(strcpy|gets|strcat)\s*\("),
        "unsafe_c_string_copy",
        "Unsafe C string operation",
        "critical",
        "A C string/memory function without bounds checking can cause buffer overflow.",
        "Use bounded alternatives such as snprintf, fgets, strlcpy, or explicit length checks.",
        0.26,
    ),
    (
        re.compile(r"\bsprintf\s*\("),
        "unsafe_format_write",
        "Unsafe formatted write",
        "high",
        "sprintf writes into a buffer without receiving the buffer size.",
        "Use snprintf with the destination buffer size.",
        0.18,
    ),
    (
        re.compile(r"\bprintf\s*\(\s*[A-Za-z_][A-Za-z0-9_]*\s*\)"),
        "format_string",
        "Possible format string vulnerability",
        "high",
        "A variable appears to be used as the printf format string.",
        "Use a constant format string such as printf(\"%s\", value).",
        0.17,
    ),
    (
        re.compile(r"\b(system|popen)\s*\("),
        "command_injection",
        "Command execution risk",
        "critical",
        "Code invokes a shell command API that can become injectable.",
        "Avoid shell execution or strictly allowlist command arguments.",
        0.25,
    ),
    (
        re.compile(r"\beval\s*\("),
        "code_injection",
        "Dynamic code execution",
        "critical",
        "eval executes dynamically supplied code.",
        "Replace eval with explicit parsing or a safe dispatch table.",
        0.24,
    ),
    (
        re.compile(r"\b(mysql_query|mysqli_query)\s*\("),
        "sql_api_risk",
        "SQL query execution risk",
        "high",
        "Raw SQL execution APIs are often vulnerable when mixed with user input.",
        "Use prepared statements and parameter binding.",
        0.2,
    ),
    (
        re.compile(r"\.run\s*\([^)]*\bdebug\s*=\s*True\b", re.IGNORECASE),
        "flask_debug_mode",
        "Flask debug mode enabled",
        "high",
        "The Flask application is configured with debug mode enabled, which can expose an interactive debugger and sensitive tracebacks.",
        "Disable debug mode in production and run Flask behind a production WSGI server.",
        0.2,
    ),
    (
        re.compile(r"\$_(GET|POST|REQUEST)\b"),
        "php_unsanitized_input",
        "PHP request input",
        "medium",
        "Direct request input was detected.",
        "Validate and sanitize request values before using them.",
        0.1,
    ),
    (
        re.compile(r"(?i)\basync\s+def\s+\w*(login|auth|authenticate|verify_otp|otp|token|password)\w*\s*\("),
        "auth_sensitive_entrypoint",
        "Authentication-sensitive entry point",
        "medium",
        "An authentication, OTP, token, or password-related async endpoint was detected.",
        "Require explicit failure handling, rate limiting, audit logging, and token/session issuance checks.",
        0.11,
    ),
    (
        re.compile(r"(?i)(?<!async\s)\bdef\s+\w*(login|auth|authenticate|verify_otp|otp|token|password)\w*\s*\("),
        "auth_sensitive_entrypoint",
        "Authentication-sensitive entry point",
        "medium",
        "An authentication, OTP, token, or password-related function was detected.",
        "Require explicit failure handling, rate limiting, audit logging, and token/session issuance checks.",
        0.11,
    ),
    (
        re.compile(r"(?i)\b(success\s*=\s*True|['\"]success['\"]\s*:\s*True)"),
        "auth_success_response",
        "Authentication success response",
        "high",
        "The code appears to construct a successful authentication response.",
        "Ensure success is returned only after verified credentials/OTP, active account checks, token issuance, and audit logging.",
        0.17,
    ),
    (
        re.compile(r"(?i)\bverify_otp\s*\(|\bauthenticate\s*\(|\blogin\s*\("),
        "auth_verification_call",
        "Authentication verification call",
        "medium",
        "The code delegates an authentication or OTP verification decision to another service.",
        "Validate the returned object defensively, reject missing/ambiguous status fields, and avoid fail-open control flow.",
        0.12,
    ),
    (
        re.compile(r"(?i)\bif\s+not\s+.+\[['\"]success['\"]\]"),
        "auth_fail_open_guard",
        "Authentication status guard",
        "medium",
        "The code branches on a success flag from an authentication result.",
        "Use typed results, handle missing keys safely, and make the default path fail closed.",
        0.1,
    ),
    (
        re.compile(r"(?i)jwt\.decode\s*\([^)]*(verify\s*=\s*False|options\s*=\s*\{[^}]*verify_signature[^}]*False)"),
        "jwt_signature_disabled",
        "JWT signature verification disabled",
        "critical",
        "JWT decoding appears to disable signature verification.",
        "Always verify JWT signatures, issuer, audience, expiry, and allowed algorithms.",
        0.28,
    ),
]


def extract_features(code: str, language: str = "python") -> CodeFeatures:
    features = CodeFeatures(line_count=len(code.splitlines()) or 1)
    _detect_regex_patterns(code, features)
    _detect_generic_patterns(code, features)

    if language != "python":
        features.complexity_score = _generic_complexity(code, features)
        return features

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        features.parse_error = f"Syntax error at line {exc.lineno}: {exc.msg}"
        features.pattern_hits.append(
            PatternHit(
                key="parse_error",
                title="Code could not be parsed",
                severity="medium",
                line=exc.lineno,
                evidence=features.parse_error,
                recommendation="Fix syntax errors before relying on automated risk scoring.",
                weight=0.1,
            )
        )
        return features

    visitor = _FeatureVisitor()
    visitor.visit(tree)

    features.node_count = sum(1 for _ in ast.walk(tree))
    features.max_depth = _max_ast_depth(tree)
    features.function_count = visitor.function_count
    features.branch_count = visitor.branch_count
    features.loop_count = visitor.loop_count
    features.exception_handler_count = visitor.exception_handler_count
    features.import_count = visitor.import_count
    features.call_count = visitor.call_count
    features.dangerous_call_count = visitor.dangerous_call_count
    features.input_call_count = visitor.input_call_count
    features.network_or_file_count = visitor.network_or_file_count
    features.broad_exception_count = visitor.broad_exception_count
    features.assert_count = visitor.assert_count
    features.eval_like_count = visitor.eval_like_count
    features.pattern_hits.extend(visitor.pattern_hits)
    features.complexity_score = _complexity(features)
    return features


def _detect_regex_patterns(code: str, features: CodeFeatures) -> None:
    for match in SECRET_RE.finditer(code):
        features.hardcoded_secret_count += 1
        features.pattern_hits.append(
            PatternHit(
                key="hardcoded_secret",
                title="Hardcoded secret",
                severity="high",
                line=code[: match.start()].count("\n") + 1,
                evidence="Credential-like value is assigned directly in source code.",
                recommendation="Move secrets to environment variables or a managed secret vault.",
                weight=0.2,
            )
        )

    for match in SQL_RE.finditer(code):
        features.sql_pattern_count += 1
        features.pattern_hits.append(
            PatternHit(
                key="sql_injection_pattern",
                title="Possible SQL injection",
                severity="critical",
                line=code[: match.start()].count("\n") + 1,
                evidence="SQL text appears to be built with string concatenation or interpolation.",
                recommendation="Use parameterized queries and avoid mixing user input into SQL strings.",
                weight=0.24,
            )
        )


def _detect_generic_patterns(code: str, features: CodeFeatures) -> None:
    for pattern, key, title, severity, evidence, recommendation, weight in GENERIC_DANGEROUS_PATTERNS:
        for match in pattern.finditer(code):
            if key in {"unsafe_c_string_copy", "unsafe_format_write", "format_string", "command_injection", "code_injection", "sql_api_risk"}:
                features.dangerous_call_count += 1
            features.pattern_hits.append(
                PatternHit(
                    key=key,
                    title=title,
                    severity=severity,
                    line=code[: match.start()].count("\n") + 1,
                    evidence=evidence,
                    recommendation=recommendation,
                    weight=weight,
                )
            )


def _generic_complexity(code: str, features: CodeFeatures) -> float:
    branch_tokens = len(re.findall(r"\b(if|else if|switch|case|for|while|catch)\b", code))
    call_tokens = len(re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\s*\(", code))
    features.branch_count = branch_tokens
    features.call_count = call_tokens
    features.max_depth = _brace_depth(code)
    raw = 1 + branch_tokens + max(0, features.max_depth - 3) * 0.5 + min(call_tokens, 20) * 0.08
    return round(raw, 3)


def _brace_depth(code: str) -> int:
    depth = 0
    max_depth = 0
    for char in code:
        if char == "{":
            depth += 1
            max_depth = max(max_depth, depth)
        elif char == "}":
            depth = max(0, depth - 1)
    return max_depth


class _FeatureVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.function_count = 0
        self.branch_count = 0
        self.loop_count = 0
        self.exception_handler_count = 0
        self.import_count = 0
        self.call_count = 0
        self.dangerous_call_count = 0
        self.input_call_count = 0
        self.network_or_file_count = 0
        self.broad_exception_count = 0
        self.assert_count = 0
        self.eval_like_count = 0
        self.pattern_hits: list[PatternHit] = []

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.function_count += 1
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self.function_count += 1
        self.generic_visit(node)

    def visit_If(self, node: ast.If) -> None:
        self.branch_count += 1
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        self.loop_count += 1
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        self.loop_count += 1
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        self.exception_handler_count += 1
        if node.type is None or (isinstance(node.type, ast.Name) and node.type.id == "Exception"):
            self.broad_exception_count += 1
            self.pattern_hits.append(
                PatternHit(
                    key="broad_exception",
                    title="Broad exception handling",
                    severity="medium",
                    line=node.lineno,
                    evidence="A broad exception handler can hide security failures.",
                    recommendation="Catch specific exception types and log security-relevant failures.",
                    weight=0.09,
                )
            )
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        self.import_count += len(node.names)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        self.import_count += len(node.names)
        self.generic_visit(node)

    def visit_Assert(self, node: ast.Assert) -> None:
        self.assert_count += 1
        self.pattern_hits.append(
            PatternHit(
                key="assert_security",
                title="Assert used for runtime validation",
                severity="medium",
                line=node.lineno,
                evidence="Assertions can be disabled with Python optimization flags.",
                recommendation="Use explicit validation and raise concrete exceptions.",
                weight=0.08,
            )
        )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        self.call_count += 1
        call_name = _call_name(node.func)

        if call_name in {"input"}:
            self.input_call_count += 1

        if call_name in {"open", "requests.get", "requests.post", "urllib.request.urlopen"}:
            self.network_or_file_count += 1

        if call_name in DANGEROUS_CALLS:
            title, recommendation, weight = DANGEROUS_CALLS[call_name]
            self.dangerous_call_count += 1
            if call_name in {"eval", "exec", "compile"}:
                self.eval_like_count += 1
            self.pattern_hits.append(
                PatternHit(
                    key=f"dangerous_call:{call_name}",
                    title=title,
                    severity="critical" if weight >= 0.22 else "high",
                    line=node.lineno,
                    evidence=f"Call to `{call_name}` can become exploitable with untrusted input.",
                    recommendation=recommendation,
                    weight=weight,
                )
            )

        if call_name == "subprocess.run":
            for keyword in node.keywords:
                if keyword.arg == "shell" and isinstance(keyword.value, ast.Constant) and keyword.value.value is True:
                    self.dangerous_call_count += 1
                    self.pattern_hits.append(
                        PatternHit(
                            key="dangerous_call:subprocess.run.shell",
                            title="Shell-enabled subprocess",
                            severity="critical",
                            line=node.lineno,
                            evidence="subprocess.run is called with shell=True.",
                            recommendation="Pass arguments as a list and keep shell=False.",
                            weight=0.24,
                        )
                    )

        self.generic_visit(node)


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _call_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


def _max_ast_depth(node: ast.AST, depth: int = 0) -> int:
    child_depths = [_max_ast_depth(child, depth + 1) for child in ast.iter_child_nodes(node)]
    return max(child_depths, default=depth)


def _complexity(features: CodeFeatures) -> float:
    raw = (
        1
        + features.branch_count
        + features.loop_count
        + features.exception_handler_count
        + math.log1p(features.call_count)
        + max(0, features.max_depth - 8) * 0.25
    )
    return round(raw, 3)
