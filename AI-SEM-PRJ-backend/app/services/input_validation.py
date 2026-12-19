import re


INVALID_INPUT_MESSAGE = (
    "Invalid input: Please enter valid source code in one of the 6 supported languages "
    "(Python, JavaScript, Java, C, C++, or PHP)."
)

SUPPORTED_LANGUAGES = {
    "python": "python",
    "javascript": "javascript",
    "java": "java",
    "c": "c",
    "c++": "cpp",
    "cpp": "cpp",
    "php": "php",
}

_IDENTIFIER = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
_NUMBER_ONLY = re.compile(r"[\d\s.+-]+")
def normalize_language(language: str) -> str:
    """Return the canonical supported language or raise the common validation error."""
    normalized = SUPPORTED_LANGUAGES.get(str(language).strip().lower())
    if not normalized:
        raise ValueError(INVALID_INPUT_MESSAGE)
    return normalized


def validate_source_code(code: str, language: str) -> str:
    """Lightweight syntax-shape check; deliberately does not attempt full parsing."""
    language = normalize_language(language)
    if not isinstance(code, str):
        raise ValueError(INVALID_INPUT_MESSAGE)
    source = code.strip()
    if not source or _NUMBER_ONLY.fullmatch(source):
        raise ValueError(INVALID_INPUT_MESSAGE)
    identifiers = _IDENTIFIER.findall(source)
    # Reject a bare single word/letter, but preserve partial syntax such as
    # `#include<iostream>`, `x=1`, or a function call with one identifier.
    if len(identifiers) == 1 and source == identifiers[0] and not _CODE_MARKERS.search(source):
        raise ValueError(INVALID_INPUT_MESSAGE)
    return language
