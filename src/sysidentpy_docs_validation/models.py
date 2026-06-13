"""Data structures for executable Markdown examples."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from pathlib import Path

Profile = Literal["smoke", "full"]
PageStatus = Literal["execute", "legacy", "skip"]
PythonBlockSelection = Literal["all"] | tuple[int, ...]
AssertionSpec = dict[str, object]


class MarkdownExampleError(AssertionError):
    """Raised when Markdown example validation fails."""


@dataclass(frozen=True)
class MarkdownBlock:
    """A fenced Markdown block and its doc-test metadata."""

    path: Path
    index: int
    language: str
    source: str
    start_line: int
    end_line: int
    directives: dict[str, object] = field(default_factory=dict)
    python_index: int | None = None

    @property
    def requires(self) -> set[str]:
        """Return normalized requirement markers attached to this block."""
        requires = self.directives.get("requires", [])
        if not isinstance(requires, list):
            return set()
        return {item for item in requires if isinstance(item, str)}


@dataclass(frozen=True)
class ProfileConfig:
    """Manifest configuration for one execution profile."""

    allow_requires: frozenset[str]


@dataclass(frozen=True)
class PageConfig:
    """Manifest configuration for one Markdown page."""

    relative_path: Path
    profile: Profile
    timeout: int
    python_blocks: PythonBlockSelection
    assertions: tuple[AssertionSpec, ...] = ()
    expected_python_blocks: int | None = None
    status: PageStatus = "execute"
    reason: str = ""

    @property
    def executable(self) -> bool:
        """Return whether this page participates in execution profiles."""
        return self.status == "execute"


@dataclass(frozen=True)
class ExecutionPage:
    """Executable page selected for a docs execution profile."""

    path: Path
    profile: Profile
    timeout: int
    python_blocks: PythonBlockSelection
    assertions: tuple[AssertionSpec, ...] = ()


@dataclass(frozen=True)
class LanguageSyncCheck:
    """Manifest configuration for one translation sync check."""

    canonical: Path
    translated: Path
    python_blocks: tuple[int, ...]
    allow_string_translation: bool = False


@dataclass(frozen=True)
class Manifest:
    """Parsed docs examples manifest."""

    version: int
    canonical_language: str
    profiles: dict[str, ProfileConfig]
    allow_version_pins: tuple[str, ...]
    pages: tuple[PageConfig, ...]
    language_sync_checks: tuple[LanguageSyncCheck, ...]

    def allowed_requires(self, profile: str) -> frozenset[str]:
        """Return requirements allowed by an execution profile."""
        config = self.profiles.get(profile)
        if config is None:
            return frozenset()
        return config.allow_requires


def profile_rank(profile: str) -> int:
    """Return the execution breadth represented by a profile."""
    ranks = {"smoke": 0, "full": 1}
    if profile not in ranks:
        raise MarkdownExampleError(f"unknown docs profile: {profile}")
    return ranks[profile]
