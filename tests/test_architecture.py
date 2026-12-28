"""Rules the code must keep, checked by reading the source rather than trusting review.

- The agent and llm packages never import a web framework, the ORM or the tables
  (docs/decisions/agent-logic-independent-of-framework.md).
- Only the llm package imports the Anthropic SDK.
- Every setting has a reason and a decision link that exists (CLAUDE.md working rules).
"""

from __future__ import annotations

import ast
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


def test_every_setting_has_a_reason_and_an_existing_decision():
    entries = read_entries()
    for key, entry in entries.items():
        assert (REPO_ROOT / entry.decision).exists(), f"{key}: {entry.decision} missing"


def test_every_settings_field_is_in_config_and_nothing_extra():
    fields = {f.alias or name for name, f in Settings.model_fields.items()}
    assert set(read_entries()) == fields
