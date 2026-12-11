from __future__ import annotations

import subprocess
from pathlib import Path

from app.models.schemas import MetadataResponse


def extract_repo_metadata(repo_path: str = ".") -> MetadataResponse:
    root = Path(repo_path).resolve()
    dependency_files: list[str] = []
    dependencies: list[str] = []

    for name in ["requirements.txt", "pyproject.toml", "package.json", "pom.xml", "build.gradle"]:
        candidate = root / name
        if candidate.exists():
            dependency_files.append(str(candidate))
            dependencies.extend(_read_dependency_names(candidate))

    commit_count = _git_count(root, ["rev-list", "--count", "HEAD"])
    recent_count = _git_count(root, ["rev-list", "--count", "--since=90.days", "HEAD"])
    tracked_files = _git_count(root, ["ls-files"])
    status = "git metadata extracted" if commit_count >= 0 else "not a git repository or git unavailable"

    return MetadataResponse(
        repo_path=str(root),
        commit_count=max(0, commit_count),
        recent_commit_count=max(0, recent_count),
        tracked_files=max(0, tracked_files),
        dependency_files=dependency_files,
        dependencies=sorted(set(dep for dep in dependencies if dep))[:100],
        status=status,
    )


def _git_count(root: Path, args: list[str]) -> int:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        if args[0] == "ls-files":
            return len([line for line in result.stdout.splitlines() if line.strip()])
        return int(result.stdout.strip() or "0")
    except Exception:
        return -1


def _read_dependency_names(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if path.name == "requirements.txt":
        return [
            line.split("==")[0].split(">=")[0].split("<=")[0].strip()
            for line in text.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
    if path.name == "package.json":
        import json

        try:
            data = json.loads(text)
            deps = data.get("dependencies", {}) | data.get("devDependencies", {})
            return list(deps)
        except Exception:
            return []
    return [line.strip() for line in text.splitlines() if line.strip()[:1].isalnum()][:40]
