"""Ariel reading how she is made: her own repository, read-only (the my_code tool).

She can list it, read a file (in pieces for long ones) and search it. Limits, in code:
- only inside the repository, and only its own folders (code, character, docs, deploy, tests, bench);
- never hidden folders, environments or caches, never anything that looks like a secret;
- text only, and nothing is ever written.
Secrets and memories aren't in the repository at all (they live in ~/ariel-data), so this can't reach them.
"""

import re
from pathlib import Path

from ariel.config import REPO

FOLDERS = ("src", "persona", "docs", "deploy", "tests", "bench")
TOP_FILES = ("README.md", "CHANGELOG.md", "pyproject.toml")
TEXT = {".py", ".md", ".js", ".mjs", ".html", ".css", ".toml", ".plist", ".json", ".txt", ".sh", ".yml",
        ".yaml", ".svg", ""}
SECRET = re.compile(r"(^\.|\.env$|\.key$|\.pem$|token|credential|secret|identity)", re.I)
SKIP_DIRS = {"__pycache__", "node_modules", ".venv", ".git", ".pytest_cache"}
READ_LIMIT = 24000   # characters per read; longer files continue with start_line
MAX_HITS = 40


class CodeError(ValueError):
    pass


def files(root: Path = REPO) -> list[str]:
    """Every file Ariel may read, as repository paths."""
    out = [f for f in TOP_FILES if (root / f).is_file()]
    for folder in FOLDERS:
        for p in sorted((root / folder).rglob("*")):
            rel = p.relative_to(root)
            if p.is_file() and allowed(rel):
                out.append(rel.as_posix())
    return out


def allowed(rel: Path) -> bool:
    parts = rel.parts
    if not parts or any(x in SKIP_DIRS or x.startswith(".") for x in parts[:-1]):
        return False
    if len(parts) == 1:
        return parts[0] in TOP_FILES
    return parts[0] in FOLDERS and rel.suffix.lower() in TEXT and not SECRET.search(rel.name)


def resolve(path: str, root: Path = REPO) -> Path:
    rel = Path(str(path).strip().lstrip("/").replace("\\", "/"))
    full = (root / rel).resolve()
    if root.resolve() not in full.parents or not allowed(full.relative_to(root.resolve())):
        raise CodeError(f"'{path}' isn't one of your files. Use action 'list' to see them.")
    if not full.is_file():
        raise CodeError(f"There's no file '{path}'. Use action 'list' to see them.")
    return full


def listing(root: Path = REPO) -> str:
    found = files(root)
    lines = [f"Your repository ({len(found)} files, read-only):"]
    for f in found:
        size = (root / f).stat().st_size
        lines.append(f"{f}  ({size // 1024 or 1} KB)" if size >= 1024 else f"{f}  ({size} B)")
    return "\n".join(lines)


def read(path: str, start_line: int = 1, root: Path = REPO) -> str:
    full = resolve(path, root)
    lines = full.read_text(encoding="utf-8", errors="replace").splitlines()
    start = max(1, int(start_line or 1))
    out, size = [], 0
    for n in range(start - 1, len(lines)):
        row = f"{n + 1:>5}  {lines[n]}"
        if size + len(row) > READ_LIMIT and out:
            break
        out.append(row)
        size += len(row) + 1
    rel = full.relative_to(root.resolve()).as_posix()
    head = f"{rel}, lines {start}–{start + len(out) - 1} of {len(lines)}"
    tail = f"\n[… continues: read again with start_line {start + len(out)}]" if start + len(out) <= len(lines) else ""
    return head + "\n" + "\n".join(out) + tail


def search(query: str, root: Path = REPO) -> str:
    query = str(query or "").strip()
    if not query:
        raise CodeError("Give a word or phrase to search for.")
    try:
        pattern = re.compile(query, re.I)
    except re.error:
        pattern = re.compile(re.escape(query), re.I)
    hits = []
    for f in files(root):
        for i, line in enumerate((root / f).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{f}:{i}  {line.strip()[:160]}")
                if len(hits) >= MAX_HITS:
                    return "\n".join(hits) + f"\n[… more than {MAX_HITS} matches: search more precisely]"
    return "\n".join(hits) or f"Nothing matches '{query}' in your files."
