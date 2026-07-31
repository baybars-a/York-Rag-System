"""Documentation links and images must resolve.

A README that references a screenshot which was never generated renders as a
broken-image icon on GitHub — the single most visible possible defect on a
portfolio repo, and one no other test would catch. This is cheap insurance: it
runs in CI and fails the build rather than the first impression.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ["README.md", "DECISIONS.md", "CONTRIBUTING.md", "docs/EVALUATION.md"]

# [text](target) — skip external URLs, anchors, and mailto.
_LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)")


def _targets(doc: Path) -> list[str]:
    out = []
    for target in _LINK.findall(doc.read_text(encoding="utf-8")):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        out.append(target.split("#")[0])
    return [t for t in out if t]


@pytest.mark.parametrize("name", DOCS)
def test_doc_links_resolve(name: str):
    doc = ROOT / name
    if not doc.exists():
        pytest.skip(f"{name} not present")
    missing = [t for t in _targets(doc) if not (doc.parent / t).resolve().exists()]
    assert not missing, f"{name} references paths that do not exist: {missing}"


def test_readme_images_exist():
    """Images specifically — a broken link is bad, a broken image is worse."""
    readme = ROOT / "README.md"
    images = re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", readme.read_text(encoding="utf-8"))
    local = [i for i in images if not i.startswith(("http://", "https://"))]
    missing = [i for i in local if not (ROOT / i).exists()]
    assert not missing, (
        f"README references missing images: {missing}. "
        "Generate them with `bash scripts/run_demo.sh` or remove the references."
    )
