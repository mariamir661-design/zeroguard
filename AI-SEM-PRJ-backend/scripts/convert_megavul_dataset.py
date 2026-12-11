from __future__ import annotations

import argparse
import json
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any


DEFAULT_ARCHIVE = Path(r"C:\Users\AK\Downloads\archive (2).zip")
DEFAULT_OUTPUT = Path("data/datasets/megavul_full_normalized.jsonl")


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert MegaVul zip contents into ZeroGuard JSONL format.")
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--limit", type=int, default=0, help="Optional debug limit per source file. 0 means full dataset.")
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    stats = Counter()
    language_counts = Counter()

    with zipfile.ZipFile(args.archive) as archive, args.output.open("w", encoding="utf-8") as handle:
        stats.update(_write_records(
            archive=archive,
            member="megavul/c_cpp/megavul_simple.json",
            language="cpp",
            source="MegaVul C/C++",
            handle=handle,
            language_counts=language_counts,
            limit=args.limit,
        ))
        stats.update(_write_records(
            archive=archive,
            member="megavul/java/megavul.json",
            language="java",
            source="MegaVul Java",
            handle=handle,
            language_counts=language_counts,
            limit=args.limit,
        ))

    summary = {
        "archive": str(args.archive),
        "normalized_path": str(args.output),
        "total": stats["total"],
        "vulnerable": stats["vulnerable"],
        "safe": stats["safe"],
        "languages": dict(language_counts),
        "sources": {
            "MegaVul C/C++": stats["MegaVul C/C++"],
            "MegaVul Java": stats["MegaVul Java"],
        },
    }
    summary_path = args.output.with_suffix(".summary.json")
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


def _write_records(
    archive: zipfile.ZipFile,
    member: str,
    language: str,
    source: str,
    handle: Any,
    language_counts: Counter,
    limit: int,
) -> Counter:
    stats = Counter()
    with archive.open(member) as raw:
        records = json.load(raw)

    for row in records:
        code = _pick_code(row)
        if not code:
            continue
        label = 1 if row.get("is_vul") is True else 0
        item = {
            "code": code,
            "language": language,
            "label": label,
            "cwe": _pick_cwe(row),
            "source": source,
            "cve": row.get("cve_id"),
            "git_url": row.get("git_url"),
        }
        handle.write(json.dumps(item, ensure_ascii=False) + "\n")
        stats["total"] += 1
        stats["vulnerable" if label else "safe"] += 1
        stats[source] += 1
        language_counts[language] += 1
        if limit and stats[source] >= limit:
            break
    return stats


def _pick_code(row: dict[str, Any]) -> str:
    if row.get("is_vul") is True:
        code = row.get("func_before") or row.get("vul_func") or row.get("func")
    else:
        code = row.get("func") or row.get("func_after")
    return str(code or "").strip()


def _pick_cwe(row: dict[str, Any]) -> str | None:
    cwe = row.get("cwe_ids") or row.get("cwe_id") or row.get("cwe")
    if isinstance(cwe, list):
        return ",".join(str(item) for item in cwe)
    return str(cwe) if cwe else None


if __name__ == "__main__":
    main()
