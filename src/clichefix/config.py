"""Project config: `.clichefix.toml` (or `[tool.clichefix]` in pyproject.toml).

    mode = "docs"                 # general | academic | business | fiction | social | docs | auto (guess from the text)
    era = "gpt5"                  # model era of your texts: gpt4 | gpt4o | gpt5 | gpt6, or a date 2025-03
    fail_above = 40               # CLI exit code 1 above this score
    dictionary = "my-markers"     # folder with extra marker YAML files (relative to this file)
    skip_quotes = "block"         # none | block | all
    detectors = true              # whole-text detectors on or off
    grammar = false               # true, or a spaCy model name: grammar analysis (needs clichefix[nlp])
    classifier = false            # true, or a model folder: report an AI-text classifier estimate (needs clichefix[classifier])
    predictability = false          # true, or a pair of model names/folders: report a Binoculars number (needs clichefix[classifier])
    score = "hand"                  # hand (0-100, default) or logistic (frozen batch-1 weights; not on the web page)
    disable = ["lex-moreover", "format", "rhy-sentence-length"]   # marker ids, categories, signal ids
    allow = ["robust", "game plan"]     # words and phrases that are never flagged
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from .context import SKIP_QUOTES
from .eras import resolve_era

CONFIG_NAME = ".clichefix.toml"
KEYS = {"classifier", "grammar", "era", "mode", "fail_above", "dictionary", "skip_quotes", "detectors", "disable", "allow", "predictability", "score"}


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    mode: str | None = None
    era: str | None = None
    fail_above: int | None = None
    dictionary: Path | None = None
    skip_quotes: str = "block"
    detectors: bool = True
    grammar: bool | str = False
    classifier: bool | str = False
    predictability: bool | tuple[str, str] = False
    disable: tuple[str, ...] = ()
    allow: tuple[str, ...] = ()
    score: str = "hand"
    source: Path | None = None

    def options(self) -> dict:
        """Keyword arguments for `analyze()`."""
        opts: dict = {"skip_quotes": self.skip_quotes, "detectors": self.detectors,
                      "disable": self.disable, "allow": self.allow}
        if self.mode:
            opts["mode"] = self.mode
        if self.era:
            opts["era"] = self.era
        if self.grammar:
            opts["grammar"] = self.grammar
        if self.classifier:
            opts["classifier"] = self.classifier
        if self.predictability:
            opts["predictability"] = self.predictability
        if self.dictionary:
            opts["dictionary_dir"] = self.dictionary
        if self.score != "hand":
            opts["score"] = self.score
        return opts


def _strings(value, name: str, source: Path) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
        raise ConfigError(f"{source}: {name} must be a list of non-empty strings")
    return tuple(value)


def parse_config(data: dict, source: Path) -> Config:
    from .modes import AUTO, load_modes  # local import: modes reads package data

    unknown = set(data) - KEYS
    if unknown:
        raise ConfigError(f"{source}: unknown keys {sorted(unknown)}; allowed: {sorted(KEYS)}")
    mode = data.get("mode")
    if mode is not None and mode != AUTO and mode not in load_modes():
        raise ConfigError(f"{source}: unknown mode {mode!r}; choose from {sorted(load_modes())} or auto")
    era = data.get("era")
    if era is not None:
        try:
            resolve_era(era)
        except (ValueError, TypeError) as exc:
            raise ConfigError(f"{source}: {exc}") from exc
    skip = data.get("skip_quotes", "block")
    if skip not in SKIP_QUOTES:
        raise ConfigError(f"{source}: skip_quotes must be one of {SKIP_QUOTES}")
    fail_above = data.get("fail_above")
    if fail_above is not None and (isinstance(fail_above, bool) or not isinstance(fail_above, int)
                                   or not 0 <= fail_above <= 100):
        raise ConfigError(f"{source}: fail_above must be an integer 0..100")
    detectors = data.get("detectors", True)
    if not isinstance(detectors, bool):
        raise ConfigError(f"{source}: detectors must be true or false")
    grammar = data.get("grammar", False)
    if not isinstance(grammar, (bool, str)):
        raise ConfigError(f"{source}: grammar must be true, false or a spaCy model name")
    classifier = data.get("classifier", False)
    if not isinstance(classifier, (bool, str)):
        raise ConfigError(f"{source}: classifier must be true, false or a model folder")
    if isinstance(classifier, str) and (source.parent / classifier).is_dir():
        classifier = str((source.parent / classifier).resolve())
    predictability = data.get("predictability", False)
    if isinstance(predictability, bool):
        pass
    elif (isinstance(predictability, list) and len(predictability) == 2
            and all(isinstance(x, str) and x.strip() for x in predictability)):
        predictability = tuple(str((source.parent / x).resolve()) if (source.parent / x).is_dir() else x
                               for x in predictability)
    else:
        raise ConfigError(f"{source}: predictability must be true, false or a pair of model names/folders")
    score_name = data.get("score", "hand")
    if score_name not in ("hand", "logistic"):
        raise ConfigError(f"{source}: score must be \"hand\" or \"logistic\"")
    dictionary = data.get("dictionary")
    if dictionary is not None:
        if not isinstance(dictionary, str):
            raise ConfigError(f"{source}: dictionary must be a folder path")
        dictionary = (source.parent / dictionary).resolve()
    return Config(mode=mode, era=era, fail_above=fail_above, dictionary=dictionary, skip_quotes=skip,
                  detectors=detectors, grammar=grammar, classifier=classifier, predictability=predictability, disable=_strings(data.get("disable", []), "disable", source),
                  allow=_strings(data.get("allow", []), "allow", source), score=score_name, source=source)


def load_config(path: Path) -> Config:
    """Read one config file. A pyproject.toml is read from its `[tool.clichefix]` table."""
    path = Path(path)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path}: invalid TOML ({exc})") from exc
    if path.name == "pyproject.toml":
        data = data.get("tool", {}).get("clichefix", {})
    return parse_config(data, path)


def find_config(start: Path | None = None) -> Path | None:
    """Nearest `.clichefix.toml`, or pyproject.toml with `[tool.clichefix]`, from `start` upwards."""
    here = Path(start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        candidate = folder / CONFIG_NAME
        if candidate.is_file():
            return candidate
        pyproject = folder / "pyproject.toml"
        if pyproject.is_file():
            try:
                if "clichefix" in tomllib.loads(pyproject.read_text(encoding="utf-8")).get("tool", {}):
                    return pyproject
            except tomllib.TOMLDecodeError:
                pass
    return None
