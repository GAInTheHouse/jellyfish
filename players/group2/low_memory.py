"""Group 2 low-memory strategy: runs below REQUIRED_BYTES.

Byte 0: a portfolio of six 1-byte algorithms. Each founder draws one (bits
5-7) and its babies inherit it, so the algorithms that suit the ocean take
over. Bits 0-1 remember the depth that last brought us into a zone.

Bytes 1+ (6 or more bytes): dead reckoning. Founders are born inside the
breeding zone, so their birthplace (0, 0) is a breeding point. Track the
position, learn the four current headings and remember one feeding point,
then steer to the zone we need instead of searching. Babies inherit it all.
"""

from math import cos, hypot, radians, sin

from core.action import Action
from core.depth import Depth
from core.snapshot import JellyfishSnapshot

SURFACE, MEDIUM, DEEP = 0, 2, 3
SPEEDS = (40, 20, 10, 5)

# travel, ride MEDIUM after drifting out, seek food from day,
# breed from day, stay in the last zone when idle
ALGOS = (
    ("surface", True, 45, 271, False),
    ("surface/shallow", True, 45, 271, False),
    ("learned", False, 91, 225, False),
    ("surface", True, 91, 271, False),
    ("random", False, 45, 181, False),
    ("surface", True, 91, 271, True),
)


def one_byte(rng, s: JellyfishSnapshot) -> Action:
    b, doy, today = s.memory[0], s.day_of_year, int(s.depth)
    if s.birth_year == 1 and s.birth_day_of_year == 1 and s.age_days == 0:
        b = rng.randrange(len(ALGOS)) << 5  # each founder draws an algorithm
    travel, medium_rebound, feed_from, breed_from, hold = ALGOS[b >> 5]
    route = b & 3
    if s.reproduction_capacity > 0 and doy >= breed_from:
        due, inside = True, s.in_breeding_zone
    elif feed_from <= doy < 181:
        due, inside = True, s.in_feeding_zone
    else:
        due, inside = False, hold and (s.in_feeding_zone or s.in_breeding_zone)
    if s.in_predator_zone:
        depth = SURFACE
    elif inside:
        if today != DEEP:
            route = today  # remember the depth that got us here
        depth = DEEP
    elif not (due or hold):
        depth = DEEP  # nothing to do: sit still
    elif medium_rebound and today == DEEP:
        depth = MEDIUM  # just drifted out: head back in
    elif not due:
        depth = DEEP
    else:
        depth = _travel(rng, travel, today, route)
        if travel == "learned":
            route = depth
    s.memory[0] = b & 0b11100000 | route
    return Action(Depth(depth))


def _travel(rng, style: str, today: int, route: int) -> int:
    if style == "surface":
        return SURFACE
    if style == "surface/shallow":
        return rng.randrange(2)
    if style == "random":
        return rng.randrange(3)
    # learned: keep the remembered route, now and then try another
    return route if today == DEEP or rng.random() > 1 / 15 else rng.randrange(3)


# smallest memory -> bits for (position, feeding point, heading)
LAYOUTS = ((8, (10, 8, 4)), (6, (8, 6, 3)))


def navigate(rng, s: JellyfishSnapshot) -> Action:
    action = one_byte(rng, s)  # the 1-byte algorithm decides first
    widths = next((w for m, w in LAYOUTS if len(s.memory) >= m), None)
    if widths is None:
        return action
    P, F, H = widths
    bits = (P, P, F, F, H, H, H, H)
    n, v = int.from_bytes(s.memory[1:], "little"), []
    for w in bits:
        v.append(n % (1 << w))
        n >>= w
    x, y, fx, fy, *heads = v
    km, fkm, deg = 1000 / (1 << P), 1000 / (1 << F), 360 / (1 << H)
    founder = s.birth_year == 1 and s.birth_day_of_year == 1
    if s.age_days > (0 if founder else 1):  # no drift before the first day
        x, y = (_stoch(rng, c + d / km) % (1 << P) for c, d in zip((x, y), s.velocity))
    heads[int(s.depth)] = round(s.heading / deg) % (1 << H)
    pos = (x * km, y * km)
    food = (fx * fkm, fy * fkm) if fx or fy else None
    if s.in_feeding_zone and not food and s.age_days:
        k = 60 / (hypot(*s.velocity) or 1)  # remember a point 60 km further in
        fx, fy = (round((p + k * d) / fkm) % (1 << F) for p, d in zip(pos, s.velocity))

    _, _, feed_from, breed_from, _ = ALGOS[s.memory[0] >> 5]
    target, depth, inside = None, None, False
    if s.reproduction_capacity > 0 and s.day_of_year >= breed_from:
        target, inside = (0.0, 0.0), s.in_breeding_zone
    elif feed_from <= s.day_of_year < 181:
        target, inside = food, s.in_feeding_zone
    if founder and s.age_days < 3:
        depth = s.age_days + 1  # ride each other current once to learn it
    elif target and not s.in_predator_zone:
        if _dist(pos, target) < 15 and not inside:
            if target == food:
                fx = fy = 0  # no food at the stored point: forget it
        else:
            angles = [radians(h * deg) for h in heads]
            vel = [(sp * sin(a), -sp * cos(a)) for sp, a in zip(SPEEDS, angles)]
            depth = _steer(pos, target, vel, inside)
    n = 0
    for w, val in zip(bits[::-1], (x, y, fx, fy, *heads)[::-1]):
        n = n << w | val
    s.memory[1:] = n.to_bytes(len(s.memory) - 1, "little")
    return action if depth is None else Action(Depth(depth))


def _stoch(rng, u: float) -> int:  # random rounding keeps the error unbiased
    return int(u // 1) + (rng.random() < u % 1)


def _delta(a: float, b: float) -> float:
    return (b - a + 500) % 1000 - 500


def _dist(p, q) -> float:
    return hypot(_delta(p[0], q[0]), _delta(p[1], q[1]))


def _steer(pos, target, vel, inside: bool) -> int:
    gx, gy = _delta(pos[0], target[0]), _delta(pos[1], target[1])
    if hypot(gx, gy) > 60 and not inside:  # far: ride one current to any copy
        options = []
        for ax in (gx - 1000, gx, gx + 1000):
            for ay in (gy - 1000, gy, gy + 1000):
                for d, (vx, vy) in enumerate(vel):
                    ahead = ax * vx + ay * vy  # > 0: this current heads toward it
                    if ahead > 0:
                        miss = abs(ax * vy - ay * vx) / hypot(vx, vy)
                        options.append((ahead / (vx * vx + vy * vy) + miss / 5, d))
        return min(options)[1]

    def cost(a: int, b: int) -> float:  # near: two-day lookahead
        one = (pos[0] + vel[a][0], pos[1] + vel[a][1])
        two = (one[0] + vel[b][0], one[1] + vel[b][1])
        return _dist(two, target) + _dist(one, target) / 2

    return min((cost(a, b), a) for a in range(4) for b in range(4))[1]
