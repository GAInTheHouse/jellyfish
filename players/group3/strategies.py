"""Named behavior switches for group 3.

The player the graders run leaves for the season and loiters outside the
predator. Stagger and the linear-algebra search stay off unless named. Set
``GROUP3_STRATEGIES`` to ``baseline``, ``full``, or a comma-separated list
(``season,predator``). An explicit argument always wins over the environment.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

STRATEGY_NAMES = ("season", "predator", "stagger", "linalg")
_ENVIRONMENT_VARIABLE = "GROUP3_STRATEGIES"


@dataclass(frozen=True)
class Strategies:
    """Which of the four new behaviors a jellyfish is using."""

    season: bool = True
    predator: bool = True
    stagger: bool = False
    linalg: bool = False

    @classmethod
    def from_names(cls, names: set[str]) -> Strategies:
        return cls(**{name: name in names for name in STRATEGY_NAMES})

    @classmethod
    def resolve(cls, explicit: Strategies | str | None = None) -> Strategies:
        """Resolve a switch set. ``None`` reads the environment, else the shipped pair."""
        if isinstance(explicit, Strategies):
            return explicit
        if explicit is None:
            explicit = os.environ.get(_ENVIRONMENT_VARIABLE)
            if explicit is None:
                return cls()
        text = explicit.strip().lower()
        if text in ("", "baseline", "none", "off"):
            return cls.from_names(set())
        if text in ("full", "all", "on"):
            return cls(season=True, predator=True, stagger=True, linalg=True)
        names = {
            part.strip() for part in text.replace("+", ",").split(",") if part.strip()
        }
        unknown = names - set(STRATEGY_NAMES)
        if unknown:
            raise ValueError(f"unknown strategies: {sorted(unknown)}")
        return cls.from_names(names)

    def label(self) -> str:
        enabled = [name for name in STRATEGY_NAMES if getattr(self, name)]
        if not enabled:
            return "baseline"
        if len(enabled) == len(STRATEGY_NAMES):
            return "full"
        return "+".join(enabled)
