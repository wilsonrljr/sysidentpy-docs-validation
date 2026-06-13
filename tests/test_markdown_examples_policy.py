"""Policy tests for executable Markdown documentation examples."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sysidentpy_docs_validation import (
    ast_signature,
    canonical_inventory_errors,
    lint_selected_python_blocks,
    load_manifest,
    parse_markdown,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_smoke_lint_rejects_unmarked_network_imports(tmp_path: Path) -> None:
    """Network imports must be explicitly marked, even outside smoke."""
    path = tmp_path / "network.md"
    path.write_text(
        """```python
import requests
```
""",
        encoding="utf-8",
    )
    blocks = parse_markdown(path)

    assert lint_selected_python_blocks(blocks, profile="smoke") == [
        f"{path}:1: import of 'requests' must be marked with requires=network"
    ]
    assert lint_selected_python_blocks(blocks, profile="full") == [
        f"{path}:1: import of 'requests' must be marked with requires=network"
    ]


def test_network_lint_allows_marked_network_imports_in_full(tmp_path: Path) -> None:
    """Network imports pass policy once explicitly marked."""
    path = tmp_path / "network.md"
    path.write_text(
        """<!-- sysidentpy-doc: profile=full requires=network -->
```python
import requests
```
""",
        encoding="utf-8",
    )

    assert lint_selected_python_blocks(parse_markdown(path), profile="full") == []


def test_lint_rejects_shell_and_destructive_calls(tmp_path: Path) -> None:
    """Executable docs cannot call shell or destructive file helpers."""
    path = tmp_path / "dangerous.md"
    path.write_text(
        """```python
import os
os.system("echo unsafe")
```
""",
        encoding="utf-8",
    )

    errors = lint_selected_python_blocks(parse_markdown(path), profile="smoke")

    assert errors == [
        f"{path}:1: potentially dangerous call is not allowed in executable docs"
    ]


def test_ast_signature_ignores_comments() -> None:
    """Language sync compares executable Python, not translated comments."""
    english = "x = 1\n# English comment\ny = x + 1"
    portuguese = "x = 1\n# Comentario traduzido\ny = x + 1"

    assert ast_signature(english) == ast_signature(portuguese)


def test_inventory_rejects_unclassified_canonical_python_blocks(
    tmp_path: Path,
) -> None:
    """Canonical Python blocks must be classified in the manifest."""
    docs_page = tmp_path / "docs" / "en" / "example.md"
    docs_page.parent.mkdir(parents=True)
    docs_page.write_text("```python\nx = 1\n```\n", encoding="utf-8")
    manifest = _write_manifest(tmp_path, "pages: {}\n")

    errors = canonical_inventory_errors(tmp_path, load_manifest(manifest))

    assert errors == [
        f"{docs_page}: 1 Python blocks are not classified in docs/examples.yml"
    ]


def test_inventory_rejects_stale_block_counts_and_block_ids(tmp_path: Path) -> None:
    """Configured block counts and ids must match the Markdown parser."""
    docs_page = tmp_path / "docs" / "en" / "example.md"
    docs_page.parent.mkdir(parents=True)
    docs_page.write_text("```python\nx = 1\n```\n", encoding="utf-8")
    manifest = _write_manifest(
        tmp_path,
        """
pages:
  docs/en/example.md:
    expected_python_blocks: 2
    python_blocks: [1, 3]
""",
    )

    errors = canonical_inventory_errors(tmp_path, load_manifest(manifest))

    assert errors == [
        f"{docs_page}: expected 2 Python blocks, found 1",
        f"{docs_page}: configured Python blocks do not exist: [3]",
    ]


def _write_manifest(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "examples.yml"
    path.write_text(f"version: 1\n{body}", encoding="utf-8")
    return path
