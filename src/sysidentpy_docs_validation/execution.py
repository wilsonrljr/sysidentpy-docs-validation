"""Subprocess execution for selected Markdown Python blocks."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from .assertions import assertion_to_json
from .manifest import repo_root
from .models import AssertionSpec, ExecutionPage, MarkdownBlock, MarkdownExampleError


def execute_page(
    page: ExecutionPage,
    blocks: list[MarkdownBlock],
    tmp_path: Path,
    *,
    add_repo_to_pythonpath: bool = True,
    target_repo: Path | None = None,
) -> None:
    """Execute selected Python blocks for one Markdown page."""
    if not blocks:
        raise MarkdownExampleError(f"{page.path}: no Python blocks selected")

    groups = split_reset_groups(blocks)
    for index, group in enumerate(groups, 1):
        assertions = page.assertions if index == len(groups) else ()
        execute_block_group(
            page,
            group,
            assertions,
            tmp_path / f"group-{index}",
            add_repo_to_pythonpath=add_repo_to_pythonpath,
            target_repo=target_repo,
        )


def split_reset_groups(blocks: list[MarkdownBlock]) -> list[list[MarkdownBlock]]:
    """Split block execution groups at explicit reset markers."""
    groups: list[list[MarkdownBlock]] = []
    current: list[MarkdownBlock] = []
    for block in blocks:
        if block.directives.get("reset") and current:
            groups.append(current)
            current = []
        current.append(block)
    if current:
        groups.append(current)
    return groups


def execute_block_group(
    page: ExecutionPage,
    blocks: list[MarkdownBlock],
    assertions: tuple[AssertionSpec, ...],
    tmp_path: Path,
    *,
    add_repo_to_pythonpath: bool,
    target_repo: Path | None,
) -> None:
    """Execute a group of Markdown blocks in an isolated Python subprocess."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    payload_path = write_payload(tmp_path, blocks, assertions)
    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "sysidentpy_docs_validation._runner",
                str(payload_path),
            ],
            cwd=tmp_path,
            env=execution_environment(
                add_repo_to_pythonpath=add_repo_to_pythonpath,
                target_repo=target_repo,
            ),
            text=True,
            capture_output=True,
            timeout=page.timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise MarkdownExampleError(
            f"{page.path}: Markdown example execution timed out after "
            f"{page.timeout}s"
        ) from exc
    if completed.returncode != 0:
        raise MarkdownExampleError(
            f"{page.path}: Markdown example execution failed\n"
            f"stdout:\n{completed.stdout}\n"
            f"stderr:\n{completed.stderr}"
        )


def write_payload(
    tmp_path: Path,
    blocks: list[MarkdownBlock],
    assertions: tuple[AssertionSpec, ...],
) -> Path:
    """Write the subprocess runner payload."""
    payload = {
        "blocks": [
            {
                "source": block.source,
                "filename": f"{block.path}:{block.start_line}",
                "path": str(block.path),
                "line": block.start_line,
                "python_index": block.python_index,
            }
            for block in blocks
        ],
        "assertions": [assertion_to_json(assertion) for assertion in assertions],
    }
    payload_path = tmp_path / "payload.json"
    payload_path.write_text(json.dumps(payload), encoding="utf-8")
    return payload_path


def execution_environment(
    *,
    add_repo_to_pythonpath: bool,
    target_repo: Path | None = None,
) -> dict[str, str]:
    """Build the subprocess environment for docs examples."""
    env = os.environ.copy()
    env["MPLBACKEND"] = "Agg"
    env["SYSIDENTPY_DOCS_TEST"] = "1"

    root = (repo_root() if target_repo is None else target_repo).resolve()
    helper_root = Path(__file__).resolve().parents[1]
    preferred_paths = [helper_root]
    if add_repo_to_pythonpath:
        preferred_paths.insert(0, root)

    env["PYTHONPATH"] = os.pathsep.join(
        _deduplicate_paths(preferred_paths, env.get("PYTHONPATH", ""), root)
    )
    return env


def _deduplicate_paths(
    preferred_paths: list[Path],
    existing_pythonpath: str,
    root: Path,
) -> list[str]:
    paths: list[str] = []
    seen: set[Path] = set()
    preferred_roots = {item.resolve() for item in preferred_paths}
    for path in [*preferred_paths, *map(Path, existing_pythonpath.split(os.pathsep))]:
        if not str(path):
            continue
        resolved = path.resolve()
        if resolved == root and root not in preferred_roots:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        paths.append(str(path))
    return paths
