from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

PATTERNS = [
    "get_duckdb_connection",
    "app.db.duckdb",
    "import duckdb",
    "duckdb.",
]

IGNORE_PARTS = {
    "__pycache__",
    ".venv",
    "node_modules",
}


def should_ignore(path: Path) -> bool:
    return any(part in IGNORE_PARTS for part in path.parts)


def classify(path: Path) -> str:
    text = str(path)

    if "/app/api/" in text or "\\app\\api\\" in text:
        return "API_ROUTE_RISK"

    if "/app/services/" in text or "\\app\\services\\" in text:
        return "SERVICE_RISK"

    if "/app/db/repos/" in text or "\\app\\db\\repos\\" in text:
        return "REPO_RISK"

    if "/scripts/" in text or "\\scripts\\" in text:
        return "OFFLINE_SCRIPT"

    return "OTHER"


def main() -> None:
    hits = []

    for path in ROOT.rglob("*.py"):
        if should_ignore(path):
            continue

        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        lines = content.splitlines()

        for line_no, line in enumerate(lines, start=1):
            if any(pattern in line for pattern in PATTERNS):
                hits.append((classify(path), path.relative_to(ROOT), line_no, line.strip()))

    risk_order = {
        "API_ROUTE_RISK": 0,
        "SERVICE_RISK": 1,
        "REPO_RISK": 2,
        "OTHER": 3,
        "OFFLINE_SCRIPT": 4,
    }

    hits.sort(key=lambda item: (risk_order.get(item[0], 99), str(item[1]), item[2]))

    for kind, path, line_no, line in hits:
        print(f"[{kind}] {path}:{line_no}: {line}")


if __name__ == "__main__":
    main()
