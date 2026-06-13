"""Parser tests for executable Markdown documentation examples."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from sysidentpy_docs_validation import (
    MarkdownExampleError,
    parse_directive,
    parse_markdown,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_parse_markdown_blocks_and_directives(tmp_path: Path) -> None:
    """Parse fenced code blocks and attach one marker to the next block."""
    path = tmp_path / "example.md"
    path.write_text(
        """---
title: Example
---
<!-- sysidentpy-doc: profile=full requires=network timeout=120 -->
``` python
value = 1
```
```console
python -m pip install sysidentpy
```
""",
        encoding="utf-8",
    )

    blocks = parse_markdown(path)

    assert len(blocks) == 2
    assert blocks[0].language == "python"
    assert blocks[0].python_index == 1
    assert blocks[0].directives == {
        "profile": "full",
        "requires": ["network"],
        "timeout": 120,
    }
    assert blocks[1].language == "console"
    assert blocks[1].python_index is None


def test_parse_markdown_rejects_unclosed_fence(tmp_path: Path) -> None:
    """Unclosed fenced blocks fail with the source line."""
    path = tmp_path / "broken.md"
    path.write_text("```python\nvalue = 1\n", encoding="utf-8")

    with pytest.raises(MarkdownExampleError, match="not closed"):
        parse_markdown(path)


def test_parse_directive_supports_flags_and_values() -> None:
    """Doc markers support flags and key-value pairs."""
    directive = parse_directive('skip reason="external data" requires=network,slow')

    assert directive == {
        "skip": True,
        "reason": "external data",
        "requires": ["network", "slow"],
    }


def test_parse_directive_rejects_unknown_fields(tmp_path: Path) -> None:
    """Unknown marker fields fail close to the source line."""
    path = tmp_path / "doc.md"

    with pytest.raises(MarkdownExampleError, match=f"{path}:7: unknown directive"):
        parse_directive("unknown=value", path=path, line_number=7)


def test_parse_directive_rejects_invalid_timeout(tmp_path: Path) -> None:
    """Timeout markers must be positive integers."""
    path = tmp_path / "doc.md"

    with pytest.raises(MarkdownExampleError, match="timeout"):
        parse_directive("timeout=0", path=path, line_number=3)
