"""Subprocess entrypoint for executable Markdown examples."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .assertions import check_assertion, format_assertion, parse_assertion_spec


def main(argv: list[str] | None = None) -> int:
    """Run a serialized Markdown example payload."""
    payload = load_payload(parse_args(argv).payload)
    namespace = execute_blocks(payload["blocks"])
    check_assertions(payload["assertions"], namespace)
    return 0


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Parse runner command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Run serialized SysIdentPy Markdown examples.",
    )
    parser.add_argument("payload", type=Path)
    return parser.parse_args(argv)


def load_payload(path: Path) -> dict[str, object]:
    """Load a serialized execution payload."""
    return json.loads(path.read_text(encoding="utf-8"))


def execute_blocks(blocks: list[dict[str, object]]) -> dict[str, object]:
    """Execute serialized Python blocks in a shared namespace."""
    namespace: dict[str, object] = {"__name__": "__sysidentpy_doc_example__"}
    for block in blocks:
        code = compile(str(block["source"]), block_filename(block), "exec")
        exec(code, namespace, namespace)  # noqa: S102
    return namespace


def block_filename(block: dict[str, object]) -> str:
    """Return a traceback-friendly filename for a serialized block."""
    return (
        f"{block['path']}:{block['line']}: "
        f"Python block #{block['python_index']}"
    )


def check_assertions(
    raw_assertions: list[object],
    namespace: dict[str, object],
) -> None:
    """Check serialized declarative assertions."""
    for index, raw_assertion in enumerate(raw_assertions, 1):
        assertion = parse_assertion_spec(
            raw_assertion,
            f"payload assertion {index}",
        )
        failure = check_assertion(assertion, namespace)
        if failure:
            raise AssertionError(
                f"assertion failed: {format_assertion(raw_assertion)}\n{failure}"
            )


if __name__ == "__main__":
    sys.exit(main())
