"""Declarative assertions for Markdown example execution."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping

from .models import AssertionSpec, MarkdownExampleError

REFERENCE_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")


def parse_assertions(raw: object, context: str) -> tuple[AssertionSpec, ...]:
    """Parse a list of declarative assertion specs."""
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise MarkdownExampleError(f"{context}: assertions must be a list")

    assertions: list[AssertionSpec] = []
    errors: list[str] = []
    for index, assertion in enumerate(raw, 1):
        try:
            assertions.append(
                parse_assertion_spec(assertion, f"{context}: assertion {index}")
            )
        except MarkdownExampleError as exc:
            errors.append(str(exc))

    if errors:
        raise MarkdownExampleError("\n".join(errors))
    return tuple(assertions)


def parse_assertion_spec(raw: object, context: str) -> AssertionSpec:
    """Parse one declarative assertion spec."""
    if not isinstance(raw, Mapping):
        raise MarkdownExampleError(f"{context}: assertion must be a mapping")
    if not all(isinstance(key, str) for key in raw):
        raise MarkdownExampleError(f"{context}: assertion keys must be strings")

    match raw.get("type"):
        case "less_than":
            _require_fields(raw, context, {"type", "target", "value"})
            return {
                "type": "less_than",
                "target": _reference(raw["target"], context, "target"),
                "value": _number(raw["value"], context, "value"),
            }
        case "shape_equal":
            _require_fields(raw, context, {"type", "left", "right"})
            return {
                "type": "shape_equal",
                "left": _reference(raw["left"], context, "left"),
                "right": _reference(raw["right"], context, "right"),
            }
        case "len_ge":
            _require_fields(raw, context, {"type", "target", "value"})
            return {
                "type": "len_ge",
                "target": _reference(raw["target"], context, "target"),
                "value": _non_negative_int(raw["value"], context, "value"),
            }
        case unknown:
            raise MarkdownExampleError(
                f"{context}: unknown assertion type: {unknown!r}"
            )


def assertion_to_json(assertion: AssertionSpec) -> dict[str, object]:
    """Serialize an assertion for the subprocess runner payload."""
    return dict(assertion)


def check_assertion(
    assertion: Mapping[str, object],
    namespace: Mapping[str, object],
) -> str | None:
    """Return an assertion failure message, or ``None`` when it passes."""
    match assertion["type"]:
        case "less_than":
            return _check_less_than(assertion, namespace)
        case "shape_equal":
            return _check_shape_equal(assertion, namespace)
        case "len_ge":
            return _check_len_ge(assertion, namespace)
        case unknown:
            raise AssertionError(f"unknown assertion type: {unknown!r}")


def resolve_reference(reference: str, namespace: Mapping[str, object]) -> object:
    """Resolve a simple name or dotted attribute reference."""
    validate_reference(reference)
    parts = reference.split(".")
    if parts[0] not in namespace:
        raise AssertionError(f"assertion reference is not defined: {parts[0]!r}")

    value = namespace[parts[0]]
    for attr in parts[1:]:
        try:
            value = getattr(value, attr)
        except AttributeError as exc:
            raise AssertionError(
                f"assertion reference {reference!r} has no attribute {attr!r}"
            ) from exc
    return value


def validate_reference(reference: str) -> None:
    """Validate that a reference cannot execute arbitrary Python."""
    if not isinstance(reference, str) or not REFERENCE_RE.fullmatch(reference):
        raise AssertionError(f"invalid assertion reference: {reference!r}")


def format_assertion(assertion: object) -> str:
    """Format an assertion for subprocess diagnostics."""
    try:
        return json.dumps(assertion, sort_keys=True)
    except TypeError:
        return repr(assertion)


def _check_less_than(
    assertion: Mapping[str, object],
    namespace: Mapping[str, object],
) -> str | None:
    target = str(assertion["target"])
    threshold = assertion["value"]
    if not isinstance(threshold, (int, float)) or isinstance(threshold, bool):
        raise AssertionError(f"less_than threshold must be numeric: {threshold!r}")
    observed = resolve_reference(target, namespace)
    if not bool(observed < threshold):
        return f"{target} = {observed!r} is not < {threshold!r}"
    return None


def _check_shape_equal(
    assertion: Mapping[str, object],
    namespace: Mapping[str, object],
) -> str | None:
    left_reference = str(assertion["left"])
    right_reference = str(assertion["right"])
    left = resolve_reference(left_reference, namespace)
    right = resolve_reference(right_reference, namespace)

    missing = object()
    left_shape = getattr(left, "shape", missing)
    right_shape = getattr(right, "shape", missing)
    if left_shape is not missing and right_shape is not missing:
        if left_shape != right_shape:
            return (
                f"{left_reference}.shape = {left_shape!r} does not match "
                f"{right_reference}.shape = {right_shape!r}"
            )
        return None

    if left != right:
        return (
            f"{left_reference} = {left!r} does not match "
            f"{right_reference} = {right!r}"
        )
    return None


def _check_len_ge(
    assertion: Mapping[str, object],
    namespace: Mapping[str, object],
) -> str | None:
    target = str(assertion["target"])
    minimum = int(assertion["value"])
    observed = len(resolve_reference(target, namespace))
    if observed < minimum:
        return f"len({target}) = {observed!r} is not >= {minimum!r}"
    return None


def _require_fields(
    raw: Mapping[object, object],
    context: str,
    allowed: set[str],
) -> None:
    keys = set(raw)
    missing = sorted(allowed - keys)
    unknown = sorted(keys - allowed)
    if missing:
        raise MarkdownExampleError(f"{context}: missing assertion fields: {missing}")
    if unknown:
        raise MarkdownExampleError(f"{context}: unknown assertion fields: {unknown}")


def _reference(raw: object, context: str, field: str) -> str:
    if not isinstance(raw, str) or not REFERENCE_RE.fullmatch(raw):
        raise MarkdownExampleError(
            f"{context}: invalid assertion reference for {field!r}"
        )
    return raw


def _number(raw: object, context: str, field: str) -> int | float:
    if not isinstance(raw, (int, float)) or isinstance(raw, bool):
        raise MarkdownExampleError(f"{context}: {field} must be a number")
    return raw


def _non_negative_int(raw: object, context: str, field: str) -> int:
    if not isinstance(raw, int) or isinstance(raw, bool) or raw < 0:
        raise MarkdownExampleError(f"{context}: {field} must be a non-negative int")
    return raw
