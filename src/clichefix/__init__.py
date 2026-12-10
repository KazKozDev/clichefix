"""clichefix: highlight LLM-style clichés in English text. An editing aid, not a detector."""

from .api import analyze
from .config import Config, find_config, load_config
from .detectors.grammar import GrammarUnavailable
from .models import Marker, Match, Report, Signal

__version__ = "0.1.0"
__all__ = ["Config", "GrammarUnavailable", "Marker", "Match", "Report", "Signal", "__version__", "analyze", "find_config",
           "load_config"]
