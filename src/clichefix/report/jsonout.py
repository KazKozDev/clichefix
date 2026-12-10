"""JSON form of a Report. The shape is documented in docs/json-output.md and versioned by `schema_version`."""

from __future__ import annotations

from dataclasses import asdict

from .. import __version__
from ..models import Report

SCHEMA_VERSION = 1  # raised only when an existing field changes meaning or is removed; new fields do not raise it


def envelope() -> dict:
    return {"schema_version": SCHEMA_VERSION, "clichefix_version": __version__}


def report_dict(report: Report) -> dict:
    return asdict(report)


def to_dict(report: Report, **extra) -> dict:
    """One report: version fields first, then every Report field, then `extra` (e.g. anti_prompt)."""
    return {**envelope(), **report_dict(report), **extra}
