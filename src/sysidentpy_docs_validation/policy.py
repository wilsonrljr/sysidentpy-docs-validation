"""Static policies for executable Markdown documentation."""

from __future__ import annotations

import ast
import fnmatch
import re
from typing import TYPE_CHECKING

from .models import (
    ExecutionPage,
    Manifest,
    MarkdownBlock,
    MarkdownExampleError,
    PageConfig,
    profile_rank,
)
from .parser import EXECUTABLE_LANGUAGES, parse_markdown

if TYPE_CHECKING:
    from pathlib import Path

IGNORED_MARKDOWN_PARTS = {"assets", "overrides"}
VERSION_PIN_RE = re.compile(
    r"sysidentpy\s*==\s*[\"']?\d+(?:\.\d+)+(?:[\"']?)"
)
NETWORK_IMPORTS = {"requests", "socket", "urllib"}
UNSAFE_IMPORTS = {"subprocess"}
DANGEROUS_CALLS = {
    "os.popen",
    "os.system",
    "shutil.rmtree",
    "subprocess.call",
    "subprocess.check_call",
    "subprocess.check_output",
    "subprocess.Popen",
    "subprocess.run",
}
DANGEROUS_BARE_CALLS = {"popen", "rmtree", "system"}
DANGEROUS_METHODS = {"rmdir", "unlink"}


def iter_markdown_files(root: Path) -> list[Path]:
    """List Markdown files that belong to source documentation."""
    return iter_markdown_tree(root / "docs")


def iter_markdown_tree(docs_root: Path) -> list[Path]:
    """List Markdown files below a documentation tree."""
    files: list[Path] = []
    for path in docs_root.rglob("*.md"):
        if IGNORED_MARKDOWN_PARTS.intersection(path.relative_to(docs_root).parts):
            continue
        files.append(path)
    return sorted(files)


def lint_markdown_files(root: Path, manifest: Manifest) -> list[str]:
    """Run structural lints that apply to every source Markdown file."""
    errors: list[str] = []
    for path in iter_markdown_files(root):
        try:
            blocks = parse_markdown(path)
        except MarkdownExampleError as exc:
            errors.append(str(exc))
            continue
        errors.extend(lint_install_commands(blocks))
        errors.extend(lint_version_pins(path, root, manifest.allow_version_pins))
    return errors


def lint_install_commands(blocks: list[MarkdownBlock]) -> list[str]:
    """Disallow shell installation commands inside Python blocks."""
    errors: list[str] = []
    for block in blocks:
        if block.language not in EXECUTABLE_LANGUAGES:
            continue
        if "pip install sysidentpy" in block.source:
            errors.append(
                f"{block.path}:{block.start_line}: use a bash or console block "
                "for installation commands"
            )
    return errors


def lint_version_pins(
    path: Path,
    root: Path,
    allowed_patterns: tuple[str, ...],
) -> list[str]:
    """Disallow hard-coded SysIdentPy install pins outside legacy pages."""
    relative_path = path.relative_to(root).as_posix()
    if any(fnmatch.fnmatch(relative_path, pattern) for pattern in allowed_patterns):
        return []

    errors: list[str] = []
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1
    ):
        if "{{ sysidentpy_version }}" in line:
            continue
        if VERSION_PIN_RE.search(line):
            errors.append(
                f"{path}:{line_number}: hard-coded sysidentpy version pin "
                "must be templated or marked legacy"
            )
    return errors


def selected_python_blocks(
    page: ExecutionPage,
    manifest: Manifest,
    profile: str,
) -> list[MarkdownBlock]:
    """Select executable Python blocks from a page and profile."""
    allowed = manifest.allowed_requires(profile)
    blocks = parse_markdown(page.path)
    selected: list[MarkdownBlock] = []
    for block in blocks:
        if block.python_index is None:
            continue
        if page.python_blocks != "all" and block.python_index not in page.python_blocks:
            continue
        if block.directives.get("skip"):
            continue
        block_profile = str(block.directives.get("profile", page.profile))
        if profile_rank(block_profile) > profile_rank(profile):
            continue
        if block.requires - allowed:
            continue
        selected.append(block)
    return selected


def lint_selected_python_blocks(
    blocks: list[MarkdownBlock],
    *,
    profile: str = "smoke",
) -> list[str]:
    """Lint executable Python blocks before they run."""
    profile_rank(profile)
    errors: list[str] = []
    for block in blocks:
        try:
            tree = ast.parse(block.source)
        except SyntaxError as exc:
            errors.append(f"{block.path}:{block.start_line}: {exc.msg}")
            continue
        for node in ast.walk(tree):
            errors.extend(lint_ast_node(node, block))
    return errors


def lint_ast_node(node: ast.AST, block: MarkdownBlock) -> list[str]:
    """Return lint errors for one executable-docs AST node."""
    if isinstance(node, ast.Import):
        return [
            error
            for alias in node.names
            for error in lint_import(alias.name.split(".", 1)[0], block)
        ]
    if isinstance(node, ast.ImportFrom):
        root_name = (node.module or "").split(".", 1)[0]
        import_errors = lint_import(root_name, block)
        alias_errors = [
            error
            for alias in node.names
            for error in lint_imported_call_alias(root_name, alias.name, block)
        ]
        return [*import_errors, *alias_errors]
    if isinstance(node, ast.Call) and is_dangerous_call(node):
        return [
            f"{block.path}:{block.start_line}: potentially dangerous "
            "call is not allowed in executable docs"
        ]
    return []


def lint_import(root_name: str, block: MarkdownBlock) -> list[str]:
    """Return import lint errors for one imported root package."""
    if root_name in UNSAFE_IMPORTS:
        return [
            f"{block.path}:{block.start_line}: import of {root_name!r} is not "
            "allowed in executable docs"
        ]
    if root_name in NETWORK_IMPORTS and "network" not in block.requires:
        return [
            f"{block.path}:{block.start_line}: import of {root_name!r} must be "
            "marked with requires=network"
        ]
    return []


def lint_imported_call_alias(
    root_name: str,
    alias_name: str,
    block: MarkdownBlock,
) -> list[str]:
    """Return import-from lint errors."""
    if (root_name, alias_name) not in {
        ("os", "popen"),
        ("os", "system"),
        ("shutil", "rmtree"),
    }:
        return []
    return [
        f"{block.path}:{block.start_line}: import of {root_name}.{alias_name} "
        "is not allowed in executable docs"
    ]


def is_dangerous_call(node: ast.Call) -> bool:
    """Return whether an AST call is unsafe for docs execution."""
    name = dotted_name(node.func)
    if name in DANGEROUS_CALLS or name in DANGEROUS_BARE_CALLS:
        return True
    return isinstance(node.func, ast.Attribute) and node.func.attr in DANGEROUS_METHODS


def dotted_name(node: ast.AST) -> str | None:
    """Return a dotted name for simple call targets."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = dotted_name(node.value)
        if prefix is None:
            return None
        return f"{prefix}.{node.attr}"
    return None


class StringTranslationNormalizer(ast.NodeTransformer):
    """Normalize user-facing strings while preserving executable structure."""

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        """Replace string constants with a stable placeholder."""
        if isinstance(node.value, str):
            return ast.copy_location(ast.Constant(value="<translated-string>"), node)
        return node


def ast_signature(source: str, *, ignore_strings: bool = False) -> str:
    """Return a normalized AST signature for Python code comparison."""
    tree = ast.parse(source)
    if ignore_strings:
        tree = StringTranslationNormalizer().visit(tree)
        ast.fix_missing_locations(tree)
    return ast.dump(tree, include_attributes=False)


def canonical_inventory_errors(root: Path, manifest: Manifest) -> list[str]:
    """Return errors for unclassified or stale canonical Python blocks."""
    errors: list[str] = []
    configured = {root / page.relative_path: page for page in manifest.pages}
    canonical_root = root / "docs" / manifest.canonical_language
    seen: set[Path] = set()

    for path in iter_markdown_tree(canonical_root):
        blocks = _python_blocks(path)
        if not blocks:
            continue
        page = configured.get(path)
        if page is None:
            errors.append(
                f"{path}: {len(blocks)} Python blocks are not classified in "
                "docs/examples.yml"
            )
            continue
        seen.add(path)
        errors.extend(page_inventory_errors(path, page, blocks))

    for path, page in configured.items():
        if not _is_canonical_page(path, canonical_root):
            errors.append(
                f"{path}: docs/examples.yml page entries must be under "
                f"docs/{manifest.canonical_language}"
            )
            continue
        if path in seen:
            continue
        if not path.exists():
            errors.append(f"{path}: configured docs example page does not exist")
            continue
        blocks = _python_blocks(path)
        if blocks:
            errors.extend(page_inventory_errors(path, page, blocks))
    return errors


def page_inventory_errors(
    path: Path,
    page: PageConfig,
    blocks: list[MarkdownBlock],
) -> list[str]:
    """Return inventory errors for one configured canonical page."""
    errors: list[str] = []
    block_ids = {block.python_index for block in blocks if block.python_index}
    if page.expected_python_blocks is None:
        errors.append(f"{path}: expected_python_blocks is required")
    elif page.expected_python_blocks != len(blocks):
        errors.append(
            f"{path}: expected {page.expected_python_blocks} Python blocks, "
            f"found {len(blocks)}"
        )

    if page.python_blocks != "all":
        missing = sorted(set(page.python_blocks) - block_ids)
        if missing:
            errors.append(f"{path}: configured Python blocks do not exist: {missing}")

    if not page.executable and page.python_blocks != "all":
        errors.append(f"{path}: non-executable pages must use python_blocks: all")
    return errors


def language_sync_errors(root: Path, manifest: Manifest) -> list[str]:
    """Compare configured Python blocks across translated Markdown pages."""
    errors: list[str] = []
    for check in manifest.language_sync_checks:
        canonical = root / check.canonical
        translated = root / check.translated
        selected_ids = set(check.python_blocks)
        canonical_blocks = {
            block.python_index: block
            for block in parse_markdown(canonical)
            if block.python_index in selected_ids
        }
        translated_blocks = {
            block.python_index: block
            for block in parse_markdown(translated)
            if block.python_index in selected_ids
        }
        missing = (selected_ids - canonical_blocks.keys()) | (
            selected_ids - translated_blocks.keys()
        )
        if missing:
            errors.append(
                f"{translated}: missing translated Python blocks: {sorted(missing)}"
            )
            continue
        for block_id in sorted(selected_ids):
            canonical_signature = ast_signature(
                canonical_blocks[block_id].source,
                ignore_strings=check.allow_string_translation,
            )
            translated_signature = ast_signature(
                translated_blocks[block_id].source,
                ignore_strings=check.allow_string_translation,
            )
            if canonical_signature != translated_signature:
                errors.append(
                    f"{translated}: Python block #{block_id} diverges from "
                    f"{canonical}"
                )
    return errors


def _python_blocks(path: Path) -> list[MarkdownBlock]:
    return [block for block in parse_markdown(path) if block.python_index is not None]


def _is_canonical_page(path: Path, canonical_root: Path) -> bool:
    try:
        path.relative_to(canonical_root)
    except ValueError:
        return False
    return True
