# Group 2 — strategy plan

## 0. Current strategy (baseline)

The original player is kept **unchanged** in git history (commit `1e38015`,
`players/group2/player.py`) as the reference to beat. It learns the four currents, dead-reckons its position from the
founder's birthplace, narrows each zone's centre on a 40×40 bitmap
(600 bytes), navigates with two-current legs and commutes feed → breed every
year. Offspring inherit the map.

Baseline numbers (seed 1, defaults otherwise):

| memory | 10J day | 100J day | result |
| -----: | ------: | -------: | :----- |
| 1024 B |     633 |      993 | hits the 2000 cap |
|   8 B  |       – |        – | extinct (falls back to a memoryless player) |

Why the milestones are already near the ceiling: births only happen in
winter (day 271+). Founders can earn at most 6 offspring in year 1, so
10J (100 jellyfish) can't be reached before the year-2 winter (day 631),
and 100J not before the year-3 winter (day 991). The baseline is within 2
days of both. **The open ground is memory**: it needs 700 bytes and does
nothing useful below that. The plan below keeps the same population curve
while fitting the whole strategy in a few dozen bytes.

## 1. Zone entry — timing with currents and seasons

- Travel time to any target is the length of the best two-current route
  (current A for p days, then B for q days), already computed by the planner.
- **Feeding:** head there as soon as there's nothing better to do (spring,
  or after breeding). Arriving early costs nothing because the jellyfish
  holds its position, and summer (day 91) is when eating starts.
- **Breeding:** leave the feeding zone just in time:
  `depart = 271 − travel_days − buffer`, where `buffer` is a gene (0–21 days).
  The jellyfish waits in the (safe part of the) feeding zone through fall
  instead of loitering in the breeding zone.
- **Unavoidable drift:** if no mix of currents cancels out (all four point
  into one half of the compass), the jellyfish can't hold position. Both
  zones then use a *moving* target that drifts at the slowest achievable
  velocity and passes the zone point mid-window: mid-summer for feeding, and
  just after winter starts for breeding. Departure is timed to reach that
  moving target on day 271, rather than arriving early and drifting out
  before winter.

## 2. Reproduction — variation and spawn points

- **Genes in memory (8 bits):** spawn direction (3 bits), spawn radius
  (2 bits), departure buffer (3 bits). Founders draw them at random.
- **Mutation:** a newborn flips one random bit of each gene with
  probability `MUTATION_RATE` (20%), using `self.rng`. Lineages whose genes
  work produce more offspring, which is a simple GA where reproduction is
  the selection step. This avoids every jellyfish locking into the same
  possibly bad choice (a local optimum).
- **Spawn point:** the parent picks the point in the breeding zone with the
  **shortest route to the feeding zone**, so the children start closer.
  Candidates sit on a ring inside the zone (radius and rotation set by the
  genes). Any candidate in or near predator water is skipped.

## 3. In the zone — arrival, stay and no-go areas

- **Feeding:** stay all summer. Every eating day after the first 30 of a
  jellyfish's life is worth 0.1 offspring, so leaving early is never worth it.
- **Breeding:** arrive at the start of winter and stay only while
  `reproduction_capacity > 0` (one birth per day). With capacity 0, leave
  straight for the feeding zone; with no capacity after summer, skip
  breeding entirely.
- **Predator no-go:** the predator zone's estimated centre is kept like any
  other zone.
  - Targets inside a zone are pushed away from it (`safe_point`).
  - Hold steps refuse to move into it plus a margin.
  - Routes pay 40 travel-days per predicted predator day.
  - Spawn candidates in the overlapping part are skipped.
- **Estimate goes wrong:** if a jellyfish reaches its spawn point in winter
  and finds it isn't in the breeding zone, it drops that point and targets
  the corrected zone centre.
- **No wasted capacity:** births are held back for the spawn point for at most
  10 winter days. After that the jellyfish reproduces anywhere inside the zone.
- **Predator contact:** stepping into predator water cancels the stored route
  (planned before the danger was known) and replans around it.

## 4. Memory — bits instead of floats

All state is one packed bit field (`JellyState`, section 1 of
`player.py`), decoded at the start of
`act` and re-encoded at the end:

| field | bits | note |
| :---- | ---: | :--- |
| flags (initialised, 4 × heading known, 3 × zone seen, spawn chosen) | 9 | |
| goal + two route legs (2 depths + 2 day counts) | 22 | |
| position x, y | 2 × 16 | ~0.015 km steps, so rounding drift is negligible |
| current headings | 4 × 6 | 5.6° steps; only used for planning, since dead reckoning uses the exact sensed velocity |
| feeding, predator centres | 2 × 20 | 10 bits per coordinate (~1 km) |
| breeding centre | 16 | offset from the origin, 8 bits per axis (2 km steps, ±256 km) |
| last point inside feeding | 20 | fixes the centre estimate when it's badly wrong |
| last point inside breeding | 18 | offset from the origin, 9 bits per axis (2 km steps, ±512 km) |
| spawn point | 18 | offset from the origin, same as above |
| chord tracking (3 × was-inside, owning zone, one shared entry point) | 25 | see below |
| visited waypoints | 16 | one bit per lattice point |
| genes | 8 | |

That is 248 bits, **31 bytes**, against the baseline's 700.

### How the 38 → 31 byte savings were made

| change | bits saved |
| :----- | ---------: |
| Breeding points stored as offsets from the origin | 8 |
| One chord entry point shared by all three zones | 41 |
| Departure day recomputed every day instead of stored | 7 |
| ~~Headings at 5 bits instead of 6~~ (tried, reverted) | 0 |
| **total** | **56** (304 → 248 bits) |

- **Breeding offsets.** Every founder is born inside the breeding zone, and
  the founder's birthplace is the origin of its frame. So the true breeding
  centre is always within 200 km of (0, 0), and any point in the zone (an
  inside point or a spawn point) is within 400 km. Storing signed offsets
  from the origin needs fewer bits than full torus coordinates.
  - The 200 km fact is also used as a constraint: every new
    breeding-centre estimate is pulled back inside that circle.
  - Because offsets are stored with a bias, all-zero memory no longer
    means (0, 0). Founders write their origin explicitly on day 1.
- **Shared chord entry.** A jellyfish can only be on one straight pass at a
  time, so one entry point is enough. A 2-bit field records which zone owns
  it. If zones overlap and a second one is entered mid-pass, the first one
  keeps the chord, except that the predator zone always takes it over. An
  accurate predator estimate is what keeps jellyfish alive, and feeding and
  breeding estimates also get daily projection updates while the jellyfish
  holds inside them. The chord is dropped when the jellyfish changes depth.
- **Departure recomputed.** Each day in fall, while still waiting, the
  jellyfish plans the route from where it is now to its spawn point and
  leaves once `day ≥ 271 − travel_days − buffer`. This costs one route plan
  per waiting jellyfish per day, in exchange for 7 bits.
- **5-bit headings: tried and reverted.** Headings only feed the route
  planner, but they also decide whether a planned route skirts the predator
  zone. With 11.25° steps a prediction can be off by about 20%, so routes
  clip predator water.
  - Seed 2 went extinct, and seed 16 fell from 828 survivors to 46.
  - Predator deaths more than doubled.

  At 6 bits the layout is 248 bits, which still rounds to 31 bytes, so the
  extra precision costs nothing. To try again, change `HEADING_BITS` and the
  four `heading_*` widths in the `LAYOUT` table in `player.py`.

**Zone centres without bitmaps.** Each zone keeps a single point estimate.

- **Chord update.** A straight pass through a zone gives its entry and exit
  points. The centre lies on the chord's perpendicular bisector, at
  sqrt(R² − h²) from the midpoint (h = half the chord). Of the two candidate
  points, it keeps the one nearer the old estimate. The chord is discarded
  if the jellyfish changes depth mid-pass. This takes the predator estimate
  from about 50–120 km of error to a few km, and it is what stopped
  founders being eaten in seed 2.
- **Projection update**, every day: if the jellyfish is inside but the
  estimate is more than R away, the estimate moves toward it until it's
  within R. If it's outside but the estimate is less than R away, the
  estimate moves away to exactly R.

Together that's 42 bits per zone instead of 1,600.

**Exploration without bitmaps.** It tours a 4×4 lattice of waypoints
(250 km spacing, in the founder's own frame). Every 200 km disc contains a
lattice point, so the tour is guaranteed to find the feeding zone. It always
heads for the unvisited waypoint with the shortest route, and a 16-bit mask
records which ones are done. Only founders ever explore; offspring inherit
the map.

**Moving short distances.** Two-leg routes are rounded to whole days, so a
45 km hop can come out as a 40-day loop around the torus. Within 120 km the
jellyfish therefore steps greedily instead, looking two days ahead. Looking
only one day ahead stalls when every single move overshoots sideways.

## 5. Evaluation

Everything the player needs is in the single file `player.py`, in four
sections: memory, geometry, the small-memory fallback, and the player.
The dev tools sit alongside it. `compare.py` loads the original player
straight from git history and runs it against the new player in the same
ocean over
many seeds and memory sizes, and reports 10J/100J days, final population
and extinctions:

```bash
uv run python players/group2/compare.py --seeds 20 --memory 31 --baseline-memory 1024
```

### Results (20 seeds × 1,440 days)

| | baseline (1,024 B) | 38 B version | **31 B version** |
| :-- | --: | --: | --: |
| seeds reaching 10J | 18 / 20 | 19 / 20 | **20 / 20** |
| median day to 10J | 634 | 633 | 634 |
| seeds reaching 100J | 16 / 20 | 16 / 20 | 16 / 20 |
| median day to 100J | 995.5 | 995 | 995 |
| extinctions | 0 | 0 | 0 |
| total predator deaths | 424 | 778 | 902 |
| CPU time (all 20 runs) | 215 s | 1,130 s | ~1,280 s |

Per seed (31 B vs baseline):
- **About a year earlier to 10J** on seeds 4 (635 vs 991), 14 (647; the
  baseline collapsed to 37), and 18 (635 vs 991).
- **About a year earlier to 100J** on seeds 10 and 15.
- **Seed 2:** the hardest ocean (drift-only currents, predator zone between
  the zones) now reaches 10J, with 284 survivors against the baseline's 61.
- **Behind on 3 seeds.** Seed 16 never reaches 100J (828 vs 2,000
  survivors). Seeds 5 and 19 end smaller.
- **The rest match within a few days.**

### Known weaknesses

- About twice as many predator deaths as the baseline: the predator
  estimate is still coarse before its first chord.
- About 6× slower: route planning, the daily departure check and the
  two-day lookahead run in Python for every jellyfish.
- At the default `-M 8` it still uses the memoryless fallback.

## Next steps

- An 8-byte version (the default `-M`): 12-bit coordinates, no
  inside-points, and zone centres re-anchored on every visit.
- Tune the mutation rate and gene ranges with `compare.py`.

## Memory slabs

Memory can be anything from 1 to 1024 bytes, so the player picks a strategy
by memory size ("slab"). Each slab is the one that scored best in our tests
for that range.

| memory (bytes) | strategy |
| -------------: | :------- |
| 31 and up | full strategy above: learned map, two-current routes, genes |
| 27-30 | same, without the "last inside" points |
| 24-26 | also no stored spawn point or spawn genes (recomputed daily) |
| 21-23 | also no chord tracking |
| 19-20 | also lattice visited in order (4-bit index), no buffer gene |
| 6-18 | dead reckoning with one feeding point (`low_memory.navigate`) |
| 1-5 | portfolio of six 1-byte algorithms; lineages keep the one that works (`low_memory.one_byte`) |

`layout_for(memory_size)` picks the richest layout that fits. A field a
layout drops is not stored: it starts every day at its default. The decision
logic is the same in every layout. Below `SLAB_MIN_BYTES` (19) the player
hands over to `low_memory.py`: its simpler steering survives on more maps
than our 8-18 byte layouts (which are still in `SLABS` but unused).

### Robustness on unusual maps

- **Currents on one line.** If all four currents are (nearly) parallel, no
  two-current route exists. The planner then rides the line to the point
  closest to the target (`_line_route`), and exploration just takes the
  fastest current.
- **Leaving the predator zone.** Inside predator water, if another current
  gets out at least 1.5x and 2 days faster than the plan, take it
  (`_escape_depth`).
- **Already in the zone.** A jellyfish inside the zone it wants holds there
  instead of planning a long trip to the estimated centre.

### Results

38 maps (class maps plus 20 generated ones: random, near-collinear
currents, predator on the route / in a zone, zones 410-600 km apart, wrap
edges), 3-year lifespan, 10 founders, 1100 days, cap 300, 2 seeds each:

| memory | strategy | runs alive | mean final |
| -----: | :------- | ---------: | ---------: |
| 8-16 | old compact layouts | 52-55 / 76 | 138-163 |
| 8-18 | `low_memory.navigate` (used) | 69 / 76 | 190 |
| 19-30 | compact layouts (used) | 62-65 / 76 | 218-225 |

At 31 bytes the population reaches the cap on about 30 of the 38 maps.
Still hard: collinear currents that run through the predator
(`classic_collinear`), a predator inside the feeding zone, and zones that
currents barely reach.
