from math import cos, sin, hypot, floor, tau

from core.action import Action
from core.constants import OCEAN_SIZE, ZONE_RADIUS
from core.depth import Depth
from core.player import Player
from core.seasons import Season
from core.snapshot import JellyfishSnapshot


_CELL = OCEAN_SIZE / 256
_RADIUS = ZONE_RADIUS / _CELL

_FOOD = 2
_BREEDING = 4
_PREDATOR = 6

_DEPTHS = tuple(Depth)
_SEARCH_DEPTHS = (
    Depth.SURFACE,
    Depth.SHALLOW,
    Depth.MEDIUM,
)

_SECTORS = 15


def _wrap(x):
    return (x + 128) % 256 - 128


def _distance_sq(a, b):
    return _wrap(a[0] - b[0]) ** 2 + _wrap(a[1] - b[1]) ** 2


def _read_site(memory, offset):
    x, y = memory[offset], memory[offset + 1]

    if x == 0 and y == 0:
        return None

    return x - 128, y - 128


def _write_site(memory, offset, point):
    x = (128 + round(point[0])) % 256
    y = (128 + round(point[1])) % 256

    # Reserve two zero bytes for an unknown location.
    if x == 0 and y == 0:
        x = 1

    memory[offset] = x
    memory[offset + 1] = y


def _forget_site(memory, offset):
    memory[offset] = 0
    memory[offset + 1] = 0


class Player4(Player):
    """Eight-byte adaptive navigation strategy."""

    # -----------------------------------------------------
    # Current estimation
    # -----------------------------------------------------

    def _observe_currents(self, s):
        """Store each current heading using four bits."""

        sector = (round(s.heading * _SECTORS / 360) % _SECTORS) + 1

        slot, half = divmod(int(s.depth), 2)
        shift = half * 4

        s.memory[slot] = (s.memory[slot] & ~(15 << shift)) | (sector << shift)

        headings = (
            s.memory[0] & 15,
            s.memory[0] >> 4,
            s.memory[1] & 15,
            s.memory[1] >> 4,
        )

        currents = {}

        for depth, heading in zip(_DEPTHS, headings):
            if heading == 0:
                continue

            angle = tau * (heading - 1) / _SECTORS
            speed = depth.speed / _CELL

            currents[depth] = (
                speed * sin(angle),
                -speed * cos(angle),
            )

        # Use the exact velocity of our current depth.
        currents[s.depth] = (
            s.velocity[0] / _CELL,
            s.velocity[1] / _CELL,
        )

        return currents

    # -----------------------------------------------------
    # Relative map and error correction
    # -----------------------------------------------------

    @staticmethod
    def _correct_site(point, inside, vx, vy):
        """Correct a location using observed zone membership."""

        x, y = point
        distance = hypot(x, y)

        if inside and distance > _RADIUS:
            # The estimated center must be closer.
            scale = (0.95 * _RADIUS) / distance
            return x * scale, y * scale

        if not inside and distance < _RADIUS:
            # The estimated center must be farther away.
            if distance < 1:
                # If we just exited, danger/food is probably
                # behind our direction of movement.
                x, y = -vx, -vy
                distance = hypot(x, y)

                if distance == 0:
                    x, y, distance = 1, 0, 1

            scale = (1.05 * _RADIUS) / distance
            return x * scale, y * scale

        return point

    def _update_map(self, s, target):
        """Keep all zone locations relative to our position."""

        # Offspring inherit their parent's memory at the
        # spawn location, before the parent's next drift.
        first_turn = s.age_days == 0 or (
            s.age_days == 1 and (s.birth_year, s.birth_day_of_year) != (1, 1)
        )

        vx, vy = (0.0, 0.0) if first_turn else s.velocity

        vx /= _CELL
        vy /= _CELL

        # Unbiased stochastic rounding of displacement.
        step_x = floor(vx + self.rng.random())
        step_y = floor(vy + self.rng.random())

        for offset, inside in (
            (_FOOD, s.in_feeding_zone),
            (_BREEDING, s.in_breeding_zone),
            (_PREDATOR, s.in_predator_zone),
        ):
            old = _read_site(s.memory, offset)

            if old is None:
                if inside:
                    speed = hypot(vx, vy)

                    # Initially estimate the center as being
                    # slightly ahead of the entry location.
                    inset = (0.4 if offset == _PREDATOR else 0.25) * _RADIUS

                    if speed > 0:
                        point = (
                            vx * inset / speed,
                            vy * inset / speed,
                        )
                    else:
                        point = (0, 0)

                    _write_site(s.memory, offset, point)

                continue

            # Update the zone's position relative to us.
            x = _wrap(old[0] - step_x)
            y = _wrap(old[1] - step_y)

            distance = hypot(x, y)

            # Arrived at a remembered destination, but it
            # is not actually here. Rediscover it.
            if not inside and offset == target and distance < 0.08 * _RADIUS:
                _forget_site(s.memory, offset)
                continue

            # If we have found a safe part of a useful zone,
            # prefer that location over a questionable center.
            if (
                inside
                and offset != _PREDATOR
                and not s.in_predator_zone
                and distance > 0.8 * _RADIUS
            ):
                x *= 0.25
                y *= 0.25

            point = self._correct_site((x, y), inside, vx, vy)

            _write_site(s.memory, offset, point)

    # -----------------------------------------------------
    # Predator avoidance
    # -----------------------------------------------------

    @staticmethod
    def _risk(danger, point):
        """Soft penalty for proximity to estimated danger."""

        if danger is None:
            return 0.0

        distance = _distance_sq(danger, point)

        return 4 * max(
            0,
            (1.05 * _RADIUS) ** 2 - distance,
        )

    def _safe_goal(self, goal, danger):
        """Shift the destination away from overlapping danger."""

        if danger is None:
            return goal

        dx = _wrap(goal[0] - danger[0])
        dy = _wrap(goal[1] - danger[1])

        separation = hypot(dx, dy)

        if separation >= 1.5 * _RADIUS:
            return goal

        if separation == 0:
            dx, dy = -danger[0], -danger[1]
            separation = hypot(dx, dy)

            if separation == 0:
                dx, dy, separation = 1, 0, 1

        shift = min(
            0.65 * _RADIUS,
            1.5 * _RADIUS - separation,
        )

        return (
            _wrap(goal[0] + shift * dx / separation),
            _wrap(goal[1] + shift * dy / separation),
        )

    @staticmethod
    def _detour(goal, danger):
        """Choose a waypoint if the direct route crosses danger."""

        if danger is None:
            return goal

        gx, gy = goal
        length_sq = gx * gx + gy * gy

        if length_sq == 0:
            return goal

        # Select the predator zone's torus image nearest
        # the midpoint of our planned displacement.
        px = gx / 2 + _wrap(danger[0] - gx / 2)
        py = gy / 2 + _wrap(danger[1] - gy / 2)

        projection = (px * gx + py * gy) / length_sq

        if not 0 < projection < 1:
            return goal

        perpendicular_distance = hypot(
            px - projection * gx,
            py - projection * gy,
        )

        if perpendicular_distance > 1.15 * _RADIUS:
            return goal

        # Generate two possible waypoints around danger.
        length = hypot(gx, gy)
        nx, ny = -gy / length, gx / length

        offset = 1.4 * _RADIUS

        candidates = [
            (
                _wrap(px + offset * nx),
                _wrap(py + offset * ny),
            ),
            (
                _wrap(px - offset * nx),
                _wrap(py - offset * ny),
            ),
        ]

        # Choose the shorter estimated total detour.
        return min(
            candidates,
            key=lambda p: (
                hypot(*p)
                + hypot(
                    _wrap(gx - p[0]),
                    _wrap(gy - p[1]),
                )
            ),
        )

    def _escape(self, currents, danger):
        """Escape using direction rather than speed alone."""

        if danger is None or not currents:
            return Depth.SURFACE

        return max(
            currents,
            key=lambda depth: (
                _distance_sq(
                    danger,
                    (
                        3 * currents[depth][0],
                        3 * currents[depth][1],
                    ),
                )
                + _distance_sq(danger, currents[depth])
            ),
        )

    # -----------------------------------------------------
    # Navigation
    # -----------------------------------------------------

    def _travel(self, goal, danger, currents):
        """Evaluate short routes involving up to two currents."""

        initial_distance = _distance_sq(goal, (0, 0))

        if initial_distance < (0.5 * _RADIUS) ** 2:
            horizons = (2, 8, 24)
        else:
            horizons = (8, 24)

        for days in horizons:
            best_depth = None
            best_score = initial_distance

            for first, (vx, vy) in currents.items():
                # First leg.
                mid = (
                    _wrap(days * vx),
                    _wrap(days * vy),
                )

                first_risk = (
                    self._risk(danger, (vx, vy))
                    + self._risk(
                        danger,
                        (days * vx / 2, days * vy / 2),
                    )
                    + self._risk(danger, mid)
                )

                first_distance = _distance_sq(goal, mid)

                # A single-current route is also valid.
                best_endpoint = first_distance + self._risk(danger, mid)

                for wx, wy in currents.values():
                    # Optional second leg at another depth.
                    end = (
                        _wrap(mid[0] + days * wx),
                        _wrap(mid[1] + days * wy),
                    )

                    second_mid = (
                        _wrap(mid[0] + days * wx / 2),
                        _wrap(mid[1] + days * wy / 2),
                    )

                    score = (
                        _distance_sq(goal, end)
                        + self._risk(danger, second_mid)
                        + self._risk(danger, end)
                    )

                    best_endpoint = min(best_endpoint, score)

                # Reward routes that improve both immediate
                # and longer-term positioning.
                score = 0.8 * best_endpoint + 0.2 * first_distance + first_risk

                if score < best_score:
                    best_score = score
                    best_depth = first

            if best_depth is not None:
                return best_depth

        # No promising route found.
        return None

    def _hold(self, goal, danger, currents):
        """Stay in a useful zone while avoiding predator drift."""

        if not currents:
            return Depth.DEEP

        return min(
            currents,
            key=lambda depth: (
                _distance_sq(goal, currents[depth])
                + self._risk(danger, currents[depth])
                + 0.05 * hypot(*currents[depth]) ** 2
            ),
        )

    # -----------------------------------------------------
    # Exploration
    # -----------------------------------------------------

    def _explore(self, s, currents, danger):
        """Ride currents for sustained periods with randomness."""

        candidates = [
            depth
            for depth in _SEARCH_DEPTHS
            if (depth not in currents or self._risk(danger, currents[depth]) == 0)
        ]

        if not candidates:
            # All faster currents appear dangerous.
            if currents:
                return min(
                    currents,
                    key=lambda d: self._risk(danger, currents[d]),
                )

            return Depth.SURFACE

        if s.depth not in candidates or self.rng.randrange(12) == 0:
            return self.rng.choice(candidates)

        return s.depth

    # -----------------------------------------------------
    # Small-memory fallback
    # -----------------------------------------------------

    def _simple(self, s, inside):
        if s.in_predator_zone:
            return Depth.SURFACE

        if inside:
            return Depth.DEEP

        if s.depth == Depth.DEEP or self.rng.randrange(12) == 0:
            return self.rng.choice(_SEARCH_DEPTHS)

        return s.depth

    # -----------------------------------------------------
    # Main policy
    # -----------------------------------------------------

    def act(self, s: JellyfishSnapshot) -> Action:
        # Only seek breeding when reproduction is useful.
        breeding = (
            s.season in (Season.FALL, Season.WINTER) and s.reproduction_capacity > 0
        )

        target = _BREEDING if breeding else _FOOD

        inside = s.in_breeding_zone if breeding else s.in_feeding_zone

        eat = s.season == Season.SUMMER and s.in_feeding_zone

        reproduce = (
            s.season == Season.WINTER
            and s.in_breeding_zone
            and s.reproduction_capacity > 0
        )

        def action(depth):
            return Action(
                depth=depth,
                eat=eat,
                reproduce=reproduce,
            )

        # Full strategy requires only eight bytes.
        if len(s.memory) < 8:
            return action(self._simple(s, inside))

        # Learn currents and update our relative map.
        currents = self._observe_currents(s)
        self._update_map(s, target)

        danger = _read_site(s.memory, _PREDATOR)
        goal = _read_site(s.memory, target)

        # Predator escape takes priority over navigation.
        if s.in_predator_zone:
            return action(self._escape(currents, danger))

        # Learn all four current directions.
        for depth in _DEPTHS:
            if depth not in currents:
                return action(depth)

        # No known destination: explore.
        if goal is None:
            return action(self._explore(s, currents, danger))

        safe_goal = self._safe_goal(goal, danger)

        # Already inside the desired zone.
        if inside:
            return action(self._hold(safe_goal, danger, currents))

        # Avoid getting stuck at an inaccurate safe waypoint.
        if hypot(*safe_goal) < 0.08 * _RADIUS:
            safe_goal = goal

        # Route around predator zones when possible.
        waypoint = self._detour(safe_goal, danger)

        depth = self._travel(waypoint, danger, currents)

        if depth is None:
            depth = self._explore(s, currents, danger)

        return action(depth)
