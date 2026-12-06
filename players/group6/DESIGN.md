# Group 6: adaptive memory layout

One strategy for every memory size from 1 byte to 1 KB. The layout is
computed once from `memory_size` (same for every jellyfish, so no
per-jellyfish state), and **every extra byte either adds the next field or
gives an existing field more bits**. Code: `adaptive.py` (`AdaptiveBrain`),
selected by `Player6.MODE = "adaptive"` (default). Lucy's `compact` /
`targets` / `legacy` modes stay available for comparison in `ablate.py`.

## What is worth storing

Memory only holds what a jellyfish cannot sense today. Zones-here, season,
day, birthday, depth, the current at its depth and capacity are free every
day, so they are never stored.

| Field | First appears | Grows into |
|---|---|---|
| Depth hints: depth that carried me into feeding / breeding, depth that carried me out | 1 B (2 bits each) | expands into full vectors at 3 B |
| Coarse current headings (founders sample all 4 in their first days; children inherit) | 2 B (2 bits = 90°) | up to 8 bits (1.4°) |
| Vectors to feeding centre and birthplace (birthplace is always in the breeding zone) + leftover bits | 3 B (31 km steps) | up to 12 bits/axis (0.24 km) + 4 leftover bits |
| Route planner (needs headings ≥ 5 bits) | 8 B | uses every finer bit above |
| Predator vector | 8 B (moved down from 10 B: on 120 paired runs it cut predator deaths by 65-73% and extinctions from 12-14 to 4) | same precision as the other vectors |
| Predator edge point: entry point of the last pass through the predator zone; on exit the chord fixes the centre | 18 B | — |
| Ocean grid: 1 bit per cell, "predator sensed here", measured from the feeding centre (so no extra position field), inherited by children | 17 B (4x4 cells), 20 B+ | rectangular, every spare byte: 64 B = 19x19, 1 KB = 90x89 cells (~11 km) |
| Genes: caution (predator penalty / hover radius) and restlessness (how often it switches while exploring), mutated slightly at birth | any slack bits | up to 8 bits each |

## Exact allocation

| Bytes | Layout (bits) |
|---|---|
| 1 | feed hint 2, breed hint 2, exit hint 2, was-in-target 1, feed-hint-known 1 |
| 2 | + headings 4 x 2 |
| 3 | vectors 5/axis, leftover 1/axis, feed found 1, gene 1 |
| 4 | vectors 7, leftover 1, gene 1 |
| 5 | vectors 8, leftover 3, gene 1 |
| 6 | + headings 4 x 2 (smarter "switch current" choice) |
| 7 | vectors 9, headings 3 |
| 8 | vectors 6, leftover 3, headings 5, route planner on, + predator vector |
| 9 | vectors 7, leftover 2, headings 6, predator vector |
| 10 | vectors 8, leftover 3, headings 6, predator vector |
| 11 | vectors 9, leftover 4 |
| 12 | vectors 10, leftover 3, headings 7 |
| 13–16 | headings 8, leftover 4, vectors 11 then 12; slack to genes |
| 17 | + 4x4 grid |
| 18 | edge point replaces the 4x4 grid (better predator centre) |
| 19+ | grid takes every whole byte after the header; the header's last partial byte goes to genes. Bits used: at least 97% at every size (most sizes 100%) |

## Behaviour by what is known

- Only hints: ride the hinted depth toward the seasonal target (with a little
  randomness); inside the target, hover on the slowest depth that did not
  carry it out; on exiting, switch away (with headings: take the current
  pointing back); in the predator zone keep going straight (with headings:
  fastest current in the same direction).
- Vectors, no planner: keep a current while it helps, otherwise switch (with
  headings: to the current pointing most toward the target).
- Planner: Lucy's compact route planner (two-current routes, hover/drift
  timing, predator push-away), with the predator grid and gene added to the
  cost.

## Measured changes (paired seeds, T1800/S205/J20 + T3600/S3/J10, cap 500)

Adopted:
- Predator vector from 8 B (8 B: +0.48, extinctions 14 -> 4 of 120; 9 B: +0.36).
- Route detour around the predator zone, 10 B+ (+0.16 to +0.19).
- `g4_style`, 1 B (ideas from groups 1/4): go deep inside the target, surface
  in the predator zone, after drifting out replay the entry current for 3
  days, search on fast currents only (switch 1 day in 12). +1.35 +- 0.49,
  extinctions 80 -> 53 of 120.
- `fast_explore`, 3-7 B with target unknown: same fast-only search, surface in
  the predator zone. Positive at every size in two rounds (+0.09 to +0.18 on
  100 seeds each); pooled about +0.13.

- `g4_two`, 2 B: the 1 B g4 rules also at 2 B: +1.29 +- 0.43, extinctions
  137 -> 93 of 200 (fast search alone with headings: -0.08).
- `surface_escape`, 3-7 B with target known: surface in the predator zone
  when outside the target. +0.52 (3 B), +0.78 (4), +0.43 (5), +0.36 (6),
  +0.56 (7); every 95% range above zero.

- High-cap check (cap 20000, T1800/S205/J20, score log1p(final)): the cap-500
  tests reward a fast start, the tournament rewards growth. At 1-2 B,
  `g4_capacity` (breed only with capacity left, else feed so juveniles
  mature) + `g4_breed_known` (a bit for "breeding current known", so young
  jellyfish search instead of riding a default current; the 2-bit return
  timer becomes a 1-bit "riding back" flag): +0.40 +- 0.39 on 100 fresh
  seeds, extinctions 33 -> 22 of 100. Reference on 50 seeds at 1 B: group 5
  alone mean 355 / median 26; ours mean 798 / median 38.

Rejected / left off:
- `capacity_target` at 3-4 B under the high cap: -0.71 (3 B), -0.60 (4 B);
  with `deep_hold` worse. Kept to 1-2 B only.
- Predator vector at 4-7 B (coarser vectors to make room, plus a detour in
  targets mode), high cap: -1.47 / -3.10 (4 B), -0.17 (5), -0.39 / -1.14 (6),
  -0.81 / -0.13 (7). Precision of the food/breeding vectors matters more.
  In 4 B oceans with the predator on the route, mean final is 34 vs 6695
  otherwise: still the main open gap at 4 B.
- `slow_hover` re-tested under the high cap at 3-7 B: +0.02, -0.14, +0.12,
  0, 0. No effect; stays off.
- Evolved 3-7 B settings off, high cap: -0.15 to -0.64. They stay on.
- Route planner squeezed into 4-7 B (coarser vectors for 3-5 heading bits),
  high cap: -3.87 (4 B), -1.08 / -3.79 (5), -1.38 (6), -0.03 (7, more
  extinctions). Rejected.

Same-seed standing (each group alone, 40 seeds, cap 20000, median final):
1 B ours 20 / g4 23 / g5 28 / g8 38; 3 B 44 / 232 / 28 / 52;
4 B 306 / 2478 / 582 / 52; 5 B 123 / 5486 / 1983 / 52;
6 B 1135 / 9684 / 9892 / 16362; 7 B 538 / 8239 / 9662 / 19998.
Open gap: 4-7 B growth (oceans with the predator on the route or where
currents cannot hold a position).
- `deep_hold` (3 B: always deep inside the target): -0.55.
- `g4_two = 3` (2 B: byte 2 remembers the current that met the predator and
  steers off it): +0.56 on 60 seeds, +0.02 on 100 fresh seeds; noise.
- `planner_escape` (8+ B: leave the predator zone fastest): +0.15 (8 B),
  +0.06 (16), -0.01 (64); not proven.
- `slow_hover` (mixed, -0.27 to +0.28).
- `capacity_target` (fall/winter: go to food when capacity is 0): +0.12 to
  +0.24 at 1-3 B but -0.09 at 4 B and about 0 at 6+ B; not proven.

## Status

Built 2026-12-03, measured 2026-12-04/05. Ruff and pytest pass. Nothing is pushed.
