"""Pytest options for SysIdentPy documentation examples."""

from __future__ import annotations


def pytest_addoption(parser):
    """Register documentation example options."""
    parser.addoption(
        "--docs-profile",
        action="store",
        default="smoke",
        choices=("smoke", "full"),
        help="Documentation example profile to execute.",
    )
    parser.addoption(
        "--docs-installed-package",
        action="store_true",
        help="Run docs examples against the installed sysidentpy package.",
    )
