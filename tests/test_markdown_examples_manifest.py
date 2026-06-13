"""Manifest and assertion tests for Markdown examples."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from sysidentpy_docs_validation import (
    MarkdownExampleError,
    PageConfig,
    check_assertion,
    load_manifest,
    parse_assertion_spec,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_manifest_loads_typed_page_config_and_assertions(tmp_path: Path) -> None:
    """Manifest pages are typed while assertions stay simple specs."""
    path = _manifest_with_assertions(
        tmp_path,
        """
      - type: less_than
        target: rrse
        value: 0.01
      - type: shape_equal
        left: yhat
        right: y_valid
      - type: len_ge
        target: r
        value: 3
""",
    )

    manifest = load_manifest(path)

    assert isinstance(manifest.pages[0], PageConfig)
    assert manifest.pages[0].expected_python_blocks == 3
    assert manifest.pages[0].assertions == (
        {"type": "less_than", "target": "rrse", "value": 0.01},
        {"type": "shape_equal", "left": "yhat", "right": "y_valid"},
        {"type": "len_ge", "target": "r", "value": 3},
    )


@pytest.mark.parametrize(
    ("assertions", "match"),
    [
        ('      - "__import__(\'os\').system(\'echo unsafe\')"\n', "mapping"),
        ("      - type: expression\n        target: rrse\n", "unknown assertion"),
        (
            "      - type: less_than\n"
            "        target: model.predict(x)\n"
            "        value: 0.01\n",
            "invalid assertion reference",
        ),
        (
            "      - type: less_than\n"
            "        target: rrse\n"
            "        value: 0.01\n"
            "        unexpected: true\n",
            "unknown assertion fields",
        ),
    ],
)
def test_manifest_rejects_invalid_assertions(
    tmp_path: Path,
    assertions: str,
    match: str,
) -> None:
    """Invalid assertion schemas fail before examples are executed."""
    path = _manifest_with_assertions(tmp_path, assertions)

    with pytest.raises(MarkdownExampleError, match=match):
        load_manifest(path)


def test_manifest_rejects_unknown_page_fields(tmp_path: Path) -> None:
    """Manifest page entries fail on unknown fields."""
    path = tmp_path / "examples.yml"
    path.write_text(
        """
version: 1
pages:
  docs/en/example.md:
    unexpected: true
""",
        encoding="utf-8",
    )

    with pytest.raises(MarkdownExampleError, match="unknown field 'unexpected'"):
        load_manifest(path)


def test_manifest_requires_reason_for_non_executable_pages(tmp_path: Path) -> None:
    """Skipped and legacy pages must explain why they are not executed."""
    path = tmp_path / "examples.yml"
    path.write_text(
        """
version: 1
pages:
  docs/en/example.md:
    status: legacy
    expected_python_blocks: 1
""",
        encoding="utf-8",
    )

    with pytest.raises(MarkdownExampleError, match="reason is required"):
        load_manifest(path)


def test_manifest_rejects_invalid_expected_block_count(tmp_path: Path) -> None:
    """Expected block counts must be explicit non-negative integers."""
    path = tmp_path / "examples.yml"
    path.write_text(
        """
version: 1
pages:
  docs/en/example.md:
    expected_python_blocks: -1
""",
        encoding="utf-8",
    )

    with pytest.raises(MarkdownExampleError, match="expected_python_blocks"):
        load_manifest(path)


def test_assertions_can_be_checked_without_expression_evaluation() -> None:
    """Assertion checks use safe reference resolution, not Python expressions."""

    class ArrayLike:
        def __init__(self, shape: tuple[int, int]) -> None:
            self.shape = shape

    namespace = {
        "rrse": 0.001,
        "yhat": ArrayLike((10, 1)),
        "y_valid": ArrayLike((10, 1)),
        "r": [1, 2, 3],
    }
    assertions = [
        parse_assertion_spec(
            {"type": "less_than", "target": "rrse", "value": 0.01},
            "test",
        ),
        parse_assertion_spec(
            {"type": "shape_equal", "left": "yhat.shape", "right": "y_valid.shape"},
            "test",
        ),
        parse_assertion_spec({"type": "len_ge", "target": "r", "value": 3}, "test"),
    ]

    assert [check_assertion(assertion, namespace) for assertion in assertions] == [
        None,
        None,
        None,
    ]


def _manifest_with_assertions(tmp_path: Path, assertions: str) -> Path:
    path = tmp_path / "examples.yml"
    path.write_text(
        f"""
version: 1
pages:
  docs/en/example.md:
    expected_python_blocks: 3
    assertions:
{assertions}
""",
        encoding="utf-8",
    )
    return path
