"""1-byte strategy: Counter-Current Hover + Lawnmower Sweep.

1-byte (8-bit) memory layout:
    During Year 1 probe (Days 1-5) — uses all 8 bits as scratchpad:
        memory[0] bits 7..6 (2b): best opposing depth so far (0=SURFACE, 1=SHALLOW, 2=MEDIUM, 3=None)
        memory[0] bits 5..4 (2b): best opposition score so far (0..3, 22.5-deg steps past 90 deg)
        memory[0] bits 3..0 (4b): DEEP's 16-bin compass heading (0..15, 22.5 deg/bin)

    After Day 5 (permanent, inherited by all offspring):
        memory[0] bits 7..6 (2b): opposing depth (0=SURFACE, 1=SHALLOW, 2=MEDIUM, 3=None)
        memory[0] bits 5..4 (2b): UNUSED after Day 5 (always 0; only needed as probe scratchpad)
        memory[0] bits 3..0 (4b): hover period in days (2 days up to 9 days), or 0 if no depth
                                  opposes DEEP by >= 112.5 deg (triggers seasonal_fallback())

In days 1-5 of year 1, probe all four currents to store which single depth best
opposes DEEP and its angle-adjusted hover cadence in 1 byte (inherited by all
offspring). If no current opposes DEEP by >= 112.5 deg (period == 0), default to
seasonal_fallback(). Otherwise, hover inside target zones by alternating DEEP
with that counter-current, sweep outside with a fast 2D Markov lawnmower (long
SURFACE legs with short SHALLOW/MEDIUM lane shifts), and sprint out of predators
on SURFACE.
"""

from __future__ import annotations

from core.action import Action
from core.player import Player
from core.snapshot import JellyfishSnapshot
from players.group1.common import ACTIONS, markov_lawnmower, seasonal_fallback

_FEED_START = 61  # start sweeping 30 days before Summer
_BREED_START = 241  # start sweeping 30 days before Winter
_BASE_RATIO = (8, 4, 2)  # speed ratio vs DEEP for SURFACE, SHALLOW, MEDIUM
_ANGLE_SCALE = (0.0, 0.55, 0.80, 1.0)  # cosine scaling by opposition score (0..3)


class Strat1B(Player):
    """1-byte policy (memory[0]: bits 7..6 = opposing depth, bits 5..4 = unused, bits 3..0 = hover period)."""

    def act(self, snapshot: JellyfishSnapshot) -> Action:
        """Update jellyfish memory in place and choose today's depth action."""
        mem = snapshot.memory

        # Initial 5-day probe once at the start of year 1 (inherited by all offspring).
        if snapshot.year == 1 and snapshot.day_of_year <= 5:
            doy = snapshot.day_of_year
            if doy == 1:
                mem[0] = 0
                return ACTIONS[3]  # go DEEP
            if doy == 2:
                deep_bin = round(snapshot.heading * 16 / 360) % 16
                mem[0] = (3 << 6) | deep_bin  # best_opp=3 (none), best_score=0
                return ACTIONS[2]  # test MEDIUM

            deep_bin = mem[0] & 15
            best_opp = (mem[0] >> 6) & 3
            best_score = (mem[0] >> 4) & 3
            cur_bin = round(snapshot.heading * 16 / 360) % 16
            diff = abs(cur_bin - deep_bin)
            diff = min(diff, 16 - diff)  # 0..8 bins (8 = 180 deg)
            score = max(
                0, min(3, diff - 4)
            )  # 0 if <112.5 deg, 1..3 for stronger opposition

            if doy == 3:  # MEDIUM (tested first so slower currents win ties)
                if score > best_score:
                    best_opp, best_score = 2, score
                mem[0] = (best_opp << 6) | (best_score << 4) | deep_bin
                return ACTIONS[1]  # test SHALLOW
            if doy == 4:  # SHALLOW
                if score > best_score:
                    best_opp, best_score = 1, score
                mem[0] = (best_opp << 6) | (best_score << 4) | deep_bin
                return ACTIONS[0]  # test SURFACE

            # Day 5: at SURFACE, finalize stored (opp, period)
            if score > best_score:
                best_opp, best_score = 0, score
            period = (
                0
                if best_opp == 3
                else max(2, round(_BASE_RATIO[best_opp] * _ANGLE_SCALE[best_score]) + 1)
            )
            mem[0] = (best_opp << 6) | period
            return ACTIONS[3]

        if snapshot.in_predator_zone:
            return ACTIONS[0]

        opp = (mem[0] >> 6) & 3
        period = mem[0] & 15
        if period == 0:
            return seasonal_fallback(snapshot)

        doy = snapshot.day_of_year
        hover_action = ACTIONS[opp] if doy % period == 0 else ACTIONS[3]
        want_breed = snapshot.reproduction_capacity > 0 and doy >= _BREED_START
        want_feed = not want_breed and (_FEED_START <= doy <= 180)

        # Active breeding window (Days 241..360 with capacity): hover in zone, else sweep
        if want_breed:
            if snapshot.in_breeding_zone:
                return hover_action
            return markov_lawnmower(self.rng, int(snapshot.depth))

        # Active feeding window (Days 61..180): hover in zone, else sweep
        if want_feed:
            if snapshot.in_feeding_zone:
                return hover_action
            return markov_lawnmower(self.rng, int(snapshot.depth))

        # Off-season: hover if already inside next season's zone, else rest quietly on DEEP
        in_next_zone = (
            snapshot.reproduction_capacity > 0 and snapshot.in_breeding_zone
        ) or (snapshot.reproduction_capacity == 0 and snapshot.in_feeding_zone)
        if in_next_zone:
            return hover_action
        return ACTIONS[3]
