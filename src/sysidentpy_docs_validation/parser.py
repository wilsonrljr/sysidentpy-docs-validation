"""Markdown fence and SysIdentPy doc marker parsing."""

from __future__ import annotations

import re
import shlex
from typing import TYPE_CHECKING

from .models import MarkdownBlock, MarkdownExampleError, profile_rank

if TYPE_CHECKING:
    from pathlib import Path

EXECUTABLE_LANGUAGES = {"python", "py"}
MARKER_RE = re.compile(r"<!--\s*sysidentpy-doc:\s*(.*?)\s*-->")
DIRECTIVE_FLAGS = {"reset", "skip"}
DIRECTIVE_VALUES = {"profile", "reason", "requires", "timeout"}


def parse_markdown(path: Path) -> list[MarkdownBlock]:
    """Parse fenced code blocks and SysIdentPy doc markers from Markdown."""
    blocks: list[MarkdownBlock] = []
    pending_directives: dict[str, object] = {}
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    in_block = False
    start_line = 0
    block_index = 0
    python_index = 0
    language = ""
    buffer: list[str] = []

    for line_number, line in enumerate(lines, 1):
        stripped = line.strip()
        marker = MARKER_RE.search(line)
        if marker and not in_block:
            pending_directives.update(
                parse_directive(marker.group(1), path=path, line_number=line_number)
            )
            continue

        if stripped.startswith("```"):
            if not in_block:
                in_block = True
                start_line = line_number
                language = parse_language(stripped)
                buffer = []
                continue

            block_index += 1
            current_python_index: int | None = None
            if language in EXECUTABLE_LANGUAGES:
                python_index += 1
                current_python_index = python_index
            blocks.append(
                MarkdownBlock(
                    path=path,
                    index=block_index,
                    language=language,
                    source="\n".join(buffer),
                    start_line=start_line,
                    end_line=line_number,
                    directives=pending_directives,
                    python_index=current_python_index,
                )
            )
            pending_directives = {}
            in_block = False
            continue

        if in_block:
            buffer.append(line)

    if in_block:
        raise MarkdownExampleError(
            f"{path}:{start_line}: fenced code block is not closed"
        )
    return blocks


def parse_language(opening_fence: str) -> str:
    """Extract the language from a fenced code block opener."""
    info = opening_fence[3:].strip()
    if not info:
        return ""
    return info.split()[0].lower()


def parse_directive(
    raw: str,
    *,
    path: Path | None = None,
    line_number: int | None = None,
) -> dict[str, object]:
    """Parse a ``sysidentpy-doc`` HTML marker."""
    context = _context(path, line_number)
    directives: dict[str, object] = {}
    try:
        tokens = shlex.split(raw)
    except ValueError as exc:
        raise MarkdownExampleError(
            f"{context}invalid sysidentpy-doc marker: {exc}"
        ) from exc

    for token in tokens:
        if "=" not in token:
            if token not in DIRECTIVE_FLAGS:
                raise MarkdownExampleError(f"{context}unknown directive: {token!r}")
            directives[token] = True
            continue

        key, value = token.split("=", 1)
        if key in DIRECTIVE_FLAGS:
            raise MarkdownExampleError(
                f"{context}directive {key!r} does not accept a value"
            )
        if key not in DIRECTIVE_VALUES:
            raise MarkdownExampleError(f"{context}unknown directive: {key!r}")
        directives[key] = _parse_directive_value(key, value, context)

    return directives


def _parse_directive_value(key: str, value: str, context: str) -> object:
    if key == "profile":
        profile_rank(value)
        return value
    if key == "timeout":
        try:
            timeout = int(value)
        except ValueError as exc:
            raise MarkdownExampleError(
                f"{context}directive 'timeout' must be a positive integer"
            ) from exc
        if timeout <= 0:
            raise MarkdownExampleError(
                f"{context}directive 'timeout' must be a positive integer"
            )
        return timeout
    if key == "requires":
        requirements = [item for item in value.split(",") if item]
        if not requirements:
            raise MarkdownExampleError(
                f"{context}directive 'requires' must list at least one requirement"
            )
        return requirements
    return value


def _context(path: Path | None, line_number: int | None) -> str:
    if path is None or line_number is None:
        return ""
    return f"{path}:{line_number}: "
