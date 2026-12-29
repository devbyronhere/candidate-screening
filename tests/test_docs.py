"""The docs hold together (docs/CLAUDE.md): research and decisions link both ways, every relative
link opens something, and every decision is in the index."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from screening.settings import REPO_ROOT

DOCS = REPO_ROOT / "docs"
DECISIONS = DOCS / "decisions"
NOTES = DOCS / "investigations"
_LINK = re.compile(r"\]\(([^)\s]+)\)")
_CODE = re.compile(r"```.*?```|`[^`\n]*`", re.DOTALL)  # a link inside code is an example


def _files(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob("*.md") if p.name not in ("README.md", "CLAUDE.md"))


def _linked(folder: Path, key: str) -> dict[str, set[str]]:
    """For each file in ``folder``, the names of the files its frontmatter lists under ``key``."""
    found = {}
    for path in _files(folder):
        front = yaml.safe_load(path.read_text(encoding="utf-8").split("---")[1])
        targets = [] if front[key] in (None, "none") else front[key]
        missing = [t for t in targets if not (folder / t).is_file()]
        assert not missing, f"{path.name}: {key} lists {missing}, which isn't there"
        found[path.name] = {Path(t).name for t in targets}
    return found


def test_research_and_decisions_link_both_ways():
    backed_by = _linked(DECISIONS, "backed_by")
    feeds = _linked(NOTES, "feeds_decisions")
    from_decisions = {(note, d) for d, notes in backed_by.items() for note in notes}
    from_notes = {(note, d) for note, decisions in feeds.items() for d in decisions}
    assert from_decisions - from_notes == set(), "add these decisions to the note's feeds_decisions"
    assert from_notes - from_decisions == set(), "add these notes to the decision's backed_by"


def _pages() -> list[Path]:
    pages = [*DOCS.rglob("*.md"), *(REPO_ROOT / "evals").rglob("*.md")]
    return sorted([*pages, REPO_ROOT / "README.md", REPO_ROOT / "CLAUDE.md"])


@pytest.mark.parametrize("page", _pages(), ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_every_relative_link_opens_something(page: Path):
    text = _CODE.sub("", page.read_text(encoding="utf-8"))
    targets = [t for t in _LINK.findall(text) if not re.match(r"[a-z]+:|#", t)]
    broken = [t for t in targets if not (page.parent / t.split("#")[0]).exists()]
    assert broken == []


def test_every_decision_is_in_the_index_and_the_revision_sheet():
    for index, prefix in ((DECISIONS / "README.md", ""), (DOCS / "why-we-chose.md", "decisions/")):
        text = index.read_text(encoding="utf-8")
        missing = [p.name for p in _files(DECISIONS) if f"]({prefix}{p.name}" not in text]
        assert missing == [], index.name
