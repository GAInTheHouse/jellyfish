import random
from itertools import pairwise
from math import ceil, cos, hypot, sin, tau

from core.action import Action
from core.constants import OCEAN_SIZE
from core.depth import Depth
from core.player import Player
from core.seasons import Season
from core.snapshot import JellyfishSnapshot
from players.group10 import dead_reckoning, navigation

SEARCH, INSIDE, RETURN = 0, 1, 2
RETURN_GIVE_UP = 15


class Player10(Player):
    """Group 10's jellyfish.

    With 8+ bytes of memory it keeps a chart in memory (`dead_reckoning.py`:
    position, zone points, predator centre, current headings) and navigates
    by it (`navigation.py`):

    1. Original jellyfish spend their first days visiting each depth once to
       learn the four current headings. Offspring inherit them.
    2. Pick the goal zone for the season: breeding while it still has
       offspring to spawn this fall / winter, feeding otherwise (it waits at
       the feeding zone for summer).
    3. Inside the goal zone: hold position at the stored hold point (first
       the estimated centre). If that spot is in the predator zone, the hold
       point moves away from it. Outside: ride the mix of currents toward it
       that best trades travel time against days in the predator zone.
    4. Goal zone never seen: lawnmower search (`navigation.sweep`).

    With less memory it falls back to sense-only rules (`_sense_only`).
    """

    ESCAPE = Depth.SURFACE  # 40 km/day
    FAST_CRUISE = Depth.SURFACE  # 40 km/day
    CRUISE = Depth.SHALLOW  # 20 km/day
    LINGER = Depth.DEEP  # 5 km/day

    # How far the hold point jumps when it turns out to be in the predator zone.
    RELOCATE_KM = 40.0

    # Chance per day of riding a random depth instead of the planned one.
    # 0.02 cost no speed over seeds 1-48; 0.05+ delayed 10x growth by a year.
    EXPLORE_PROB = 0.02

    # Slow down when the zone is open or about to open.
    FEEDING_SEASONS = (Season.SPRING, Season.SUMMER)
    BREEDING_SEASONS = (Season.FALL, Season.WINTER)

    def __init__(self, memory_size: int, lifetime_days: int, rng: random.Random):
        super().__init__(memory_size, lifetime_days, rng)
        # Depends only on the memory size, never on a particular jellyfish.
        self.layout = dead_reckoning.layout_for(memory_size)
        self._tiny_ok = memory_size >= 4

    def act(self, snapshot: JellyfishSnapshot) -> Action:
        if self.layout is None:
            if self._tiny_ok:
                return self._tiny(snapshot)
            return self._micro(snapshot)
        chart = dead_reckoning.decode(snapshot.memory, self.layout)
        dead_reckoning.update(chart, snapshot, self.layout)
        action = self._navigate(snapshot, chart)
        dead_reckoning.encode(chart, snapshot.memory, self.layout)
        return action

    def _navigate(self, s: JellyfishSnapshot, chart: dead_reckoning.Chart) -> Action:
        # An original rides one depth deeper each day for its first four
        # days, recording each current's heading. Offspring inherit them.
        known = dead_reckoning.headings_known(s)
        if known < 4:
            chart.set_heading(s.depth, s.heading, self.layout)
            if known < 3:
                return Action(Depth(known + 1))
        # Bet hedging: a parent and its offspring share memory and position,
        # so without this a whole lineage makes every decision together, and
        # one wrong chart or route dooms it all. An occasional random depth
        # spreads them out. The chart stays right: it integrates the actual
        # drift (`s.velocity`), not the depth we chose.
        if self._one_way([chart.heading(d, self.layout) for d in Depth]):
            return self._sense_only(s)
        if self.rng.random() < self.EXPLORE_PROB and not s.in_predator_zone:
            return Action(self.rng.choice(tuple(Depth)))
        vels = self._velocities(s, chart)

        zone, inside = self._goal(s)
        vector = chart.vector_to(zone, self.layout)
        predator = chart.vector_to(dead_reckoning.PREDATOR, self.layout)
        if vector is None:
            return Action(self._search(s, vels, predator))
        if inside:
            if s.in_predator_zone and self.RELOCATE_KM > 0:
                vector = self._relocate(chart, zone, predator)
            # Hold on the side of the zone away from the predator.
            return Action(
                navigation.hold(navigation.safe_target(vector, predator), vels)
            )
        day_phase = navigation.phase((s.year - 1) * 360 + s.day_of_year)
        depth = navigation.steer(vector, vels, predator, day_phase, s.depth)
        if depth is None:
            depth = self._search(s, vels, predator)
        return Action(depth)

    def _velocities(self, s: JellyfishSnapshot, chart) -> list[tuple[float, float]]:
        """Velocity of every current; today's is exact, the rest from memory."""
        vels = chart.velocities(self.layout)
        vels[s.depth] = s.velocity
        return vels

    def _relocate(
        self,
        chart: dead_reckoning.Chart,
        zone: str,
        predator: tuple[float, float] | None,
    ) -> tuple[float, float]:
        """Move the stored hold point: this spot is inside the predator zone.

        The point steps away from the estimated predator centre (randomly if
        that is unknown or right here). The in/out corrections keep it inside
        the goal zone, and once it lands on a safe spot it stops moving.
        Offspring inherit the safe spot.
        """
        hx, hy = chart.vector_to(zone, self.layout)
        dx, dy = (hx - predator[0], hy - predator[1]) if predator else (0.0, 0.0)
        norm = hypot(dx, dy)
        if norm < 1.0:
            angle = self.rng.uniform(0, tau)
            dx, dy, norm = cos(angle), sin(angle), 1.0
        cx, cy = chart.zones[zone]
        cx += self.RELOCATE_KM * dx / norm
        cy += self.RELOCATE_KM * dy / norm
        chart.zones[zone] = (cx % OCEAN_SIZE, cy % OCEAN_SIZE)
        return chart.vector_to(zone, self.layout)

    def _goal(self, s: JellyfishSnapshot) -> tuple[str, bool]:
        if s.reproduction_capacity > 0 and s.season in self.BREEDING_SEASONS:
            return dead_reckoning.BREEDING, s.in_breeding_zone
        return dead_reckoning.FEEDING, s.in_feeding_zone

    def _search(self, s: JellyfishSnapshot, vels, predator=None) -> Depth:
        """Sweep for the goal zone; inside the predator zone, get out first.

        Only the escape knows where the predator is. Bending the sweep around
        it as well left gaps in the search: over seeds 1-24, four oceans took
        a year longer to grow 10x, and on seed 23 the originals kept skirting
        the predator zone until all ten were eaten.
        """
        if s.in_predator_zone:
            return navigation.escape(vels, predator) if predator else self.ESCAPE
        day_index = (s.year - 1) * 360 + s.day_of_year
        return navigation.sweep(day_index, vels)

    # If all four currents point within a narrow cone (the largest gap
    # between neighbouring headings is at least this many degrees, i.e. a
    # spread of 60 degrees or less), we cannot hold position or move sideways
    # in any useful way, and the chart's hold/steer logic loses to the simple
    # rules (seed 2: spread 49 degrees). The chart still wins at spreads of
    # 105 degrees and up. Stored headings are rounded to 22.5 or 45 degrees,
    # so a 90 degree cut-off misfired (seed 4, true spread 105, read as 90).
    # A half-plane test (gap >= 180) fires on about half of all oceans.
    ONE_WAY_GAP = 300.0

    @classmethod
    def _one_way(cls, headings: list[float]) -> bool:
        h = sorted(x % 360 for x in headings)
        gaps = [b - a for a, b in pairwise(h)] + [h[0] + 360 - h[-1]]
        return max(gaps) >= cls.ONE_WAY_GAP

    @staticmethod
    def _opposite(vels, v) -> Depth | None:
        """Depth whose drift opposes v by >= 3 km/day, else None."""
        speed = hypot(*v)
        if speed < 1e-9:
            return None
        best, best_val = None, 3.0
        for d in range(4):
            along = -(vels[d][0] * v[0] + vels[d][1] * v[1]) / speed
            if along > best_val:
                best, best_val = Depth(d), along
        return best

    def _tiny(self, s: JellyfishSnapshot) -> Action:
        """4-7 bytes. Each lineage plays sense-only or the memory strategy."""
        m = s.memory
        strat = (m[3] >> 2) & 1  # 0 = memory strategy, 1 = plain sense-only
        if dead_reckoning.is_original(s) and s.age_days == 0:
            strat = int(self.rng.random() < 0.5)
        if strat:
            m[3] = 1 << 2
            return self._sense_only(s)

        heads = [(m[d >> 1] >> (4 * (d & 1))) & 15 for d in range(4)]
        mode, slot, count = m[2] & 3, (m[2] >> 2) & 3, m[2] >> 4
        was_goal = m[3] & 1
        learned = m[3] >> 4  # bit d set = heading of depth d is stored

        here = int(s.depth)
        if not (learned >> here) & 1:  # record whatever current we are on
            heads[here] = round(s.heading * 16 / 360) % 16
            learned |= 1 << here
        forced = None
        if learned != 15 and not s.in_predator_zone:
            forced = Depth(next(d for d in range(4) if not (learned >> d) & 1))
        vels = [navigation.velocity(d, h * 22.5) for d, h in zip(Depth, heads)]
        vels[here] = s.velocity

        breeding = s.reproduction_capacity > 0 and s.season in self.BREEDING_SEASONS
        inside = s.in_breeding_zone if breeding else s.in_feeding_zone
        if breeding != bool(was_goal):  # goal switched: forget the old zone
            mode, count = SEARCH, 0

        if forced is not None:
            depth = forced
        elif s.in_predator_zone:
            depth = Depth.SURFACE
            mode, count = SEARCH, 0
        elif inside:
            if mode != INSIDE:  # just entered: keep riding the entry current
                speed = max(hypot(*s.velocity), 5.0)
                mode, slot, count = INSIDE, here, min(15, ceil(130 / speed))
            if count > 0:
                depth, count = Depth(slot), count - 1
            else:
                depth = Depth.DEEP
        elif mode == INSIDE:  # just stepped out: head back
            opp = self._opposite(vels, s.velocity)
            if opp is None:
                mode = SEARCH
                depth = navigation.sweep((s.year - 1) * 360 + s.day_of_year, vels)
            else:
                slot = int(opp)
                mode, count, depth = RETURN, 5, opp
        elif mode == RETURN and count > 0:
            depth, count = Depth(slot), count - 1
        else:
            mode = SEARCH
            depth = navigation.sweep((s.year - 1) * 360 + s.day_of_year, vels)
        if forced is None and self._one_way([h * 22.5 for h in heads]):
            depth = self._sense_only(s).depth

        m[0] = heads[0] | (heads[1] << 4)
        m[1] = heads[2] | (heads[3] << 4)
        m[2] = mode | (slot << 2) | (count << 4)
        m[3] = int(breeding) | (learned << 4)  # bit 2 (strategy) stays 0
        return Action(depth)

    def _micro(self, s: JellyfishSnapshot) -> Action:
        """1-3 bytes: half the lineages play sense-only, half add an entry push.

        Bits 0-1 entry depth, 2-5 push days left, 6 = push strategy, 7 = active.
        """
        m = s.memory
        slot, count = m[0] & 3, (m[0] >> 2) & 15
        strat, active = (m[0] >> 6) & 1, m[0] >> 7
        if dead_reckoning.is_original(s) and s.age_days == 0:
            strat = int(self.rng.random() < 0.5)
        if not strat:
            m[0] = 0
            return self._sense_only(s)

        breeding = s.reproduction_capacity > 0 and s.season in self.BREEDING_SEASONS
        inside = s.in_breeding_zone if breeding else s.in_feeding_zone
        if s.in_predator_zone:
            active = 0
            action = Action(Depth.SURFACE)
        elif inside:
            if not active:  # just entered: keep riding the entry current
                speed = max(hypot(*s.velocity), 5.0)
                active, slot, count = 1, int(s.depth), min(15, ceil(130 / speed))
            if count > 0:
                action, count = Action(Depth(slot)), count - 1
            else:
                action = Action(Depth.DEEP)
        else:
            active = 0
            action = self._sense_only(s)
        m[0] = slot | (count << 2) | (1 << 6) | (active << 7)
        return action

    def _sense_only(self, s: JellyfishSnapshot) -> Action:
        """The original memory-free rules, for memory below 8 bytes."""
        if s.in_predator_zone:
            return Action(self.ESCAPE)

        if s.in_feeding_zone and s.season in self.FEEDING_SEASONS:
            return Action(self.LINGER)

        can_reproduce = s.reproduction_capacity > 0
        if s.in_breeding_zone and can_reproduce and s.season in self.BREEDING_SEASONS:
            return Action(self.LINGER)

        # If not in a zone it wants to stay in.
        missing_feeding = s.season == Season.SUMMER
        missing_breeding = s.season == Season.WINTER and can_reproduce
        if missing_feeding or missing_breeding:
            return Action(self.FAST_CRUISE)

        # Else randomly pick FAST or CRUISE for varied exploration
        return Action(self.rng.choice((self.FAST_CRUISE, self.CRUISE)))
