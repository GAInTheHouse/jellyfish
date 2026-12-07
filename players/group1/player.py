"""Group 1 jellyfish player dispatching cleanly by memory budget.

Active strategies (selected automatically from `self.memory_size`):
    1-7 bytes (M < 8):  Counter-current hover + Markov lawnmower sweep (Strat1B)
    8+ bytes  (M >= 8): Two-zone LP waypoint shuttle (Strat8B)

Decommissioned strategies (kept for reference, not dispatched):
    2 bytes (Strat2B): 4-heading exact hover + perpendicular sweep
    4 bytes (Strat4B): 4-heading + home (x, y) LP navigator
"""

from __future__ import annotations

import random

from core.action import Action
from core.player import Player
from core.snapshot import JellyfishSnapshot
from players.group1.strat_1B import Strat1B
from players.group1.strat_8B import Strat8B

# Decommissioned intermediate strategies (Strat1B + Strat8B alone finishes #1 overall):
# from players.group1.strat_2B import Strat2B
# from players.group1.strat_4B import Strat4B


class Player1(Player):
    """Group 1 jellyfish policy selecting its strategy from `self.memory_size`."""

    def __init__(
        self, memory_size: int, lifetime_days: int, rng: random.Random
    ) -> None:
        super().__init__(memory_size, lifetime_days, rng)
        if memory_size >= 8:
            self._strat: Player = Strat8B(memory_size, lifetime_days, rng)
        # Decommissioned 4B / 2B strategies:
        # elif memory_size >= 4:
        #     self._strat = Strat4B(memory_size, lifetime_days, rng)
        # elif memory_size >= 2:
        #     self._strat = Strat2B(memory_size, lifetime_days, rng)
        else:
            self._strat = Strat1B(memory_size, lifetime_days, rng)

    def act(self, snapshot: JellyfishSnapshot) -> Action:
        """Delegate today's decision to the selected memory-tier strategy."""
        return self._strat.act(snapshot)
