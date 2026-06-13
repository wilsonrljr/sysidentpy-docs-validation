"""Execution tests for selected Markdown examples."""

from __future__ import annotations

from pathlib import Path

import pytest

from sysidentpy_docs_validation import (
    ExecutionPage,
    MarkdownExampleError,
    execute_page,
    execution,
    parse_markdown,
    split_reset_groups,
)
from sysidentpy_docs_validation import (
    _runner as runner,
)


def test_reset_marker_splits_execution_groups(tmp_path: Path) -> None:
    """A reset marker starts a new execution namespace."""
    path = tmp_path / "reset.md"
    path.write_text(
        """```python
value = 1
```
<!-- sysidentpy-doc: reset -->
```python
value = 2
```
""",
        encoding="utf-8",
    )

    groups = split_reset_groups(parse_markdown(path))

    assert len(groups) == 2
    assert groups[0][0].source == "value = 1"
    assert groups[1][0].source == "value = 2"


def test_declarative_assertions_execute(tmp_path: Path) -> None:
    """Configured assertions run through the safe assertion schema."""
    path = tmp_path / "assertions.md"
    path.write_text(
        """```python
class ArrayLike:
    def __init__(self, shape):
        self.shape = shape


rrse = 0.001
yhat = ArrayLike((10, 1))
y_valid = ArrayLike((10, 1))
r = [1, 2, 3]
```
""",
        encoding="utf-8",
    )
    page = ExecutionPage(
        path=path,
        profile="smoke",
        timeout=10,
        python_blocks="all",
        assertions=(
            {"type": "less_than", "target": "rrse", "value": 0.01},
            {"type": "shape_equal", "left": "yhat", "right": "y_valid"},
            {"type": "len_ge", "target": "r", "value": 3},
        ),
    )

    execute_page(page, parse_markdown(path), tmp_path / "run")


def test_execution_error_reports_source_location(tmp_path: Path) -> None:
    """Runtime failures include the Markdown source path and block line."""
    path = tmp_path / "failure.md"
    path.write_text(
        """```python
raise RuntimeError("boom")
```
""",
        encoding="utf-8",
    )
    page = ExecutionPage(
        path=path,
        profile="smoke",
        timeout=10,
        python_blocks="all",
    )

    with pytest.raises(MarkdownExampleError) as exc_info:
        execute_page(page, parse_markdown(path), tmp_path / "run")

    assert f"{path}:1: Python block #1" in str(exc_info.value)


def test_assertion_failure_reports_deterministic_error(tmp_path: Path) -> None:
    """Assertion failures surface as deterministic subprocess errors."""
    path = tmp_path / "assertion_failure.md"
    path.write_text(
        """```python
rrse = 1.0
```
""",
        encoding="utf-8",
    )
    page = ExecutionPage(
        path=path,
        profile="smoke",
        timeout=10,
        python_blocks="all",
        assertions=({"type": "less_than", "target": "rrse", "value": 0.01},),
    )

    with pytest.raises(MarkdownExampleError) as exc_info:
        execute_page(page, parse_markdown(path), tmp_path / "run")

    error = str(exc_info.value)
    assert "AssertionError" in error
    assert "assertion failed" in error
    assert "rrse = 1.0 is not < 0.01" in error


def test_execution_timeout_reports_page(tmp_path: Path) -> None:
    """Timeouts are reported as harness errors instead of raw subprocess errors."""
    path = tmp_path / "timeout.md"
    path.write_text(
        """```python
import time
time.sleep(10)
```
""",
        encoding="utf-8",
    )
    page = ExecutionPage(
        path=path,
        profile="smoke",
        timeout=1,
        python_blocks="all",
    )

    with pytest.raises(MarkdownExampleError, match="timed out after 1s"):
        execute_page(page, parse_markdown(path), tmp_path / "run")


def test_runner_has_no_embedded_source_or_script_style_plumbing() -> None:
    """The subprocess runner is a real module and fails by exception."""
    source = Path(runner.__file__).read_text(encoding="utf-8")

    assert callable(runner.main)
    assert not hasattr(execution, "RUNNER")
    assert "print(" not in source
    assert "except Exception" not in source
    assert "except:" not in source
