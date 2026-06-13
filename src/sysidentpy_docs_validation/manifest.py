"""Manifest loading and validation for executable Markdown examples."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

import yaml

from .assertions import parse_assertions
from .models import (
    ExecutionPage,
    LanguageSyncCheck,
    Manifest,
    MarkdownExampleError,
    PageConfig,
    PageStatus,
    Profile,
    ProfileConfig,
    PythonBlockSelection,
    profile_rank,
)

TOP_LEVEL_KEYS = {
    "canonical_language",
    "language_sync",
    "lint",
    "pages",
    "profiles",
    "version",
}
PAGE_KEYS = {
    "assertions",
    "expected_python_blocks",
    "profile",
    "python_blocks",
    "reason",
    "status",
    "timeout",
}


def repo_root() -> Path:
    """Return the target SysIdentPy repository root."""
    configured = os.environ.get("SYSIDENTPY_TARGET_REPO")
    if configured:
        return Path(configured).expanduser().resolve()
    return (Path.cwd().parent / "sysidentpy").resolve()


def manifest_path(root: Path | None = None) -> Path:
    """Return the path to the validation manifest."""
    base = Path.cwd() if root is None else root
    return base / "examples.yml"


def load_manifest(path: Path | None = None) -> Manifest:
    """Load and validate the docs examples manifest."""
    source = manifest_path() if path is None else path
    data = yaml.safe_load(source.read_text(encoding="utf-8"))
    if not isinstance(data, Mapping):
        raise MarkdownExampleError(
            f"{source}: docs examples manifest must be a mapping"
        )
    return parse_manifest(data, source)


def parse_manifest(data: Mapping[object, object], source: Path) -> Manifest:
    """Parse a YAML manifest mapping into typed configuration."""
    errors: list[str] = []
    errors.extend(_unknown_keys(data, TOP_LEVEL_KEYS, "manifest"))

    version = data.get("version")
    if version != 1:
        errors.append("field 'version' must be 1")

    canonical_language = data.get("canonical_language", "en")
    if not isinstance(canonical_language, str):
        errors.append("field 'canonical_language' must be a string")
        canonical_language = "en"

    profiles = _parse_profiles(data.get("profiles", {}), errors)
    allow_version_pins = _parse_lint(data.get("lint", {}), errors)
    pages = _parse_pages(data.get("pages", {}), errors)
    checks = _parse_language_sync(data.get("language_sync", {}), errors)

    if errors:
        details = "\n".join(f"- {error}" for error in errors)
        raise MarkdownExampleError(
            f"{source}: invalid docs examples manifest\n{details}"
        )

    return Manifest(
        version=1,
        canonical_language=canonical_language,
        profiles=profiles,
        allow_version_pins=allow_version_pins,
        pages=pages,
        language_sync_checks=checks,
    )


def execution_pages(
    root: Path,
    manifest: Manifest,
    profile: str,
) -> list[ExecutionPage]:
    """Return pages selected for a docs execution profile."""
    profile_rank(profile)
    selected: list[ExecutionPage] = []
    for page in manifest.pages:
        if not page.executable:
            continue
        if profile_rank(page.profile) > profile_rank(profile):
            continue
        selected.append(
            ExecutionPage(
                path=root / page.relative_path,
                profile=page.profile,
                timeout=page.timeout,
                python_blocks=page.python_blocks,
                assertions=page.assertions,
            )
        )
    return selected


def _parse_profiles(raw: object, errors: list[str]) -> dict[str, ProfileConfig]:
    if not isinstance(raw, Mapping):
        errors.append("field 'profiles' must be a mapping")
        return {}

    profiles: dict[str, ProfileConfig] = {}
    for name, config in raw.items():
        context = f"profiles.{name}"
        if not isinstance(name, str):
            errors.append("profile names must be strings")
            continue
        try:
            profile_rank(name)
        except MarkdownExampleError as exc:
            errors.append(str(exc))
            continue
        if not isinstance(config, Mapping):
            errors.append(f"{context}: profile config must be a mapping")
            continue
        errors.extend(_unknown_keys(config, {"allow_requires"}, context))
        allow_requires = config.get("allow_requires", [])
        if not _is_str_list(allow_requires):
            errors.append(f"{context}.allow_requires must be a list of strings")
            allow_requires = []
        profiles[name] = ProfileConfig(allow_requires=frozenset(allow_requires))
    return profiles


def _parse_lint(raw: object, errors: list[str]) -> tuple[str, ...]:
    if not isinstance(raw, Mapping):
        errors.append("field 'lint' must be a mapping")
        return ()
    errors.extend(_unknown_keys(raw, {"allow_version_pins"}, "lint"))
    allow_version_pins = raw.get("allow_version_pins", [])
    if not _is_str_list(allow_version_pins):
        errors.append("lint.allow_version_pins must be a list of strings")
        return ()
    return tuple(allow_version_pins)


def _parse_pages(raw: object, errors: list[str]) -> tuple[PageConfig, ...]:
    if not isinstance(raw, Mapping):
        errors.append("field 'pages' must be a mapping")
        return ()

    pages: list[PageConfig] = []
    for relative_path, config in raw.items():
        context = str(relative_path)
        if not isinstance(relative_path, str):
            errors.append("page paths must be strings")
            continue
        if not isinstance(config, Mapping):
            errors.append(f"{context}: page config must be a mapping")
            continue

        errors.extend(_unknown_keys(config, PAGE_KEYS, context))
        status = _parse_status(config.get("status", "execute"), context, errors)
        reason = _parse_reason(config.get("reason", ""), status, context, errors)
        try:
            assertions = parse_assertions(config.get("assertions", []), context)
        except MarkdownExampleError as exc:
            errors.extend(str(exc).splitlines())
            assertions = ()
        if status != "execute" and assertions:
            errors.append(f"{context}.assertions are only valid for executable pages")
        pages.append(
            PageConfig(
                relative_path=Path(relative_path),
                profile=_parse_profile(config.get("profile", "full"), context, errors),
                timeout=_parse_timeout(config.get("timeout", 60), context, errors),
                python_blocks=_parse_python_blocks(
                    config.get("python_blocks", "all"),
                    f"{context}.python_blocks",
                    errors,
                ),
                assertions=assertions,
                expected_python_blocks=_parse_expected_python_blocks(
                    config.get("expected_python_blocks"),
                    context,
                    errors,
                ),
                status=status,
                reason=reason,
            )
        )
    return tuple(pages)


def _parse_language_sync(
    raw: object,
    errors: list[str],
) -> tuple[LanguageSyncCheck, ...]:
    if not isinstance(raw, Mapping):
        errors.append("field 'language_sync' must be a mapping")
        return ()
    errors.extend(_unknown_keys(raw, {"checks"}, "language_sync"))
    checks = raw.get("checks", [])
    if not isinstance(checks, list):
        errors.append("language_sync.checks must be a list")
        return ()

    parsed: list[LanguageSyncCheck] = []
    for index, check in enumerate(checks, 1):
        context = f"language_sync.checks[{index}]"
        if not isinstance(check, Mapping):
            errors.append(f"{context}: check must be a mapping")
            continue
        errors.extend(
            _unknown_keys(
                check,
                {
                    "allow_string_translation",
                    "canonical",
                    "python_blocks",
                    "translated",
                },
                context,
            )
        )
        python_blocks = _parse_python_blocks(
            check.get("python_blocks", []),
            f"{context}.python_blocks",
            errors,
        )
        if python_blocks == "all":
            errors.append(f"{context}.python_blocks must be a list of positive ints")
            python_blocks = ()
        allow_string_translation = check.get("allow_string_translation", False)
        if not isinstance(allow_string_translation, bool):
            errors.append(f"{context}.allow_string_translation must be a boolean")
            allow_string_translation = False
        parsed.append(
            LanguageSyncCheck(
                canonical=_parse_path(
                    check.get("canonical"),
                    f"{context}.canonical",
                    errors,
                ),
                translated=_parse_path(
                    check.get("translated"),
                    f"{context}.translated",
                    errors,
                ),
                python_blocks=python_blocks,
                allow_string_translation=allow_string_translation,
            )
        )
    return tuple(parsed)


def _parse_status(raw: object, context: str, errors: list[str]) -> PageStatus:
    if raw in {"execute", "legacy", "skip"}:
        return raw
    if isinstance(raw, str):
        errors.append(f"{context}.status must be execute, legacy, or skip")
    else:
        errors.append(f"{context}.status must be a string")
    return "execute"


def _parse_reason(
    raw: object,
    status: PageStatus,
    context: str,
    errors: list[str],
) -> str:
    if not isinstance(raw, str):
        errors.append(f"{context}.reason must be a string")
        return ""
    if status != "execute" and not raw:
        errors.append(f"{context}.reason is required for {status!r} pages")
    return raw


def _parse_profile(raw: object, context: str, errors: list[str]) -> Profile:
    if raw in {"smoke", "full"}:
        return raw
    if isinstance(raw, str):
        errors.append(f"{context}: unknown docs profile: {raw}")
    else:
        errors.append(f"{context}.profile must be a string")
    return "full"


def _parse_timeout(raw: object, context: str, errors: list[str]) -> int:
    if not isinstance(raw, int) or isinstance(raw, bool) or raw <= 0:
        errors.append(f"{context}.timeout must be a positive integer")
        return 60
    return raw


def _parse_expected_python_blocks(
    raw: object,
    context: str,
    errors: list[str],
) -> int | None:
    if raw is None:
        return None
    if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 0:
        return raw
    errors.append(f"{context}.expected_python_blocks must be a non-negative integer")
    return None


def _parse_python_blocks(
    raw: object,
    context: str,
    errors: list[str],
) -> PythonBlockSelection:
    if raw == "all":
        return "all"
    if _is_positive_int_list(raw):
        return tuple(raw)
    errors.append(f"{context} must be 'all' or a list of positive ints")
    return ()


def _parse_path(raw: object, context: str, errors: list[str]) -> Path:
    if not isinstance(raw, str) or not raw:
        errors.append(f"{context} must be a non-empty string")
        return Path()
    return Path(raw)


def _unknown_keys(
    raw: Mapping[object, object],
    allowed: set[str],
    context: str,
) -> list[str]:
    errors: list[str] = []
    for key in raw:
        if not isinstance(key, str):
            errors.append(f"{context}: keys must be strings")
        elif key not in allowed:
            errors.append(f"{context}: unknown field {key!r}")
    return errors


def _is_str_list(raw: object) -> bool:
    return isinstance(raw, list) and all(isinstance(item, str) for item in raw)


def _is_positive_int_list(raw: object) -> bool:
    return isinstance(raw, list) and all(
        isinstance(item, int) and not isinstance(item, bool) and item > 0
        for item in raw
    )
