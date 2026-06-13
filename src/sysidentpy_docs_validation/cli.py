"""Command-line interface for SysIdentPy documentation validation."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from .execution import execute_page
from .manifest import execution_pages, load_manifest
from .models import MarkdownExampleError
from .policy import (
    canonical_inventory_errors,
    language_sync_errors,
    lint_markdown_files,
    lint_selected_python_blocks,
    selected_python_blocks,
)


def main(argv: list[str] | None = None) -> int:
    """Run the docs validation CLI."""
    args = parse_args(argv)
    try:
        errors = run_command(args)
    except MarkdownExampleError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1

    if errors:
        sys.stderr.write("\n".join(errors))
        sys.stderr.write("\n")
        return 1
    return 0


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        prog="sysidentpy-docs-check",
        description="Validate executable SysIdentPy Markdown documentation.",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("examples.yml"),
        help="Path to the validation manifest.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    for name in ("lint", "inventory", "run"):
        subparser = subparsers.add_parser(name)
        subparser.add_argument(
            "--repo",
            type=Path,
            default=Path("../sysidentpy"),
            help="Path to the target SysIdentPy repository.",
        )

    run_parser = subparsers.choices["run"]
    run_parser.add_argument(
        "--profile",
        choices=("smoke", "full"),
        default="smoke",
        help="Docs execution profile.",
    )
    run_parser.add_argument(
        "--installed-package",
        action="store_true",
        help="Run without adding the target repo to PYTHONPATH.",
    )
    return parser.parse_args(argv)


def run_command(args: argparse.Namespace) -> list[str]:
    """Dispatch one CLI command and return validation errors."""
    repo = args.repo.resolve()
    manifest = load_manifest(args.manifest.resolve())
    if args.command == "lint":
        return [
            *lint_markdown_files(repo, manifest),
            *language_sync_errors(repo, manifest),
        ]
    if args.command == "inventory":
        return canonical_inventory_errors(repo, manifest)
    if args.command == "run":
        return run_examples(
            repo,
            manifest,
            profile=args.profile,
            installed_package=args.installed_package,
        )
    raise AssertionError(f"unknown command: {args.command!r}")


def run_examples(
    repo: Path,
    manifest,
    *,
    profile: str,
    installed_package: bool,
) -> list[str]:
    """Execute selected docs examples and return validation errors."""
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="sysidentpy-docs-validation-") as tmp:
        tmp_root = Path(tmp)
        for page in execution_pages(repo, manifest, profile):
            blocks = selected_python_blocks(page, manifest, profile)
            errors.extend(lint_selected_python_blocks(blocks, profile=profile))
            if errors:
                continue
            execute_page(
                page,
                blocks,
                tmp_root / page.path.stem,
                add_repo_to_pythonpath=not installed_package,
                target_repo=repo,
            )
    return errors


if __name__ == "__main__":
    sys.exit(main())
