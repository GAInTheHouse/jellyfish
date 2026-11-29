"""Estimate a zone centre from the in-zone sensor and the known radius.

Only the current estimate is stored. Every observation nudges it until it
agrees with what the jellyfish senses, so it keeps recalibrating on each visit
and also absorbs drift in the dead-reckoned position.
"""

from __future__ import annotations

from math import hypot

from core.constants import ZONE_RADIUS
from core.geometry import torus_delta, wrap

Point = tuple[float, float]

CROSSING_WEIGHT = 0.5
FIRST_SIGHT_LEAD = 0.8  # how far ahead of the entry point the centre is guessed


def _unit(dx: float, dy: float) -> Point:
    length = hypot(dx, dy)
    if length < 1e-9:
        return 0.0, 0.0
    return dx / length, dy / length


def first_estimate(pos: Point, velocity: Point, just_entered: bool) -> Point:
    if not just_entered:
        return pos
    ux, uy = _unit(*velocity)
    lead = FIRST_SIGHT_LEAD * ZONE_RADIUS
    return wrap(pos[0] + ux * lead), wrap(pos[1] + uy * lead)


def refine(
    center: Point, pos: Point, velocity: Point, inside: bool, was_inside: bool
) -> Point:
    """Return an updated centre given today's sensor reading at `pos`."""
    cx, cy = center
    if inside != was_inside:
        # The boundary was crossed somewhere on yesterday's step: put the
        # estimated boundary half way along it.
        mx, my = pos[0] - velocity[0] / 2, pos[1] - velocity[1] / 2
        ux, uy = _unit(torus_delta(mx, cx), torus_delta(my, cy))
        if ux or uy:
            tx, ty = mx + ux * ZONE_RADIUS, my + uy * ZONE_RADIUS
            cx += CROSSING_WEIGHT * torus_delta(cx, tx)
            cy += CROSSING_WEIGHT * torus_delta(cy, ty)
    dx, dy = torus_delta(pos[0], cx), torus_delta(pos[1], cy)
    distance = hypot(dx, dy)
    if (distance > ZONE_RADIUS) == inside and distance > 1e-9:
        # estimate contradicts the sensor: move it onto the boundary
        scale = ZONE_RADIUS / distance
        cx, cy = pos[0] + dx * scale, pos[1] + dy * scale
    return wrap(cx), wrap(cy)
