"""Rules the code must keep, checked by reading the source rather than trusting review.

- The agent and llm packages never import a web framework, the ORM or the tables
  (docs/decisions/agent-logic-independent-of-framework.md).
- Only the llm package imports the Anthropic SDK, and only store/ queries the database.
- Every setting has a reason and a decision link that exists (CLAUDE.md working rules), and
  something reads it.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from screening.settings import REPO_ROOT, Settings, read_entries

SRC = REPO_ROOT / "src" / "screening"
FRAMEWORK = ("fastapi", "starlette", "sqlmodel", "sqlalchemy", "sqladmin", "django", "alembic",
             "screening.models", "screening.db", "screening.store")  # fmt: skip


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def _modules(package: str) -> list[Path]:
    return sorted((SRC / package).rglob("*.py"))


@pytest.mark.parametrize("path", _modules("agent") + _modules("llm"), ids=lambda p: p.name)
def test_agent_and_llm_stay_free_of_web_and_database_code(path: Path):
    bad = {m for m in _imports(path) if m.startswith(FRAMEWORK)}
    assert not bad, f"{path.name} imports {bad}"


@pytest.mark.parametrize("path", sorted(SRC.rglob("*.py")), ids=lambda p: p.name)
def test_only_the_llm_package_imports_the_sdk(path: Path):
    if "llm" in path.relative_to(SRC).parts:
        return
    assert not {m for m in _imports(path) if m.startswith("anthropic")}, path.name


@pytest.mark.parametrize("path", sorted(SRC.rglob("*.py")), ids=lambda p: p.name)
def test_only_the_store_talks_to_the_orm(path: Path):
    """The scheduler, the turns and the portal go through ``store/``, so moving the database or
    the ORM touches one package. The eval runner is test tooling and reads the tables itself."""
    where = path.relative_to(SRC).parts
    if where[0] in ("store", "evals", "models.py", "db.py"):
        return
    imports = _imports(path)
    assert not {m for m in imports if m.startswith(("sqlmodel", "sqlalchemy.orm"))}, path.name
    # The lookbehind lets the browser's cookie session (``conn.session.get``) through.
    calls = re.findall(r"(?<!\.)\bsession\.(?:get|exec|execute|add|delete)\(", path.read_text())
    assert not calls, f"{path.name}: {calls}"


def test_every_setting_has_a_reason_and_an_existing_decision():
    entries = read_entries()
    for key, entry in entries.items():
        assert (REPO_ROOT / entry.decision).exists(), f"{key}: {entry.decision} missing"


# Read by the eval suite itself (evals/test_scenarios.py), not by the app.
READ_BY_THE_EVAL_SUITE = {"eval_min_replayed_runs"}


def test_every_setting_is_read_somewhere_in_the_code():
    """A setting nothing reads looks like a switch and does nothing. Its declaration and the
    start-up checks in settings.py don't count as reading it."""
    names = set(Settings.model_fields)
    read = {
        node.attr
        for path in SRC.rglob("*.py")
        if path != SRC / "settings.py"
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Attribute)
    }
    # A property in settings.py that is read counts for the settings it's built from.
    for node in ast.walk(ast.parse((SRC / "settings.py").read_text(encoding="utf-8"))):
        if isinstance(node, ast.FunctionDef) and node.name in read:
            read |= {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}
    assert names - read == READ_BY_THE_EVAL_SUITE
    suite = (REPO_ROOT / "evals" / "test_scenarios.py").read_text(encoding="utf-8")
    assert all(name in suite for name in READ_BY_THE_EVAL_SUITE)


def test_every_settings_field_is_in_config_and_nothing_extra():
    fields = {f.alias or name for name, f in Settings.model_fields.items()}
    assert set(read_entries()) == fields
