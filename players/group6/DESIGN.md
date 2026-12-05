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

## Status / to measure

Built 2026-12-03. Checked: every size 1-1024 fits its memory and `act` never crashes; Ruff and pytest pass. Not yet measured in simulations. Each byte should beat the byte below it
and Lucy's compact mode at the same size; check with `ablate.py` on the same
seeds before trusting any tier. Nothing is pushed.
