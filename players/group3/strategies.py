"""Named behavior switches for group 3.

The player the graders run leaves for the season, loiters outside the
predator, and on a one-way ocean sprints the crossing, slides out to the rim,
and waits only while the next day stays safe. Stagger, the linear-algebra
search, and ``clear`` stay off unless named. Set ``GROUP3_STRATEGIES`` to
``baseline``, ``full``, or a comma-separated list. An explicit argument
always wins over the environment.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

# The four switches in the original comparison. ``full`` still means these.
CORE_STRATEGY_NAMES = ("season", "predator", "stagger", "linalg")
# Rescues for an ocean whose currents all share one half-plane.
RESCUE_STRATEGY_NAMES = ("sprint", "clear", "rim", "park")
STRATEGY_NAMES = CORE_STRATEGY_NAMES + RESCUE_STRATEGY_NAMES
_ENVIRONMENT_VARIABLE = "GROUP3_STRATEGIES"


@dataclass(frozen=True)
class Strategies:
    """Which of the four new behaviors a jellyfish is using."""

    season: bool = True
    predator: bool = True
    stagger: bool = False
    linalg: bool = False
    # Leave the predator on the current that exits soonest, search included.
    sprint: bool = True
    # Do not end a trip while still inside the predator.
    clear: bool = False
    # On a one-way ocean, slide the route out to the predator's rim.
    rim: bool = True
    # On a one-way ocean, wait only while the next day stays out of the predator.
    park: bool = True

    @classmethod
    def from_names(cls, names: set[str]) -> Strategies:
        return cls(**{name: name in names for name in STRATEGY_NAMES})

    @classmethod
    def resolve(cls, explicit: Strategies | str | None = None) -> Strategies:
        """Resolve a switch set. ``None`` reads the environment, else the shipped set."""
        if isinstance(explicit, Strategies):
            return explicit
        if explicit is None:
            explicit = os.environ.get(_ENVIRONMENT_VARIABLE)
            if explicit is None:
                return cls()
        text = explicit.strip().lower()
        if text in ("", "baseline", "none", "off"):
            return cls.from_names(set())
        if text == "full":
            # The original four. Named explicitly so the shipped rescues stay off.
            return cls(
                season=True,
                predator=True,
                stagger=True,
                linalg=True,
                sprint=False,
                clear=False,
                rim=False,
                park=False,
            )
        if text in ("all", "on"):
            return cls(**{name: True for name in STRATEGY_NAMES})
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
        core_on = all(getattr(self, name) for name in CORE_STRATEGY_NAMES)
        rescue_on = any(getattr(self, name) for name in RESCUE_STRATEGY_NAMES)
        if core_on and not rescue_on:
            return "full"
        if len(enabled) == len(STRATEGY_NAMES):
            return "all"
        return "+".join(enabled)
