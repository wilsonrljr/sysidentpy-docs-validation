"""Executable Markdown documentation test helpers."""

from __future__ import annotations

from .assertions import check_assertion, parse_assertion_spec
from .execution import execute_page, split_reset_groups
from .manifest import execution_pages, load_manifest, manifest_path, repo_root
from .models import (
    AssertionSpec,
    ExecutionPage,
    LanguageSyncCheck,
    Manifest,
    MarkdownBlock,
    MarkdownExampleError,
    PageConfig,
    ProfileConfig,
)
from .parser import parse_directive, parse_markdown
from .policy import (
    ast_signature,
    canonical_inventory_errors,
    language_sync_errors,
    lint_markdown_files,
    lint_selected_python_blocks,
    selected_python_blocks,
)

__all__ = [
    "AssertionSpec",
    "ExecutionPage",
    "LanguageSyncCheck",
    "Manifest",
    "MarkdownBlock",
    "MarkdownExampleError",
    "PageConfig",
    "ProfileConfig",
    "ast_signature",
    "canonical_inventory_errors",
    "check_assertion",
    "execute_page",
    "execution_pages",
    "language_sync_errors",
    "lint_markdown_files",
    "lint_selected_python_blocks",
    "load_manifest",
    "manifest_path",
    "parse_assertion_spec",
    "parse_directive",
    "parse_markdown",
    "repo_root",
    "selected_python_blocks",
    "split_reset_groups",
]
