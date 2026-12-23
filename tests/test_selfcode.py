"""my_code: Ariel reads her own repository, read-only, and nothing outside it or secret-looking."""

import pytest

from ariel import selfcode
from ariel.conversation.tools import run_tool


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "ariel"
    for path, text in {
        "README.md": "# Ariel\n", "pyproject.toml": "[project]\n",
        "src/ariel/initiative.py": "\n".join(f"line {i}" for i in range(1, 3001)),
        "src/ariel/.env": "KEY=1", "src/ariel/api_token.txt": "x", "deploy/backup-identity.txt": "AGE-SECRET",
        "src/ariel/__pycache__/x.py": "", "src/ariel/web/static/orb.png": "png",
        "persona/bible.md": "Ariel is curious.\n", "notes.md": "not a known top file",
    }.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")
    (tmp_path / "secrets.env").write_text("anthropic-api-key=sk")
    return root


def test_lists_only_her_own_text_files(repo):
    assert selfcode.files(repo) == ["README.md", "pyproject.toml", "src/ariel/initiative.py", "persona/bible.md"]


@pytest.mark.parametrize("path", ["../secrets.env", "src/../../secrets.env", "src/ariel/.env",
                                  "src/ariel/api_token.txt", "deploy/backup-identity.txt", "notes.md",
                                  "src/ariel/web/static/orb.png", "/etc/passwd", "src/ariel/missing.py"])
def test_refuses_anything_else(repo, path):
    with pytest.raises(selfcode.CodeError):
        selfcode.read(path, root=repo)


def test_reads_long_files_in_pieces(repo):
    first = selfcode.read("src/ariel/initiative.py", root=repo)
    assert first.startswith("src/ariel/initiative.py, lines 1–") and "    1  line 1" in first
    assert len(first) < selfcode.READ_LIMIT + 300 and "continues: read again with start_line" in first
    last = selfcode.read("src/ariel/initiative.py", 2990, root=repo)
    assert "lines 2990–3000 of 3000" in last and "continues" not in last


def test_search(repo):
    assert selfcode.search("curious", root=repo) == "persona/bible.md:1  Ariel is curious."
    assert selfcode.search(r"line 299\d$", root=repo).count("\n") == 9    # a regex: lines 2990–2999
    assert "more than" in selfcode.search("line", root=repo)
    assert "Nothing matches" in selfcode.search("AGE-SECRET", root=repo)   # secret files aren't searched


def test_tool_on_the_real_repository(memory):
    listed = run_tool(memory, "my_code", {"action": "list"}, 1)
    assert not listed.is_error and "src/ariel/selfcode.py" in listed.result and "persona/" in listed.result
    found = run_tool(memory, "my_code", {"action": "search", "query": "def run_tool"}, 1)
    assert "src/ariel/conversation/tools.py:" in found.result
    assert run_tool(memory, "my_code", {"action": "read", "path": "../ariel-data/secrets.env"}, 1).is_error
    assert run_tool(memory, "my_code", {"action": "write"}, 1).is_error
