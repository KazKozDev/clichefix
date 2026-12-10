"""Load and validate the marker dictionary (YAML files in data/markers/)."""

from __future__ import annotations

import dataclasses
from importlib import resources
from pathlib import Path

import yaml

from .eras import ERAS
from .models import CATEGORIES, EVIDENCE, Marker

REQUIRED = ("id", "family", "kind", "pattern", "weight", "evidence")
KINDS = ("word", "phrase", "regex")


class DictionaryError(ValueError):
    pass


def dictionary_version() -> str:
    """Version of the bundled dictionary (data/VERSION, a date like 2026.12.10), separate from the code version."""
    return (resources.files("clichefix") / "data" / "VERSION").read_text(encoding="utf-8").strip()


def load_families() -> dict[str, dict]:
    """Family-level default explanations (data/families.yaml)."""
    text = (resources.files("clichefix") / "data" / "families.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text) or {}


def _validate(raw: dict, category: str, source: str, families: dict[str, dict]) -> Marker:
    missing = [k for k in REQUIRED if k not in raw]
    if missing:
        raise DictionaryError(f"{source}: marker {raw.get('id', '?')} missing {missing}")
    fam = families.get(raw["family"])
    if fam is None:
        raise DictionaryError(f"{source}: {raw['id']}: unknown family {raw['family']!r}")
    for key in ("explanation_en",):
        if key not in raw and key not in fam:
            raise DictionaryError(f"{source}: {raw['id']}: no {key} (marker or family)")
    if raw["kind"] not in KINDS:
        raise DictionaryError(f"{source}: {raw['id']}: bad kind {raw['kind']!r}")
    if raw["evidence"] not in EVIDENCE:
        raise DictionaryError(f"{source}: {raw['id']}: bad evidence {raw['evidence']!r}")
    if not 1 <= int(raw["weight"]) <= 5:
        raise DictionaryError(f"{source}: {raw['id']}: weight must be 1..5")
    bad_eras = [e for e in raw.get("era", ()) if e not in ERAS]
    if bad_eras:
        raise DictionaryError(f"{source}: {raw['id']}: unknown era {bad_eras}; use {ERAS}")
    exclude = raw.get("exclude", [])
    if not isinstance(exclude, list) or not all(isinstance(x, str) and x.strip() for x in exclude):
        raise DictionaryError(f"{source}: {raw['id']}: exclude must be a list of non-empty strings")
    if raw["kind"] != "regex":
        for ctx in exclude:
            if raw["pattern"].lower()[:5] not in ctx.lower():
                raise DictionaryError(f"{source}: {raw['id']}: exclude {ctx!r} does not contain the marker")
    return Marker(
        id=raw["id"], category=category, family=raw["family"], kind=raw["kind"],
        pattern=raw["pattern"], weight=int(raw["weight"]), evidence=raw["evidence"],
        example=raw.get("example", raw["pattern"]),
        explanation_en=raw.get("explanation_en", fam.get("explanation_en", "")),
        suggestion=raw.get("suggestion"),
        era=tuple(raw.get("era", ())), added=raw.get("added"),
        exclude=tuple(exclude),
    )


def _load_text(text: str, source: str, families: dict[str, dict] | None = None) -> list[Marker]:
    families = load_families() if families is None else families
    data = yaml.safe_load(text) or {}
    category = data.get("category")
    if category not in CATEGORIES:
        raise DictionaryError(f"{source}: bad category {category!r}")
    return [_validate(m, category, source, families) for m in data.get("markers", [])]


def load_allowlist() -> list[tuple[str, str]]:
    """Legitimate technical contexts (data/terms_allowlist.yaml) as (marker_id, context) pairs."""
    text = (resources.files("clichefix") / "data" / "terms_allowlist.yaml").read_text(encoding="utf-8")
    entries = yaml.safe_load(text) or []
    pairs = []
    for entry in entries:
        if not isinstance(entry, dict) or "marker" not in entry or "context" not in entry:
            raise DictionaryError(f"terms_allowlist.yaml: bad entry {entry!r}")
        pairs.append((entry["marker"], str(entry["context"])))
    return pairs


def load_markers(extra_dir: Path | None = None) -> list[Marker]:
    """Bundled markers, plus any *.yaml from `extra_dir` (user dictionaries)."""
    markers: list[Marker] = []
    families = load_families()
    root = resources.files("clichefix") / "data" / "markers"
    for entry in sorted(root.iterdir(), key=lambda p: p.name):
        if entry.name.endswith(".yaml"):
            markers += _load_text(entry.read_text(encoding="utf-8"), entry.name, families)
    if extra_dir:
        for path in sorted(Path(extra_dir).glob("*.yaml")):
            markers += _load_text(path.read_text(encoding="utf-8"), str(path), families)
    ids = [m.id for m in markers]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise DictionaryError(f"duplicate marker ids: {sorted(dupes)}")
    by_id = {m.id: m for m in markers}
    for marker_id, context in load_allowlist():
        m = by_id.get(marker_id)
        if m is None:
            raise DictionaryError(f"terms_allowlist.yaml: unknown marker {marker_id!r}")
        if m.kind != "regex" and m.pattern.lower()[:5] not in context.lower():
            raise DictionaryError(f"terms_allowlist.yaml: {context!r} does not contain {marker_id!r}")
        by_id[marker_id] = dataclasses.replace(m, exclude=(*m.exclude, context))
    return [by_id[m.id] for m in markers]
