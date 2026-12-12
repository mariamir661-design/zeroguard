"""Conservative checks for common calculation mistakes. Never execute submitted text."""
import ast
import re

from app.services.features import PatternHit

MONEY = re.compile(r"pay|settle|refund|charge|invoice|balance|amount|debit|credit|price|total|cost|checkout|transfer", re.I)
ID = r"[A-Za-z_]\w*"
# Preserve offsets and newlines while ignoring comments and quoted text.
TOKENS = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`[^`]*`""")


def finding(key, line, evidence, fix, severity="high"):
    return PatternHit("logic:" + key, key.replace("_", " ").title(), severity,
                      line, evidence, fix, 0.50 if severity == "medium" else 0.75)


def python_checks(code):
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if fn.name.startswith("test_"):
            continue
        params = {a.arg for a in [*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs]}
        payment = re.search(r"payment|settle|refund|charge|transfer|paid|checkout", fn.name, re.I)
        for node in fn.body:
            if isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare):
                names = {n.id for n in ast.walk(node.test) if isinstance(n, ast.Name)}
                if any(MONEY.search(n) or re.search("quantity|qty|units|stock", n, re.I)
                       for n in names & params):
                    yield finding("optional_validation", node.lineno,
                                  "Optimized Python can remove this input check.",
                                  "Use an explicit condition and reject invalid values before calculation.")
            if not payment or not isinstance(node, ast.Try):
                continue
            for handler in node.handlers:
                if not handler.body:
                    continue
                last = handler.body[-1]
                if (isinstance(last, ast.Return) and isinstance(last.value, ast.Constant)
                        and last.value.value is True):
                    yield finding("payment_error_accepted", last.lineno,
                                  "The payment handler returns success after an exception.",
                                  "Leave payment pending on error and confirm settlement before reporting success.",
                                  "critical")


# Track only straight-line scalar declarations. Forget values at control-flow boundaries.
NUM = r"(?:[+-]?\d[\d_]{0,21}[lLuU]?|[A-Za-z_]\w*)"
ASSIGN = re.compile(rf"(?:(unsigned\s+int|unsigned|int|long)\s+)?({ID})\s*([+*\-]?=)\s*({NUM})(?:\s*([+*\-])\s*({NUM}))?")


def arithmetic(text, lang):
    values, types = {}, {}
    for part in re.finditer(r"(?:\A|(?<=[;{}]))[^;{}]*[;{}]", text):
        stmt = part[0][:-1].strip()
        m = ASSIGN.fullmatch(stmt)
        if part[0][-1] != ";" or not m:
            values.clear()
            types.clear()
            continue
        kind, dest, assign, left, op, right = m.groups()
        if kind:
            types[dest] = kind
        if assign != "=":
            if op:
                values.pop(dest, None)
                continue
            left, op, right = dest, assign[0], left

        def resolve(token):
            if token in values:
                return values[token]
            if not token or not re.match(r"[+-]?\d", token):
                return None
            try:
                return int(token.rstrip("lLuU").replace("_", ""))
            except ValueError:
                return None

        a, b = resolve(left), resolve(right)
        values.pop(dest, None)
        if a is None or (op and b is None):
            continue
        value = a if not op else {"+": a+b, "-": a-b, "*": a*b}[op]
        def line():
            return text.count("\n", 0, part.start() + part[0].index(stmt)) + 1
        if types.get(dest, "").startswith("unsigned") and value < 0:
            yield finding("unsigned_underflow", line(),
                          f"The mathematical result {value} wraps in unsigned storage.",
                          "Reject a deduction larger than the available amount before subtracting.")
            continue
        if lang == "java" and op:
            wide = any(types.get(x) == "long" or re.fullmatch(r"[+-]?[\d_]+[lL]", x)
                       for x in (left, right))
            bits = 64 if wide else 32
            if not -(1 << (bits-1)) <= value < (1 << (bits-1)):
                yield finding("integer_overflow", line(),
                              f"The result {value:,} exceeds the signed {bits}-bit range.",
                              "Widen operands before calculation and use checked arithmetic.")
                continue
        if op == "*" and value < 0 and MONEY.search(dest) and re.search("qty|quantity|units", stmt, re.I):
            yield finding("negative_total", line(), "The supplied quantity produces a negative total.",
                          "Validate quantity before computing a sale. Handle returns separately.")
        if abs(value) < 2**64:
            values[dest] = value


def business_checks(code, language):
    if language == "python":
        yield from python_checks(code)
        return
    text = TOKENS.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), code)
    def line(m):
        return text.count("\n", 0, m.start()) + 1

    if language in ("c", "cpp", "java"):
        yield from arithmetic(text, language)
        for m in re.finditer(r"\b(requested\w*|seatsRequested)\s*<\s*(seatsLeft|availableSeats|capacity|remainingSeats)\b", text, re.I):
            yield finding("capacity_boundary", line(m),
                          "This comparison rejects a request equal to the remaining capacity.",
                          "If exact fills are allowed, accept equality and test the last available seat.", "medium")
    if language == "javascript":
        for m in re.finditer(rf"function\s+({ID})\s*\(\s*({ID})\s*,\s*({ID})\s*\)\s*\{{\s*return\s+\2\s*\+\s*\3\s*[;}}]", text):
            if not MONEY.search(m[1]):
                continue
            # Require a call with quoted digits or fields initialized to numeric strings.
            fields = set()
            for obj in re.finditer(rf"\b({ID})\s*=\s*\{{([^{{}}]*)\}}", text):
                for field in re.finditer(rf"({ID})\s*:", obj[2]):
                    pos = obj.start(2) + field.end()
                    if re.match(r'''\s*["']\d+["']''', code[pos:]):
                        fields.add(obj[1]+"."+field[1])
            for call in re.finditer(rf"\b{m[1]}\s*\(([^()]+)\)", text):
                args = code[call.start(1):call.end(1)].split(",")
                if any(x.strip() in fields or re.fullmatch(r'''["']\d+["']''', x.strip()) for x in args):
                    yield finding("string_amounts", line(m),
                                  "Adding string amounts joins digits instead of adding cents.",
                                  "Validate and convert both amounts to integer cents before adding.")
                    break
    if language == "php":
        for m in re.finditer(r"\b(\w*refund\w*)\s*\(\s*\[\s*(\$\w+)\s*,\s*\2\s*\]", text, re.I):
            body = re.search(rf"function\s+{m[1]}\s*\([^)]*\)\s*\{{([^{{}}]*)\{{([^{{}}]*)\}}", text)
            if body and "foreach" in body[1] and "+=" in body[2] and not re.search(r"\b(if|isset|continue|array_unique|array_column)\b", body[0]):
                yield finding("duplicate_refund", line(m),
                              "The same receipt appears twice in a refund sum.",
                              "Check receipt IDs and reject duplicate refunds before adding amounts.")
