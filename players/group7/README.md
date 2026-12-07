# Group 7 jellyfish

Every jellyfish keeps a small map in its memory and hands it to its
offspring. Founders build the map, and their descendants start life already
knowing where food, home and danger are.

## How a jellyfish thinks

**Where am I?** Each day it adds yesterday's current (sensed exactly) to its
position. Positions are relative to the lineage's own frame and wrap around
the ocean like the ocean does. They are stored as fixed-point fractions, and
rounding is stochastic, so rounding errors cancel out instead of building up.

**Where are the zones?** The radius (200 km) is known, so every daily in/out
reading constrains each zone's centre:

- Inside a zone means its centre is within 200 km of us. Outside means it is
  farther.
- With a few bytes, each centre is a point estimate. When a reading
  contradicts it, the estimate is projected back onto the 200 km circle.
- With spare memory, each zone gets a grid of candidate centres, and every
  reading crosses off the cells it rules out (`grid.py`).
- The breeding centre doubles as the frame's origin on small layouts. A
  founder starts inside the breeding zone and a newborn is born there, so
  the origin is a free, proven "home". Moving that estimate shifts the whole
  frame, maps included.

**How do I get there?** Currents only flow one way, so routes are mixes of
two currents that add up to the displacement to some wrap-around copy of the
target (`planner.py`).

- Routes are replanned every day, which makes them self-correcting.
- A route can be ridden interleaved (a straight line) or one current first
  (two dog-legs). One day in the predator zone costs as much as 30 days of
  travel. Routes give the predator estimate a 75 km berth without a predator
  map (the estimate is often 70-120 km off) and 25 km with one.
- In oceans where the currents can't cancel out, a jellyfish holds station by
  drifting slowly along a track through the zone. Before summer, and before
  winter births, it waits upstream, so the drift carries it through the zone
  exactly when it is needed. It only loops back around the ocean if staying
  would carry it out of the zone too early.

**What do I do today?** No mode is stored; it follows from memory and the
calendar:

| Mode | When | What |
|---|---|---|
| EXPLORE | founder, food not found yet | days 1-4: ride each depth to learn the currents; then ride one of two fast, non-parallel currents, switching at random about every 12 days (founders fan out; beat the old waypoint lattice 32 to 25 year-1 young over 60 oceans) |
| ROUTINE | food known (newborns from birth) | spring and summer: hold in the feeding zone and eat; fall and winter with capacity: hold in the breeding zone and breed |
| escape | inside the predator zone, unless feeding or breeding there | ride the current that leaves the predator disc soonest |
| seasonal | all currents within a 25 degree cone | no route can steer, so do what Group 1 does: sit (slowest current) in the zone the season needs, race (fastest) otherwise |

## What is stored

| Memory | Compact fields (bits per axis) | Zone maps |
|---|---|---|
| 512-1024 B | position 24, headings 12, food 12, home 12, predator 12 (22 B) | 36x36 (512 B) or 40x40 (1024 B) grid for each zone |
| 256 B | same 22 B | 24x24 grid for each zone |
| 128 B | 19 B layout | 28x28 predator grid |
| 64 B | 14 B origin-as-home layout | 20x20 predator grid |
| 32 B | 19 B layout | - |
| 10-18 B | the same fields with less precision (10, 12 or 14 B layouts) | - |
| 8-9 B | position 9, headings 6, food 6, predator 4 (63 bits) | - |
| 4-7 B | smaller versions of the 8 B layout (4 B: position 6, headings 3, food 3) | - |
| 1-3 B | no map: seasonal pacing that remembers which current found food and which found home, trying another after 48 fruitless days; the young inherit it | - |

Grid sizes are worked out from the free bytes (`grid.memory_plan`), so any
size in between (e.g. 128, 256, 512) gets the largest maps that fit.

The 8 B split was chosen by comparing eight candidate splits over 30 oceans.
Fine current headings win: the planner routes with them every day, and with
4 bits two currents 10 degrees apart can look identical. Going from 4 to 6
heading bits raised the 8 B mean population by 19%, even though the food and
predator centres got coarser. Measuring chords across zones (an earlier
design) cost more in detours than it gained.

Example: the 8 B memory of a jellyfish at (250, 731) km with currents at
222/342/300/20 degrees, food at (561, 345) and the predator at (966, 854):

```
x 010000000  y 101110110  headings 100111 111101 110101 000100
food known 1  food 100100 010110  predator 1111 1110  (1 spare bit)
```

## Results

### This round: every group, every tournament memory size

Each group alone, random oceans seeds 1-6, 10 founders, S=3, 1080 days,
cap 5000; mean final population (`results/all_groups_all_memory.csv`).

| Memory | G1 | G2 | G4 | G5 | G8 | G10 | **G7** | G7 rank |
|---|---|---|---|---|---|---|---|---|
| 1 B | 96 | 2 | 16 | 15 | 26 | 12 | **97** | 1 |
| 2 B | 96 | 2 | 44 | 15 | 20 | 12 | **97** | 1 |
| 4 B | 96 | 2 | 84 | 98 | 20 | 25 | **64** | 4 |
| 8 B | 224 | 2 | 416 | 709 | 976 | 556 | **1113** | 1 |
| 16 B | 224 | 2 | 416 | 887 | 849 | 542 | **1051** | 1 |
| 32 B | 224 | 1154 | 416 | 1009 | 849 | 514 | **998** | 3 |
| 64 B | 224 | 1154 | 416 | 1000 | 849 | 514 | **1110** | 2 |
| 128 B | 224 | 1154 | 416 | 978 | 849 | 514 | **1039** | 2 |
| 256 B | 224 | 1154 | 416 | 981 | 849 | 514 | **1197** | 1 |
| 512 B | 224 | 1154 | 416 | 981 | 849 | 514 | **1164** | 1 |
| 1024 B | 224 | 1154 | 416 | 981 | 849 | 514 | **1218** | 1 |

(G7 numbers are with the risk gene; the rest from
`results/all_groups_all_memory.csv`.) Above 32 B the top three are within
noise of each other per ocean. At 4 B over 20 oceans we trail Groups 4 and 5
(short: 195 vs 248/262; long: 1967 vs 2962/2159): 6-bit positions drift.

One-year lifespan (S=1, 1800 days, seeds 1-6), mean final population:

| Memory | G1 | G2 | G4 | G5 | G8 | G10 | **G7** |
|---|---|---|---|---|---|---|---|
| 8 B | 2 | 0 | 3 | 1459 | 12 | 6 | **2954** |
| 64 B | 2 | 14 | 3 | 1655 | 7 | 8 | **2335** |

Changes this round, each A/B tested before keeping:
- random two-current search (short setting, 20 oceans: 1413 -> 1515 at
  8 B, 1360 -> 1689 at 64 B; class maps classic 2168 -> 3494, sheltered
  2552 -> 3813 at 8 B);
- search currents must not be parallel (slow_lane 10 -> 1490,
  heavy_overlap 654 -> 1915);
- seasonal fallback when currents lie in a 25 degree cone (collinear class
  maps 2-4 -> 30-46, Group 1: 34-48);
- learned-current strategy for 1-3 B and a 4 B layout;
- birth timing (`timing.py`): a baby born on winter day b dies on day b of
  a later year, so with short lifespans early babies die before their own
  winter's births are done. Parents hold births (reproduce=False) until the
  baby's first breeding winter is long enough. S=1: 8 B 29 -> 3660, 64 B
  168 -> 2634; no change for S >= 1.5. Counting later winters too cost 8% at
  S=3 over 1080 days, so only the first counts;
- inherited risk gene (16 B and up, last byte): how many travel days one
  predator day is worth (10/30/60/120). Founders draw it at random, the young
  inherit it with a 10% chance of a redraw. Mean 1497 -> 1688 at 16 B,
  1574 -> 1658 at 256 B; geometric mean +20-50%. Worth a byte even at 64 B
  (smaller layout, 1399 -> 1446).

Tried and dropped: waiting nowhere upstream (-44% on hard oceans), slow
drift when no route avoids the predator, a predator-free chord hold, a
trip-time deadline for waiting upstream (-26%), random gene mutation at
1 B, Levy (inverse-square) search run lengths (no change over 100 oceans), a
farther first guess of the predator centre (no change), and low-discrepancy
position rounding (mixed). At 4 B, a Group 4 style layout (food relative to
the jellyfish at 16 km, home relative to food, no stored position) held food
better but lost home: the 6-bit relative point random-walks and home gets
too few readings to correct it. 20 oceans: short 136 vs 195, long 2016 vs
1967, so the absolute layout stays. About 15-19% of founders are eaten before they
find food; with no current pointing back the way they came, most of that
is unavoidable.

### Earlier round

30 random oceans (seeds 1-30), 10 founders, 3-year lifetime, 1080 days,
population cap 10,000 (`results/eval_final_30_oceans.csv`). "Typical" is
the geometric mean, which is not dominated by a few easy oceans.

| Memory | Extinct | Median | Mean | Typical | Seed 2 | Mean before this round |
|---|---|---|---|---|---|---|
| 8 B | 0 | 1083 | 1271 | 812 | 18 | 1046 |
| 22 B | 0 | 1283 | 1286 | 801 | 36 | 1228 |
| 64 B | 0 | 1315 | 1264 | 852 | 163 | 1174 |
| 1024 B | 0 | 1478 | 1380 | 984 | 282 | 1306 |

What moved the numbers this round: 6-bit current headings at 8 B (+19%
there), waiting upstream for winter births where currents never cancel
(seed 2 is one such ocean), and a predator berth that depends on whether a
predator map is kept. Seed 2 (every current flows north, so the slowest
drift is 5 km/day) is still the hardest ocean.

Head to head on the day-1 class settings (`-J 100 -S 205 -T 1800 --seed
95527 --max_population 10000`), each group run on its own. With 100
founders, "100J day" is the day the cap is reached:

| Group | Memory | 10J day | 100J day | Eaten |
|---|---|---|---|---|
| Group 7 | 8 B | 632 | 1049 | 480 |
| Group 7 | 1024 B | 632 | 993 | 388 |
| Group 2 | 1024 B | 666 | 1031 | 53 |
| Group 3 | 1024 B | 992 | 1712 | 850 |
| Group 2 | 8 B | - | - | 139 (dies out) |
| Group 3 | 8 B | - | - | 100 (extinct) |

This ocean has very slow one-way drift, and the current hold rule is tuned
for the random-ocean average: here 8 B reaches the cap 55 days later than
the previous version did (994), and more jellyfish are eaten. Capping the
wait point at the zone centre fixes this ocean but costs about 4% on the
30-ocean average.

## Files

- `player.py`: daily loop, zone learning, mode logic
- `planner.py`: routes, holding station
- `tiny.py`: strategy for 1-3 B
- `timing.py`: when in winter to give birth
- `bench.py`: run every group alone across seeds, memories and maps
- `grid.py`: candidate-centre maps and the memory plan
- `memory.py`, `bits.py`: decoding and encoding the memory bits
- `geometry.py`: torus and disc geometry
- `evaluate.py`: seeded parallel evaluation that writes a CSV to `results/`
- `tests/`: unit tests

## Commands

```bash
uv run python -m pytest players/group7/tests          # unit tests
uv run python players/group7/evaluate.py --seeds 1-30 --memory 8 22 64 1024 --days 1080 --cap 10000
uv run main.py --players 7 -M 8 --gui                  # watch it
```
