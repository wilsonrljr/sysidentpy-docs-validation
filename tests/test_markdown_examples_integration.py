"""Integration tests for configured Markdown examples."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

import sysidentpy_docs_validation as markdown_examples
from sysidentpy_docs_validation import (
    Manifest,
    canonical_inventory_errors,
    execute_page,
    execution_pages,
    language_sync_errors,
    lint_markdown_files,
    lint_selected_python_blocks,
    load_manifest,
    repo_root,
    selected_python_blocks,
)
from sysidentpy_docs_validation.cli import run_examples

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(scope="session")
def repository_root() -> Path:
    """Return the repository root used by docs tests."""
    return repo_root()


@pytest.fixture(scope="session")
def docs_manifest() -> Manifest:
    """Return the docs examples manifest."""
    return load_manifest()


def test_markdown_examples_package_exports_public_api() -> None:
    """The package facade keeps the documented test helper imports available."""
    assert callable(markdown_examples.parse_markdown)
    assert callable(markdown_examples.execute_page)
    assert callable(markdown_examples.lint_markdown_files)


def test_quickstart_is_first_smoke_page(
    repository_root: Path,
    docs_manifest: Manifest,
) -> None:
    """The primary quickstart is the first smoke example gate."""
    pages = execution_pages(repository_root, docs_manifest, "smoke")

    assert pages
    assert pages[0].path.relative_to(repository_root).as_posix() == (
        "docs/en/getting-started/quickstart-guide.md"
    )


def test_selected_markdown_examples_execute(
    repository_root: Path,
    docs_manifest: Manifest,
    pytestconfig: pytest.Config,
    tmp_path: Path,
) -> None:
    """Execute selected Markdown examples for the requested profile."""
    profile = pytestconfig.getoption("--docs-profile")
    installed_package = pytestconfig.getoption("--docs-installed-package")
    pages = execution_pages(repository_root, docs_manifest, profile)

    assert pages
    for page in pages:
        blocks = selected_python_blocks(page, docs_manifest, profile)
        lint_errors = lint_selected_python_blocks(blocks, profile=profile)
        assert lint_errors == []
        execute_page(
            page,
            blocks,
            tmp_path / page.path.stem,
            add_repo_to_pythonpath=not installed_package,
        )


def test_cli_run_examples_does_not_write_into_target_repo(tmp_path: Path) -> None:
    """CLI execution uses a temporary working directory outside the target repo."""
    repo = tmp_path / "sysidentpy"
    page = repo / "docs" / "en" / "example.md"
    page.parent.mkdir(parents=True)
    page.write_text(
        """
```python
from pathlib import Path

Path("generated.txt").write_text("created", encoding="utf-8")
```
""",
        encoding="utf-8",
    )
    manifest_path = tmp_path / "examples.yml"
    manifest_path.write_text(
        """
version: 1
pages:
  docs/en/example.md:
    expected_python_blocks: 1
""",
        encoding="utf-8",
    )

    errors = run_examples(
        repo,
        load_manifest(manifest_path),
        profile="full",
        installed_package=True,
    )

    assert errors == []
    assert not (repo / "generated.txt").exists()


def test_documentation_markdown_lints(
    repository_root: Path,
    docs_manifest: Manifest,
) -> None:
    """All source Markdown files follow executable-docs hygiene rules."""
    errors = lint_markdown_files(repository_root, docs_manifest)

    assert errors == []


def test_canonical_python_block_inventory(
    repository_root: Path,
    docs_manifest: Manifest,
) -> None:
    """Every canonical Markdown Python block is classified in the manifest."""
    errors = canonical_inventory_errors(repository_root, docs_manifest)

    assert errors == []


def test_configured_language_sync(
    repository_root: Path,
    docs_manifest: Manifest,
) -> None:
    """Configured translated Python blocks stay equivalent to canonical docs."""
    errors = language_sync_errors(repository_root, docs_manifest)

    assert errors == []
