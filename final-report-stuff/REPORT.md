# Factual notes for the group 3 report

These notes cover the problem mechanics, the scoring, the saved experiments, and the shipped player. They are source material for the report writer. They are not the course report.

Each claim is tagged READ FROM CODE, READ FROM RESULTS FILE, or INFERRED. A path and line range, or a commit, is given so the claim can be checked. If a fact is not in the code, the saved files, or the pull request text, the note says NOT FOUND.

The shipped player is commit `6431fc9` (9 December 2026, 10:55:35 AM Eastern). Times below are Eastern (UTC−5).

## How to read a tag

READ FROM CODE means the sentence is a direct reading of a file. READ FROM RESULTS FILE means the number was computed from a CSV or a class log that was already in the repository. INFERRED means a conclusion drawn from those sources. It is not a new measurement.

## Contents

1. Simulator rules
2. Official scoring and class results
3. Final player specification
4. Fixed map definitions
5. Saved results
6. Unit tests
7. Why the choices were made
8. Git facts
9. Trajectory data
10. Claims with no saved result
11. Open questions

## Surprises and conflicts

The only saved nine map grid is `players/group3/results/maps_20261207_232413.csv`, dated 7 December. READ FROM RESULTS FILE. Alive out of 45 is 25, 27, 27, 32, 32, and 35 at 1, 2, 4, 8, 16, and 1024 bytes. Wraparound is 0, 0, 0, 2, 2, and 5 out of 5 at those sizes. There is no results file dated 9 December. The scores 4 bytes 28, 8 bytes 33, 16 bytes 34, and 32 bytes and above 35, and wraparound 3 of 5, appear only in the text of pull request 7. They are not in a CSV.

Pull request 5 names that 7 December file as the shipped grid, then calls the day column "day to 100" and defines it as the day the population first reaches 10 times J. For J = 10 that is 100 jellyfish, which is the column `day_reached_10J`. The map CSVs do not have `day_reached_100J`. A day to 1000 jellyfish is NOT FOUND for the map grids.

Two medians in that pull request are rounded off the CSV. At 1 byte the survivor median of `day_reached_10J` is 1354.5, and the pull request prints 1354. At 8 and 16 bytes the survivor median of predator deaths is 145.5, and the pull request prints 146. Births match exactly.

The 4 December bake off file matches the alive counts and the birth medians in pull request 4. The predator death medians in that pull request match the median over all 10 seeds, including the seeds that die. The median among survivors is higher. The pull request does not say which set the death column uses. The day column matches `day_reached_10J` among seeds that reached it, not `day_reached_100J`.

No tournament results file is in the repository. `tournament.py` on later `origin/main` describes a ranking, and it has no filled leaderboard. `resultsday3` has no Group 3 block. `results.txt` has no command line.

`maps/slow_lane.json` is named in `maps_20261207_full.csv` and is not in the current `maps/` tree.

`players/group3/docs/algorithm.md` line 163 still says that below 16 bytes the jellyfish stays at deep, and it describes float, 64 byte, 32 byte, and 16 byte packs that `read_memory` no longer uses. Pull request 5 describes that 7 December player, including a 16 byte pack with no predator center. The shipped prefix at `6431fc9` stores a coarse predator center from 10 bytes, and `pos_yf` first fits at 61 bytes. Pull request 7 says the float pair fits at byte 60.

Files under `final-report-stuff/results/` other than the pytest log and `layout_fields.md` were produced while drafting this note. They are not team results.

## 1. Simulator rules

Source is the course simulator. The README section "Rules as implemented" (`README.md` lines 137 to 173) matches the engine. Line numbers below are `core/engine.py` unless another file is named. READ FROM CODE throughout this section.

### Seasons

`core/constants.py` lines 8 to 9: 360 days in a year, 90 days in a season. `core/seasons.py` lines 17 to 29: day of year is `t % 360 + 1`, year is `t // 360 + 1`, and the season is `(day_of_year - 1) // 90`.

| Day of year | Season |
| --- | --- |
| 1 to 90 | spring |
| 91 to 180 | summer |
| 181 to 270 | fall |
| 271 to 360 | winter |

`FALL_FIRST_DAY` is 181 (line 19).

### When eating counts

Lines 250 to 255. Eating happens only when the season is summer, the start of day position is inside the feeding zone, and `action.eat` is true. The group eat counter increments on that day. If `eat_days_total` is already at least 30, `summer_feed_days` increments, and only then does `eat_days_total` increment. The day that brings the lifetime total from 29 to 30 does not increment `summer_feed_days`. The drift is later (lines 280 to 288), so a jellyfish does not eat a zone it enters only because of today's move.

### The 30 day maturity rule

`EAT_DAYS_TO_MATURE` is 30 (`core/constants.py` line 17). `Jellyfish.is_mature` is `eat_days_total >= 30` (`core/jellyfish.py` lines 47 to 48). Those 30 days can span more than one summer. They are not cleared on day 181. Only `summer_feed_days` is cleared then.

### Offspring capacity, and whether it carries

Lines 132 to 137. On day of year 181, before any action, every living jellyfish gets

`capacity = summer_feed_days // 10`

and then `summer_feed_days = 0`. The divisor is `EAT_DAYS_PER_OFFSPRING` (10, `core/constants.py` line 18). The assignment replaces `capacity`. It does not add leftover capacity from the previous winter. The next fall therefore drops unused capacity. The README says the same thing (lines 164 to 165).

A birth spends one capacity and is refused if the start of day position is inside the predator, in which case capacity is kept (lines 257 to 278). A birth is also skipped, without spending capacity, when the group is already at `max_population`.

### Order inside a turn, and when the current moves

`_step_group`, lines 199 to 289, for each living jellyfish:

1. Old age, if `t - birth_t >= lifetime`. The jellyfish is removed and does not act (lines 200 to 203).
2. Sense feeding, breeding, and predator at the start of day position (lines 205 to 209).
3. Predation, if that position is inside the predator (lines 211 to 214).
4. `act()` (lines 234 to 248).
5. Eat (lines 250 to 255).
6. At most one offspring (lines 257 to 278).
7. Drift by the chosen depth's current, then wrap onto the torus (lines 280 to 288).

The snapshot heading is the current at the depth already stored on the jellyfish, which is the depth chosen on the previous day (line 216), not the depth chosen today. The newborn is appended after the parent's drift and is not moved on the birth day (line 292). `self.t` increments after the groups finish (lines 143 to 145).

### When old age is checked

Lines 200 to 203. It is the first check of the day, before sensing, predation, and `act`. Lifetime days are `max(1, round(lifetime_years * 360))` (`core/runner.py` lines 40 to 42). A founder born at `t = 0` with a 3 year life fails the check when `t >= 1080`.

### Predation, and what "inside" means

Lines 211 to 214 and 186 to 193. The roll is after sensing and before `act`. The probability is 0.05 (`PREDATION_PROBABILITY`, `core/constants.py` line 15). "Inside" folds each axis when the gap is larger than half the ocean, then compares squared distance with the squared radius. The radius is `ZONE_RADIUS`, 200 km (`core/constants.py` line 5). Map JSON does not carry a radius. `MapArgs` stores centers and headings only (`core/args.py` lines 62 to 78).

### Memory copied to offspring, and the birth calendar

`_new_jelly`, lines 84 to 105. The baby gets `bytearray(parent.memory)`, a copy, the parent's start of day coordinates, and `action.depth`. `birth_t` is `self.t`, the day index being simulated, before `self.t` increments. `core/jellyfish.py` lines 41 to 44 set `birth_doy = birth_t % 360 + 1` and `birth_year = birth_t // 360 + 1`. Founders are created at `t = 0` (lines 77 to 81), so their birth day is 1 and their birth year is 1. They start at the surface with zeroed memory. Start positions are shared by every group and lie in the breeding zone outside the predator (`core/runner.py` lines 15 to 25).

The baby does not act on the birth day. `age_days` is derived in `core/snapshot.py` lines 46 to 48.

## 2. Official scoring and class results

### What one run prints

READ FROM CODE. `main.py` prints a table. The README (lines 40 to 50) lists the defaults: T = 3600 days, M = 8 bytes, S = 3 years, J = 10, max population 2000, seed from the clock. There is no rank column. The columns are final population, peak, births, eaten, old, the day the population first reached 10 times J, the day it first reached 100 times J, and player time. Those fields come from `GroupStats.to_dict` (`core/stats.py` lines 35 to 49) plus `time_used` (`core/engine.py` line 337). The milestones compare population with 10 times and 100 times the initial count (`core/stats.py` lines 31 to 33).

NOT FOUND: a ranking function inside `main.py`.

### Tournament code, and the missing leaderboard

READ FROM CODE. `tournament.py` is on `origin/main` at commit `4e086d9` (11 December 2026, 5:35 PM Eastern). It is not part of the 9 December player. The working tree of this branch does not contain a filled tournament output.

The default grid in that file is groups 1 through 10, memories 1, 2, 3, 4, 5, 8, 16, 32, 64, 256, and 1024, J = 10, lifetime 2 years, checkpoints at 2, 5, 10, and 15 years of one long run, random seeds 1 through 5, and every `maps/**/*.json`. `--full` changes J to 10, 40, and 100, and lifetime to 1, 1.5, 2, and 15 years. A group stops once its population reaches 10000. The summary sorts groups by mean final population, descending (`_table` in that file). It also reports the fraction that survived, the fraction that reached 10J and 100J, and the median day of those milestones among runs that reached them.

NOT FOUND: `results/tournament/results.jsonl`, `results.csv`, or `summary.md`. There is no leaderboard to copy, and no per configuration tournament row for group 3.

### Class logs

READ FROM RESULTS FILE.

`resultsday1.txt` line 1: `uv run main.py --players -J 100 -S 205 -T 1800 -M 1024 --seed 95527 --max_population 10000000`. The `--players` flag has no player id before `-J`. Group 3 is line 8: final 16370, peak 16408, births 16948, eaten 678, old 0, 10J day 992, 100J day 1712, time 467.408 seconds.

`resultsday2.txt` line 1: `uv run main.py --players 10 -J 20 -S 205 -T 1800 -M 64 --seed 2 --max_population 10000000`. Group 3 is line 25: final 0, peak 20, births 3, eaten 23, old 0, no milestone days, time 1.145 seconds. `-S` is lifetime in years (`core/parse_args.py` lines 59 to 64), so 205 years is 73800 days. With T = 1800, old age cannot fire. The row's deaths are all predation (old is 0).

`results.txt` has no command line. Group 3 final population is 0 on seeds 1 through 7 (lines 7, 22, 37, 52, 67, 82, and 97). Seeds 8, 9, and 10 are headers only (lines 106 to 108). The configuration is NOT FOUND.

`resultsday3` is on `origin/main`. The command is a GUI run of J = 20, S = 1.5, T = 1800, M = 1, map `maps/group3/sheltered.json`. Groups 1, 2, 4, 5, 6, 7, 8, 9, and 10 have rows. Group 3 is NOT FOUND in that file.

## 3. Final player specification

Shipped tree: `6431fc9`. The player keeps no per jellyfish state except `snapshot.memory` (`players/group3/player.py` lines 96 to 97). READ FROM CODE throughout this section.

### 3a. Policy by memory size

Dispatch is `Player3.act` (lines 120 to 145), `_choose_action` (lines 147 to 164), and `shuttle_act` (`players/group3/tiny.py` lines 635 to 649).

| Bytes | What the shipped player runs | Gates that apply |
| --- | --- | --- |
| 1 | Sweep, unless lifetime is exactly 720 days, in which case `one_byte_recovery` replaces the action | Sweep cycle below. Recovery only when S is 2 years. |
| 2 | Even Pace and Atlas split (`_stack`) | School coin. Offspring inherit the mark. |
| 3 | The same function as 2 bytes. `_stack` does not read the third byte. | Same as 2. |
| 4 | `_stack_second_atlas`. Founder slot 1 is forced onto Atlas. | Same Pace and Atlas bodies. |
| 5 to 7 | The same function as 4 bytes, because memory is still below 8. | Same as 4. |
| 8 | The mode machine. Below 8 bytes the shuttle was the whole player. | Pace gates in `choose_depth`. Season, predator, sprint, rim, park. Late birth and the age deadline only when lifetime is exactly 360 days. |
| 9 to 15 | The same machine. Extra prefix fields appear at the bytes in section 3b. Headings stay 5 bit until all four 8 bit headings fit, which is 15 bytes. | Predator center fits at 10 bytes. Feeding anchor fits at 11. |
| 16 | The same machine. `quadrant_known` fits. The plan does not (`plan0` needs 17 bytes), so the comb clock is age (lines 991 to 992). | Late birth still applies at exactly 16 bytes and a 1 year life. |
| 17 to 31 | The same machine. All four plan bytes fit at 20 bytes. The plan cursor fits at 21. The 0.1 km feeding center fits at 25. The 0.1 km breeding center fits at 29. | Age is no longer the comb clock once `plan_cursor` fits. |
| 32 | The same machine. `pred_x16` fits and `pred_y16` does not (33 bytes), so the 0.1 km predator pair is not decoded. The 4 bit predator center from byte 10 is still the one in use. The 5 bit eat counter is still the one in use (the 8 bit counters need 36 bytes). | Same gates. Late birth does not apply. The code checks memory 8 or 16 only. |
| 64 | The same machine. Float32 position fits at 61 bytes and replaces the 14 bit position. Float zone centers do not all fit (`feed_xf` needs 65 bytes). Full uint16 headings fit at 44 bytes. | Same gates. |
| 1024 | The same machine. Every prefix field fits. The last field, `breed_y`, needs 101 bytes. | Same gates. |

Constants:

| Constant | Value | Where |
| --- | --- | --- |
| Pace bins | 24 degrees, 15 bins. A unique set smaller than 2, or a subset of `{0, 4, 8, 11}`, does not count as different. | `player.py` `_known_headings_differ`, lines 946 to 962. A pace founder is promoted only when this is true (lines 1002 to 1003). |
| Heavy overlap | All four headings known, each within 12 degrees of 17, 111, 203, 284, after sorting. | `_heavy_headings`, lines 965 to 982. Forces Pace (lines 999 to 1001). |
| One heading or opposite lanes | One 24 degree bin, or exactly two bins at least 6 bins apart. | `navigation.py` `classify_currents`, lines 108 to 131. Those oceans Pace (`player.py` lines 1004 to 1006). |
| Safe anchor | The zone center is kept when the predator is at least `ZONE_RADIUS + margin` away. Margin defaults to 50 km and the radius is 200 km, so the threshold is 250 km. The source does not write the literal 250. | `navigation.py` lines 41 and 726 to 743. Called from `zone_anchor` at `player.py` line 531. |
| Rim margin | `GRAZE_MARGIN_KM = 20`. | `navigation.py` lines 47 to 48 and 636 to 648. `rim_jog_depth` is `player.py` lines 772 to 790. |
| A different 20 km | `NEGLIGIBLE_MIRROR_OFFSET_KM = 20`, used when a chord has two mirror centers. | `navigation.py` lines 30 to 31. |
| Capacity plus 10 | If remaining days exceed `reproduction_capacity + 10`, reproduce is forced off. | `player.py` lines 129 to 144. Only shuttle, only memory 8 or 16, only lifetime 360, only winter, inside breeding, outside the predator, capacity above 0. |
| Arrival margins | Breeding 5 days. Feeding 2 days. | `schedule.py` lines 14 to 15 and 62 to 86. The machine uses both. Tiny policies call `should_leave_for_breeding` through `_wants_breeding` (`tiny.py` lines 160 to 171) and do not call `should_leave_for_feeding`. |
| Patience 90 | `PATIENCE_LIMIT = 90`. | `tiny.py` line 62. Chart (lines 281 to 286) and Route (lines 519 to 521). The shipped shuttle does not call those functions. |

Shipped switches, `strategies.py` lines 24 to 39 and 46 to 53. If `GROUP3_STRATEGIES` is unset, season, predator, sprint, rim, and park are on, and stagger, linalg, and clear are off. Graders construct `Player3` with no strategy argument (`core/runner.py` lines 56 to 60).

### 3b. Nested prefix layout

`players/group3/layout.py`. Bits are packed least significant bit first (`read_ints`, lines 151 to 165). A field is present only when `start + width <= memory_size * 8` (lines 136 to 142). `read_ints` omits names that do not fit. `read_memory` (`memory.py` lines 1018 to 1208) applies defaults. Scalar `.get` defaults are 0. A name that is only read inside `if name in fields` leaves the dataclass default (`JellyfishMemory` lines 76 to 136): mode stays discover, position stays `(0, 0)`, headings stay unknown, centers stay unknown, eat counters stay 0. If `init` is absent, `is_initialized` is true when any of `cruise_feed`, `cruise_breed`, `brake`, `been_inside`, `predator_exit`, or `patience` is nonzero (lines 1058 to 1070).

`write_memory` zeros a group unless every name in the group fits (`_zero_unless_all`, lines 1328 to 1354).

Position is 14 bit until the float32 pair fits. Encode and decode are `round(km / 1000 * 16384) % 16384` and `raw * 1000 / 16384` (lines 1093 to 1097 and 1266 to 1267). The step is 1000/16384 km, about 0.061 km. Float32 is little endian (`_float_bits`, lines 989 to 994) and replaces the 14 bit pair when both `pos_xf` and `pos_yf` fit, which is 61 bytes.

Zone centers at 16 bits use scale 10, so 0.1 km (`PACKED_COORDINATE_SCALE`, line 24). Coarse centers are `2**bits` bins across 1000 km (`_encode_ocean_bin`, lines 804 to 820). Predator and breeding coarse bins are 4 bits.

Headings: 5 bit equal bins until all four 8 bit headings fit (15 bytes), then 8 bit, then uint16 steps once all four `head16_*` fields fit (44 bytes). The decoder prefers the finest complete set (lines 1101 to 1116). A full circle is 65536 steps (line 20).

The 5 bit eat counter is capped at 31 (line 1235). Until `eat_life` and `eat_summer` both fit (36 bytes), the player's copy of the summer count cannot pass 31. The engine's capacity is separate.

The 12 bit, 0.25 km scale (`TINY_COORDINATE_SCALE`, line 26) is used only by `_read_packed16`. `read_memory` and `write_memory` do not call the packed readers. `choose_field_formats` is defined and not called.

The 93 row table, generated from `layout.py`, follows at the end of this file under "Prefix fields".

### 3c. One day, in order

Geometric commute, memory at least 8, policy shuttle.

```
act:
    if shuttle and memory == 1 and lifetime == 720:
        return one_byte_recovery
    action = _choose_action
    if shuttle and memory in (8, 16) and lifetime == 360
       and winter and in breeding and not in predator and capacity > 0:
        remaining = min(days left in winter, lifetime - age)
        if remaining > capacity + 10:
            return the same depth and eat bit, with reproduce forced false
    return action

_choose_action:
    if shuttle and memory < 8: return shuttle_act
    if policy is shuttle or commute, or chart with memory >= 4:
        return _machine
    else: return tiny.act

_machine:
    read_memory
    update_knowledge:
        if not initialized: original starts in discover at position 0
        else if age == 1 and not an original: newborn resets personal counters and rebases until breed_known fits
        else: position = wrap(position + yesterday's velocity), then border crossings
        record the heading of today's depth if unknown
        record the feeding entry if inside feeding and the field fits
        count an eating day with the same 30 day split as the engine
    choose_depth:
        assign school if cruise_feed is 0
        if plan_cursor does not fit: plan day = age
        if heavy headings: clear plan, return pace
        if cruise_feed == 1 and headings differ: set cruise_feed = 2
        if cruise_feed == 1 or the ocean is one heading or opposite: clear plan, return pace
        if the plan does not fit: rebuild it for this day
        if sprint applies: return the exit depth
        run the mode handler until it returns a depth, then fall back
    write_memory
    return Action(depth, eat=True, reproduce=True)
```

Discover returns the first unknown depth, then switches to comb on the same day. Comb stops on feeding unless `clear` is on and the spot is also predator. `clear` is off in the shipped player. Travel stops when the target is sensed. A rim jog, on a one way ocean, can replace the next depth. At feeding the machine tries to leave for breeding, otherwise it holds. At breeding, with the season switch, fall and winter with capacity hold, and otherwise it tries to leave for feeding.

Pace (`tiny.py` lines 178 to 192): if in the predator, return surface. If in the season's goal zone, return deep. Otherwise return surface. The goal is breeding when `_wants_breeding` says so, using a 60 day travel estimate and the 5 day margin.

Sweep, the one byte body (lines 600 to 624). Constants: surface 24 days, cycle 32, travel estimate 60 (lines 64 to 66).

```
if age == 0 and byte 0 is 0: fill byte 0 with randrange(1, 256)
if in predator: return surface
if in the goal and not in the predator: camp deep, unless the mature bit says use the sideways depth
index = (day_of_year - 1 + offset) mod 32
if index < 24: return surface
return the sideways depth in the low 2 bits of byte 0
```

The shipped call passes tweak false (line 646).

One byte recovery (`player.py` lines 204 to 230), only when lifetime is 720. Bit 7 means the jellyfish was holding food. On a later day outside feeding, while not trying to breed, it rides medium if the sideways depth was deep, otherwise the sideways depth. Otherwise it uses the Sweep phase.

Chart bearings (not the shipped default), lines 256 to 304. Low nibble is the feeding sector, high nibble the breeding sector, codes 1 to 15 of 24 degrees, 0 unknown. On arrival, store today's heading if the sector is unknown or, at 2 bytes, if patience is positive. At 2 bytes, patience increments off the goal and at 90 the sector is cleared. In the predator, return surface. At 1 byte, an arrival probes deep when the day of year is divisible by 30, otherwise it stays if the heading matches and steps one depth if it does not. Off the goal, an unknown sector cycles by day of year at 1 byte and stays on the surface at 2 bytes. A known sector stays if the heading matches and otherwise steps one depth.

Route (not the shipped default), lines 498 to 538. Byte 0 holds four depths, two for feeding and two for breeding. Even days ride A, odd days ride B. At 2 bytes and up, patience in byte 1 increments off the goal and at 90 bumps one depth. At 1 byte, a miss is noticed on day 180 for feeding and on day 360 for breeding if capacity remains. At 4 bytes and up, a breeding arrival stores the patience value as the trip length in byte 3, and eat days live in byte 2. In the predator, return surface. On arrival, return deep. Otherwise return the day's depth.

Atlas, lines 334 to 367. Below 2 bytes it is the Chart probe. Otherwise byte 0 is four quadrants of 90 degrees and byte 1 is the goal sectors. A founder in the first four days writes the quadrant of the depth it is riding, and on the first three of those days it moves to the next depth. If all quadrants match, or they are an opposite pair, return Pace. Otherwise seek: store a sector on arrival if it was unknown, flee on the surface, cycle depths while the sector is unknown, stay if the heading matches, else jump to a depth whose quadrant contains the sector, else step one depth.

### 3d. Roles, inheritance, and the school

Below 8 bytes the mark is bytes 0 and 1. Pace is `memory[0] == 0` and `memory[1] == 0xFF` (`tiny.py` line 370). Atlas writes a quadrant into byte 0, so the mark stays unique (lines 417 to 419).

Even split, 2 and 3 bytes, `_stack` lines 412 to 436. A founder is age 0, birth year 1, birth day 1, and both bytes still 0. The coin is `randrange(2) == 0`. One face sets byte 1 to `0xFF` and returns Pace. The other face runs Atlas. Anyone who already has the Pace mark stays on Pace. Offspring inherit because the engine copies the parent's bytes. They are not founders, so they do not draw again.

Four bytes, and 5 to 7 bytes, `_stack_second_atlas` lines 386 to 409. The slot counter starts at 0 (`_founder_slot`, lines 374 to 383). Pace only if `slot != 1` and the coin is 0. Slot 1 still draws a coin and ignores it, then runs Atlas. The comment in `tiny.py` lines 400 to 402 says founder 1 is Atlas, and that the one Pace jellyfish in the even split is what keeps a disjoint seed extinct.

The tiny path draws with `self.rng` (`player.py` line 154). The machine copies that rng into `school_rng` at init, before any draws (lines 115 to 118). `map_regression.py` line 149 builds the ocean from one `Random(seed)`, and lines 166 to 168 pass a second `Random(seed)` to the player. The school does not consume the ocean stream.

At 8 bytes and up, `_assign_school` (lines 913 to 937). A nonzero `cruise_feed` is kept. A non founder whose field is still 0 is set to 2 (steer). A founder draws a slot and a coin. `cruise_feed` is 1 (pace) when `slot != 1` and the coin is 0, otherwise 2. Offspring usually inherit the parent's value because the memory copy already holds it. Value 1 paces until the headings differ, and then joins the machine. Value 2 still paces on one heading, on an opposite pair, and on the heavy overlap (lines 999 to 1006).

### 3e. Switches and environment variables

| Variable | Where | Unset behavior | Shipped state |
| --- | --- | --- | --- |
| `GROUP3_STRATEGIES` | `strategies.py` lines 21 and 46 to 77 | Season, predator, sprint, rim, park on. Stagger, linalg, clear off. | Unset, so those defaults. |
| `GROUP3_TINY` | `player.py` lines 75 to 93 | Missing, empty, or `auto` returns `shuttle`. | Unset, so shuttle. |
| `GROUP3_TINY_TWEAK` | `player.py` lines 112 to 114 | On only when the value is exactly `1`. | Unset, so off. |

`baseline`, `none`, `off`, and empty turn every switch off. `full` is season, predator, stagger, and linalg, with the four rescues off (lines 57 to 68). `all` or `on` turns every switch on. Otherwise the value is a comma or plus separated list of the eight names.

`GROUP3_TINY` accepts shuttle, chart, route, sweep, pace, atlas, stack, and commute (lines 82 to 91). Anything else raises `ValueError`.

NOT FOUND: any other `GROUP3_` variable read by the player.

## 4. Fixed map definitions

Radii are not in the JSON. READ FROM CODE, section 1: every zone radius is 200 km. Speeds are not in the JSON. They are surface 40, shallow 20, medium 10, and deep 5 km per day (`core/constants.py` line 12). Headings are compass degrees (`core/args.py` lines 70 to 72). Centers below are READ FROM CODE, from the JSON files.

| File | Feeding | Breeding | Predator | Headings (surface, shallow, medium, deep) | Structure |
| --- | --- | --- | --- | --- | --- |
| `maps/template/classic.json` | (250, 250) | (750, 700) | (520, 480) | 135, 315, 45, 225 | Four headings about a right angle apart. The predator sits between the zones. |
| `maps/group1/classic_collinear.json` | (250, 250) | (750, 700) | (520, 480) | 135, 135, 135, 135 | Same centers as classic. All four currents share one heading. Depth changes speed only. |
| `maps/group1/classic_collinear_disjoint.json` | (200, 200) | (800, 800) | (500, 500) | 135, 135, 135, 135 | Same one heading. The zones are pulled apart on that diagonal, with the predator in the middle. |
| `maps/group3/sheltered.json` | (200, 500) | (750, 500) | (500, 120) | 90, 270, 0, 180 | An east west pair and a north south pair. The predator is north of the line through the zones. |
| `maps/group5/heavy_overlap.json` | (295, 500) | (705, 500) | (500, 500) | 17, 203, 111, 284 | The predator center lies on the segment between the zones. These headings are the Pace targets. |
| `maps/group5/opposed_currents.json` | (650, 500) | (240, 500) | (950, 620) | 90, 75, 105, 90 | Every heading is near east. Not one bin, and not an opposite pair. |
| `maps/group7/group7_birth_lanes.json` | (750, 650) | (250, 500) | (500, 350) | 90, 270, 90, 270 | Two opposite lanes, east and west. |
| `maps/template/top_right.json` | (250, 250) | (750, 700) | (800, 200) | 135, 315, 45, 225 | Classic currents. The predator is in the top right instead of between the zones. |
| `maps/template/wraparound.json` | (960, 60) | (450, 520) | (100, 950) | Not in the file. | Feeding and predator centers sit near corners, so the disks cross the torus boundary. Headings are drawn from the seed. |

INFERRED: a collinear map cannot steer, because every current has the same direction. The player classifies that as one heading and uses Pace. Wraparound is an ordinary four direction ocean whose zones cross the boundary, so the machine is allowed to run once the headings differ. Heavy overlap is the case the 12 degree gate is written for.

## 5. Saved results

Every file in `players/group3/results/`. There are no other results files under `players/group3/docs/`. Docs there are `algorithm.md` and `project_description.md`. READ FROM RESULTS FILE for every number in this section.

| File | Rows | Columns | What the rows cover |
| --- | --- | --- | --- |
| `eval_20261123_120702.csv` | 45 | seed, initial_jellyfish, lifetime_years, days, memory_bytes, total_jellyfish, surviving, eaten, died_of_old_age, births, births_blocked_by_cap, peak_population, extinct_day, day_reached_10J, day_reached_100J, player_time_seconds, error | Seeds 1 to 5, J in 10, 20, 40, lifetimes 3, 4, and 5 years, 3600 days, 1024 bytes. One memory size. |
| `ablation_20261128_201700.csv` | 308 | scenario, variant, seed, initial_jellyfish, lifetime_years, days, memory_bytes, cap, final_population, peak_population, births, deaths_predator, deaths_age, eat_days, extinct_day, day_reached_10J, day_reached_100J, error, first_birth_day, originals_alive_day_360, year1_predator_deaths, later_predator_deaths, first_breeding_entry_day, first_breeding_entry_doy, feeding_center_error_km, breeding_center_error_km, dead_reckoning_error_km, generation1_position_spread_km | 20 scenario names, 16 variants, mostly 1024 bytes. 285 rows are 1024 bytes. Random oceans are 43 rows. |
| `tiny_20261204_050836.csv` | 160 | final_population, peak_population, peak_day, births, births_blocked_by_cap, deaths_predator, deaths_age, eat_days, max_generation, extinct_day, day_reached_10J, day_reached_100J, policy, tweak, memory_bytes, seed, error | Policies chart, route, sweep, and deep. Tweak is false on every row. Memories 1, 2, 4, 8. Seeds 1 to 10. |
| `maps_20261207_184554.csv` | 100 | map, candidate, policy, memory_bytes, seed, final_population, births, deaths_predator, extinct_day, day_reached_10J, error | Candidate `stack` only. Memories 2 and 4. 10 maps, including `maps/slow_lane.json`. Seeds 1 to 5. |
| `maps_20261207_195615.csv` | 100 | same map columns | Candidate `shipped`. Memories 8 and 16. 10 maps. Seeds 1 to 5. |
| `maps_20261207_205830.csv` | 50 | same map columns | Candidate `shipped`. Memory 1024 only. 10 maps. Seeds 1 to 5. |
| `maps_20261207_232413.csv` | 270 | same map columns | Candidate `shipped` only. Memories 1, 2, 4, 8, 16, 1024. The nine maps. Seeds 1 to 5. Pull request 5 names this file as the shipped grid. |
| `maps_20261207_full.csv` | 1000 | same map columns | Candidates shipped (300), pace (300), atlas (300), chart (100). Same six memories. 10 maps, including `slow_lane.json`, which is not in the current tree. |

No file is dated 9 December. NOT FOUND: a CSV of the nested memory grid.

The map files do not record J, lifetime, or horizon inside the CSV. Pull request 5 states the grid that produced `maps_20261207_232413.csv`: J = 10, 3 year lifetime, 3600 days, group 3 alone, alive when there is no error, `extinct_day` is empty, and final population is at least 1. `map_regression.py` uses those same defaults (lifetime `3 * 360`, days 3600, J = 10 in the job builder). READ FROM CODE for the script defaults, and the pull request for the claim that this file is that grid.

### 23 November grid

`eval_20261123_120702.csv`. Seeds 2, 3, and 4 are extinct on every J and every lifetime in the file. Seed 1 survives at final 2000 on every row, with `day_reached_10J` 632. Seed 5 survives on every row, with final population from 390 to 2000 depending on J and lifetime, and `day_reached_10J` 2432 or 2431 at J = 10 and 2073 or 2071 at J = 20 and 40. `day_reached_100J` is empty on the extinct rows. The file does not name the strategy string. `evaluate.py` lines 31 to 37 default to 1024 bytes and `season+predator+sprint+rim+park`, but those switches did not all exist on 23 November. INFERRED: this CSV is the script's output from that day, not a run of the shipped player.

### 28 November ablation

308 data rows, as the line count minus the header. The random scenario, 1024 bytes unless noted, five seeds, 3600 days, alive count 4 of 5 for baseline, season, predator, stagger, linalg, season+predator, and season+predator+stagger. Median births over the five seeds: baseline 4110, predator 4110, linalg 4171, stagger 4306, season+predator+stagger 4107, season+predator 2869, season 2250. The `full` rows mix 1024, 64, and 32 bytes and mix 3600 and 1440 days, so they are not the same experiment. `dead_reckoning_error_km` is filled on 307 of 308 rows. That is one number per run, not a per jellyfish trace.

### 4 December bake off

`tiny_20261204_050836.csv`. Alive counts and the median of births over all 10 seeds match pull request 4. The median of `deaths_predator` over all 10 seeds also matches that pull request. The median among survivors does not. Day to 100 in the pull request matches the median of `day_reached_10J` among seeds that have that field, not `day_reached_100J`.

| Policy | Bytes | Alive | Median births, all 10 | Median predator deaths, all 10 | Median predator deaths, survivors only | Median `day_reached_10J` among seeds that reached it | Median `day_reached_100J` among seeds that reached it |
| --- | --- | --- | --- | --- | --- | --- | --- |
| chart | 8 | 8/10 | 5633 | 525 | 902 | 828 | 1368 |
| chart | 4 | 6/10 | 4558.5 | 2260.5 | 3947 | 674 | 1563 |
| route | 2 | 6/10 | 486.5 | 289.5 | 470.5 | 1371 | 2079.5 |
| sweep | 1 | 6/10 | 476.5 | 279 | 1831.5 | 1352 | 2252.5 |

Deep is 0 of 10 alive at every size in the file, with 0 births.

### 7 December nine map grid

`maps_20261207_232413.csv`. Medians are over survivors only, which is what pull request 5 says. Day is `day_reached_10J`. There is no `day_reached_100J` column.

| Bytes | Alive | Median births | Median predator deaths | Median `day_reached_10J` |
| --- | --- | --- | --- | --- |
| 1 | 25/45 | 3441 | 12 | 1354.5 |
| 2 | 27/45 | 3805 | 11 | 1711 |
| 4 | 27/45 | 3805 | 11 | 1711 |
| 8 | 32/45 | 6074 | 145.5 | 637 |
| 16 | 32/45 | 6074 | 145.5 | 637 |
| 1024 | 35/45 | 6050 | 54 | 636 |

Alive out of 5:

| Map | 1 | 2 | 4 | 8 | 16 | 1024 |
| --- | --- | --- | --- | --- | --- | --- |
| classic_collinear | 0 | 1 | 1 | 0 | 0 | 0 |
| classic_collinear_disjoint | 1 | 0 | 0 | 0 | 0 | 0 |
| sheltered | 5 | 5 | 5 | 5 | 5 | 5 |
| heavy_overlap | 4 | 5 | 5 | 5 | 5 | 5 |
| opposed_currents | 5 | 5 | 5 | 5 | 5 | 5 |
| group7_birth_lanes | 5 | 5 | 5 | 5 | 5 | 5 |
| classic | 1 | 1 | 1 | 5 | 5 | 5 |
| top_right | 4 | 5 | 5 | 5 | 5 | 5 |
| wraparound | 0 | 0 | 0 | 2 | 2 | 5 |

Wraparound survivors at 8 and 16 bytes are seeds 1 and 3. At 1024 bytes all five seeds survive. Collinear survivor at 2 and 4 bytes is seed 3. Disjoint survivor at 1 byte is seed 3.

### Comparison with the claimed numbers

| Claim | Saved CSV | Where the other number lives |
| --- | --- | --- |
| 1 byte 25 | 25 in the 7 December file | Matches. |
| 2 bytes 27 | 27 | Matches. |
| 4 bytes 28 | 27 | 28 is pull request 7 text only. No CSV. |
| 8 bytes 33 | 32 | 33 is pull request 7 text only. |
| 16 bytes 34 | 32 | 34 is pull request 7 text only. |
| 32, 64, 1024 bytes 35 | 1024 is 35. 32 and 64 are not in this file. | Pull request 7 text. |
| Wraparound 5 of 5 at 1024 in the December 7 table | 5 of 5 | Matches the CSV and pull request 5. |
| Wraparound 3 of 5 at 32 bytes and above in a December 9 table | NOT FOUND as a file | Pull request 7 says wraparound is 3 of 5, without naming 32 separately, and says 32, 64, and 1024 are each 35 of 45. |

The screen constant in `map_regression.py` still sets wraparound at 1024 bytes to 5. That constant was not updated by `bd528b6` or `6431fc9`.

Why the two stories differ, from the commits, not from a new run. `8b846d2` (7 December, 7:16 PM) is the map regression commit, and pull request 5 attaches `maps_20261207_232413.csv` to it. `bd528b6` (9 December, 9:13 AM) is the nested prefix. `git diff --stat 8b846d2 bd528b6 -- players/group3` is 1456 insertions and 161 deletions, including a new `layout.py` and large edits to `memory.py`, `player.py`, and `tiny.py`. The new comment in `player.py` (lines 946 to 952) says a heading spread that is not the heavy pair joins the search, "which is what wraparound needs." Pull request 7 then claims wraparound 3 of 5 and the higher alive counts, and it says the grid stops at population 2000. The 7 December file is a full 3600 day file: survivor births are about 6000, which is above a stop at 2000. `6431fc9` (9 December, 10:55 AM) changes only `player.py` and adds late birthing and one byte recovery. Those gates require lifetime exactly 360 or exactly 720 days (`player.py` lines 121 to 136). A 3 year grid does not enter them. INFERRED: a 3 year score change between the 7 December file and the 9 December text, if the text is true, comes from the nested memory commit, not from late birthing. The text itself is not a saved CSV.

## 6. Unit tests

The one permitted run, from the repository root, on Python 3.12.3:

`python3 -m pytest players/group3/tests`

121 passed in 16.72 seconds. The log was written to `final-report-stuff/results/pytest_group3.txt`. No failures. The repository gitignore ignores every `results/` directory, so that log is not in the commit. The count above is the run.

Collected counts: `test_memory.py` 39, `test_navigation.py` 41, `test_tiny.py` 25, `test_player.py` 10, `test_schedule.py` 6.

| File | Module docstring |
| --- | --- |
| `test_memory.py` | `Tests for the memory interface (dataclass <-> raw bytes).` |
| `test_navigation.py` | `Tests for the pure navigation math.` |
| `test_player.py` | `Integration tests: Player3 running inside the real engine.` |
| `test_schedule.py` | `Departure-day rules for the season switch.` |
| `test_tiny.py` | `Tiny-memory packs: Chart bearings, Route, and Sweep.` |

The README (lines 199 to 201) says to run `uv run python -m pytest`. `uv` is not installed on this machine. The project asks for Python 3.13 (`pyproject.toml`). The suite passed on 3.12.

Pull request 7 says 121 passed. This run matches that count.

## 7. Why the choices were made

READ FROM CODE unless noted.

`players/group3/docs/algorithm.md` lines 155 to 163. The shipped set is season, predator, sprint, rim, and park. Stagger, linear algebra, and clear stay off unless `GROUP3_STRATEGIES` names them. `full` is the original four (season, predator, stagger, linalg) and leaves the rescues off. The same file describes stagger as a salt byte that shifts the comb, and linear algebra as a kernel loiter and a lane offset. It does not say they lost a measured comparison. The 28 November file shows stagger and linalg each alive on 4 of 5 random seeds, the same count as baseline. That is a result, not a sentence that says they were rejected.

`strategies.py` lines 1 to 8. The graders' player leaves for the season, loiters outside the predator, and on a one way ocean sprints the crossing, slides to the rim, and waits only while the next day stays safe.

Pull request 5, quoted as the author's reason for the school. Pace holds heavy overlap, where the fast entry current crosses the safe sliver. Atlas holds top right and a seed of classic, where camping deep misses the crossing. "Adding the 4 byte geometric chart as a third lineage scored 26, so the school stays two lineages." That 26 is in the pull request text. NOT FOUND as a labeled block in a CSV. Route's patience counter is described there as unused by the school.

Pull request 7, quoted as the author's reason for the nested prefix. One byte keeps the 25 of 45 floor. Two and three bytes split founders between pace and atlas. Four bytes keeps the second founder on atlas because the even split loses the disjoint seed. From 8 bytes the machine runs, except on the heavy overlap, because the commute walks feeders into the predator. A pace jellyfish whose headings spread, and are not that heavy set, joins the machine, "which is what holds the third wraparound seed." A 0.1 km position written before the zone centers "dropped classic," so position stays on the 14 bit fix until the float pair.

`tiny.py` lines 45 to 56. The comment records an older screen, including slow_lane, and says the nine maps left score 25, 27, 27, 32, 32, and 35. That is the 7 December file, not the 9 December text. `default_policy` (lines 83 to 92) ignores that table and returns shuttle for every size.

`tiny.py` lines 400 to 402, on the four byte school:

```
Same coins as the even split, except founder 1 is atlas. That one
pace jellyfish is what keeps a disjoint seed extinct; the other
nine coins are what the 5/5 maps and the collinear survivor need.
```

`tiny.py` lines 640 to 643 say four bytes keeps the second founder on Atlas, "which is the disjoint seed the even split loses."

Pull request 5 describes the 7 December player, not `6431fc9`. It says the 8 byte player is "Chart, and Pace when the ocean is one heading or a pair of opposite lanes," and that "the 16 byte pack stores the feeding and breeding centers and does not store the predator center." READ FROM CODE, the shipped prefix stores a coarse predator center once 10 bytes fit (`pred_known` in the field table). Using that pull request as a description of the shipped memory layout would be wrong. The alive counts in it match the 7 December CSV, with the two rounding notes in the surprises section.

Pull request 7 says the float position "stays on the 14 bit fix until the float pair fits (byte 60)." READ FROM CODE, `pos_yf` first fits at 61 bytes. The same pull request is the only place the 9 December alive counts are written, and it names no CSV.

`algorithm.md` line 163 still describes the older packs: "Below 16 bytes the jellyfish stays at deep." The shipped shuttle does not do that. Line 157 is the sentence that still matches the switches.

Clear, from comments rather than a results table. `handle_comb_search` (around lines 1034 to 1057): `clear` keeps searching through a feeding spot that is also predator, and a sweep that crosses the predator rides through, because reversing out and resuming the same leg walks back in. `clear` is off, so that branch does not run. NOT FOUND: an ablation row whose variant is `clear`.

## 8. Git facts

Author timestamps already include the Eastern offset. `git diff 6431fc9 -- players/group3` is empty. `git log 6431fc9..origin/main -- players/group3` is empty. Nothing under `players/group3` is uncommitted. Uncommitted paths are `final-report-stuff/` only, which is this report and the test log, not the player.

| Commit | Eastern time | Author | Email | Message |
| --- | --- | --- | --- | --- |
| `6431fc9` | 2026-12-09 10:55:35 | kwang3704 | `80053043+kwang3704@users.noreply.github.com` | Changes to 1, 8, 16 byte players, added late birthing (#9) |
| `bd528b6` | 2026-12-09 09:13:58 | Gautam Agarwal | `55328124+GAInTheHouse@users.noreply.github.com` | Nest group 3 memory so each added byte can raise survival (#7) |
| `8b846d2` | 2026-12-07 19:16:47 | Gautam Agarwal | same noreply | Keep group 3 survival from falling as memory grows (#5) |
| `0aee41b` | 2026-12-07 12:15:20 | Sai81 | `75935353+Sai81@users.noreply.github.com` | tweaks (#6) |
| `25b8562` | 2026-12-04 00:26:24 | Gautam Agarwal | same noreply | Ship the tiny-memory policy that won each size. (#4) |
| `28cccbc` | 2026-11-30 18:53:44 | Gautam Agarwal | same noreply | Add one-way current rescues for predator crossings (#2) |
| `640e2f1` | 2026-11-28 20:38:42 | Gautam Agarwal | same noreply | Time the commute to the season and shrink group 3 memory (#1) |
| `b0d1108` | 2026-11-23 12:40:29 | TonyWang | `zw3144@columbia.edu` | Travel planning avoids the predator zone first, then picks the fastest route |
| `1a747f9` | 2026-11-23 12:20:29 | TonyWang | same | implemented first ieration, no predator avoidance, simple course plotting |
| `5f39cb8` | 2026-11-23 12:07:46 | TonyWang | same | Add evaluation script |
| `2c8ae33` | 2026-11-23 12:03:19 | TonyWang | same | Add unit and integration tests |
| `06d228c` | 2026-11-23 11:58:28 | TonyWang | same | Implement group 3 player |
| `566f171` | 2026-11-19 10:14:09 | ryn-77 | `anylah.rembert@gmail.com` | empty players |
| `306c97d` | 2026-11-19 10:09:30 | ryn-77 | same | project 4 |

| Git name | Basis | Tag |
| --- | --- | --- |
| Gautam Agarwal | The author field is that name. The noreply address encodes the login `GAInTheHouse`, who owns pull requests 1, 2, 4, 5, and 7. | READ FROM CODE |
| TonyWang | Author field and `zw3144@columbia.edu`. No fuller name is in the commit. | READ FROM CODE |
| Sai81 | The message of `0aee41b` contains `Co-authored-by: Sai Srivatsa <saisrivatsa@Sais-MacBook-Air.local>`. | READ FROM CODE. Sai81 is probably Sai Srivatsa. |
| kwang3704 | The 9 December commit uses the noreply login and does not contain a personal name. Pull request 9 is that commit. | NOT FOUND for a name beyond the login. |
| ryn-77 | The November stub commits use `anylah.rembert@gmail.com`. | INFERRED: the email spells a personal name. The commits do not say it in prose. |

## 9. Trajectory data

NOT FOUND: a saved log of per jellyfish positions over time.

The closest saved columns are in `ablation_20261128_201700.csv`: `dead_reckoning_error_km`, `feeding_center_error_km`, `breeding_center_error_km`, and `generation1_position_spread_km`. Each is one number per run. `dead_reckoning_error_km` is nonempty on 307 of 308 rows. That is not a trace.

## 10. Claims with no saved result

These are in pull request text or commit messages, and no CSV in `players/group3/results/` records them.

| Claim | Where it is written | What is missing |
| --- | --- | --- |
| 4 bytes 28 of 45, 8 bytes 33, 16 bytes 34, and 32, 64, and 1024 bytes each 35, with wraparound 3 of 5 and both collinear maps 1 of 5 on seed 3 | Pull request 7 | No CSV dated 9 December, and no file whose rows produce those totals. The 7 December file disagrees on 4, 8, 16, and on wraparound at 1024. |
| A third lineage scored 26, so the school stays at two | Pull request 5 | No CSV block is labeled as that third lineage. |
| Late birthing and the age deadline on 8 and 16 bytes at a 1 year life | Commit `6431fc9` and `player.py` lines 129 to 144 and 1234 to 1246 | No results file varies lifetime to 1 year or turns the gate off. |
| One byte recovery at a 2 year life | The same commit, `player.py` lines 204 to 230 | No results file uses a 720 day lifetime at 1 byte. |
| Patience 90 and the 2 day feeding margin, the 7 December morning tweaks (`0aee41b`) | Commit message "tweaks (#6)" and the constants in `tiny.py` and `schedule.py` | The bake off file is timestamped 4 December, before this commit. The map file is later the same day, but it is not a before and after pair for the tweak. |
| Sprint, rim, and park changed particular seeds | Pull request 2 and `strategies.py` | The 28 November ablation variants are the original four switches. Those rows do not name sprint, rim, park, or clear. |
| `clear` should stay off | `strategies.py` and the comb comments | No ablation row has variant `clear`. |
| Stopping at population 2000 | Pull request 7 | The 7 December survivor birth counts are about 6000, so that file did not stop at 2000. No later file shows the stopped grid. |
| Class day 2 extinction is fixed by the shipped player | The day 2 log shows extinction for the player that was current then | No saved rerun of J = 20, S = 205, T = 1800, M = 64, seed 2 on `6431fc9`. |

## 11. Open questions

1. The 9 December alive counts and the wraparound 3 of 5 are in pull request 7 and not in a CSV. The report should not print them as a measured table unless the team still has the file that was not committed.

2. Pull request 5 says "day to 100" and means 10 times J. The bake off file also has `day_reached_100J`, and those medians are different. The report should say which column it means.

3. The bake off death medians match all 10 seeds. The map grid death medians match survivors only. The report should not mix those two conventions.

4. `maps/slow_lane.json` is in two December 7 files and is not in the tree. The nine map file is the one pull request 5 calls the shipped grid.

5. kwang3704's personal name is not in the 9 December commit.

6. There is no tournament leaderboard to put next to the class day logs.

7. Dead reckoning error exists only as one number per ablation run. A plot over time cannot be drawn from the saved files.

## Prefix fields

Generated from `players/group3/layout.py` by `final-report-stuff/scratch/layout_table.py`. "First fits" is the smallest byte count that contains the field's last bit. Encoding is the decoder in `memory.py`, summarized in section 3b.

| Field | Bits | Bit start | First byte | First fits (bytes) | Encoding |
| --- | --- | --- | --- | --- | --- |
| `cruise_feed` | 2 | 0 | 0 | 1 | unsigned 2 bit integer |
| `mature` | 1 | 2 | 0 | 1 | 0 or 1 |
| `eat_count` | 5 | 3 | 0 | 1 | unsigned 5 bit integer |
| `mode` | 3 | 8 | 1 | 2 | unsigned 3 bit integer |
| `init` | 1 | 11 | 1 | 2 | 0 or 1 |
| `pos_x14` | 14 | 12 | 1 | 4 | 14 bit unsigned, step 1000/16384 km |
| `pos_y14` | 14 | 26 | 3 | 5 | 14 bit unsigned, step 1000/16384 km |
| `head0` | 5 | 40 | 5 | 6 | 5 bit equal heading bins |
| `head1` | 5 | 45 | 5 | 7 | 5 bit equal heading bins |
| `head2` | 5 | 50 | 6 | 7 | 5 bit equal heading bins |
| `head3` | 5 | 55 | 6 | 8 | 5 bit equal heading bins |
| `head_known` | 4 | 60 | 7 | 8 | unsigned 4 bit integer |
| `pred_x` | 4 | 64 | 8 | 9 | 4 bit bins across 1000 km |
| `pred_y` | 4 | 68 | 8 | 9 | 4 bit bins across 1000 km |
| `pred_known` | 1 | 72 | 9 | 10 | 0 or 1 |
| `feed_known` | 1 | 73 | 9 | 10 | 0 or 1 |
| `feed_x` | 4 | 74 | 9 | 10 | 4 bit bins across 1000 km |
| `feed_y` | 4 | 78 | 9 | 11 | 4 bit bins across 1000 km |
| `head8_0` | 8 | 82 | 10 | 12 | 8 bit equal heading bins |
| `head8_1` | 8 | 90 | 11 | 13 | 8 bit equal heading bins |
| `head8_2` | 8 | 98 | 12 | 14 | 8 bit equal heading bins |
| `head8_3` | 8 | 106 | 13 | 15 | 8 bit equal heading bins |
| `patience` | 4 | 114 | 14 | 15 | unsigned 4 bit integer |
| `quadrant` | 2 | 118 | 14 | 15 | unsigned 2 bit integer |
| `quadrant_known` | 1 | 120 | 15 | 16 | 0 or 1 |
| `plan0` | 8 | 121 | 15 | 17 | day count 0 to 255 |
| `plan1` | 8 | 129 | 16 | 18 | day count 0 to 255 |
| `plan2` | 8 | 137 | 17 | 19 | day count 0 to 255 |
| `plan3` | 8 | 145 | 18 | 20 | day count 0 to 255 |
| `plan_cursor` | 8 | 153 | 19 | 21 | day count 0 to 255 |
| `plan_repeats` | 1 | 161 | 20 | 21 | 0 or 1 |
| `feed_x16` | 16 | 162 | 20 | 23 | signed 0.1 km |
| `feed_y16` | 16 | 178 | 22 | 25 | signed 0.1 km |
| `breed_x16` | 16 | 194 | 24 | 27 | signed 0.1 km |
| `breed_y16` | 16 | 210 | 26 | 29 | signed 0.1 km |
| `breed_known` | 1 | 226 | 28 | 29 | 0 or 1 |
| `pred_x16` | 16 | 227 | 28 | 31 | signed 0.1 km |
| `pred_y16` | 16 | 243 | 30 | 33 | signed 0.1 km |
| `was_feed` | 1 | 259 | 32 | 33 | 0 or 1 |
| `was_breed` | 1 | 260 | 32 | 33 | 0 or 1 |
| `was_pred` | 1 | 261 | 32 | 33 | 0 or 1 |
| `salt` | 8 | 262 | 32 | 34 | unsigned 8 bit integer |
| `eat_life` | 8 | 270 | 33 | 35 | unsigned 8 bit integer |
| `eat_summer` | 8 | 278 | 34 | 36 | unsigned 8 bit integer |
| `head16_0` | 16 | 286 | 35 | 38 | uint16 steps of a circle |
| `head16_1` | 16 | 302 | 37 | 40 | uint16 steps of a circle |
| `head16_2` | 16 | 318 | 39 | 42 | uint16 steps of a circle |
| `head16_3` | 16 | 334 | 41 | 44 | uint16 steps of a circle |
| `border1_x` | 16 | 350 | 43 | 46 | signed 0.1 km |
| `border1_y` | 16 | 366 | 45 | 48 | signed 0.1 km |
| `border_known` | 1 | 382 | 47 | 48 | 0 or 1 |
| `border_zone` | 2 | 383 | 47 | 49 | unsigned 2 bit integer |
| `sample2_x` | 16 | 385 | 48 | 51 | signed 0.1 km |
| `sample2_y` | 16 | 401 | 50 | 53 | signed 0.1 km |
| `sample2_known` | 1 | 417 | 52 | 53 | 0 or 1 |
| `pos_xf` | 32 | 418 | 52 | 57 | float32 little endian |
| `pos_yf` | 32 | 450 | 56 | 61 | float32 little endian |
| `feed_xf` | 32 | 482 | 60 | 65 | float32 little endian |
| `feed_yf` | 32 | 514 | 64 | 69 | float32 little endian |
| `breed_xf` | 32 | 546 | 68 | 73 | float32 little endian |
| `breed_yf` | 32 | 578 | 72 | 77 | float32 little endian |
| `pred_xf` | 32 | 610 | 76 | 81 | float32 little endian |
| `pred_yf` | 32 | 642 | 80 | 85 | float32 little endian |
| `tab_linger0` | 8 | 674 | 84 | 86 | unsigned 8 bit integer |
| `tab_entry0` | 8 | 682 | 85 | 87 | unsigned 8 bit integer |
| `tab_exit0` | 8 | 690 | 86 | 88 | unsigned 8 bit integer |
| `tab_brake0` | 2 | 698 | 87 | 88 | unsigned 2 bit integer |
| `tab_known0` | 1 | 700 | 87 | 88 | 0 or 1 |
| `tab_linger1` | 8 | 701 | 87 | 89 | unsigned 8 bit integer |
| `tab_entry1` | 8 | 709 | 88 | 90 | unsigned 8 bit integer |
| `tab_exit1` | 8 | 717 | 89 | 91 | unsigned 8 bit integer |
| `tab_brake1` | 2 | 725 | 90 | 91 | unsigned 2 bit integer |
| `tab_known1` | 1 | 727 | 90 | 91 | 0 or 1 |
| `tab_linger2` | 8 | 728 | 91 | 92 | unsigned 8 bit integer |
| `tab_entry2` | 8 | 736 | 92 | 93 | unsigned 8 bit integer |
| `tab_exit2` | 8 | 744 | 93 | 94 | unsigned 8 bit integer |
| `tab_brake2` | 2 | 752 | 94 | 95 | unsigned 2 bit integer |
| `tab_known2` | 1 | 754 | 94 | 95 | 0 or 1 |
| `cruise_breed` | 2 | 755 | 94 | 95 | unsigned 2 bit integer |
| `brake` | 2 | 757 | 94 | 95 | unsigned 2 bit integer |
| `linger` | 6 | 759 | 94 | 96 | unsigned 6 bit integer |
| `chord` | 6 | 765 | 95 | 97 | unsigned 6 bit integer |
| `chord_known` | 1 | 771 | 96 | 97 | 0 or 1 |
| `chord_goal` | 1 | 772 | 96 | 97 | 0 or 1 |
| `been_inside` | 1 | 773 | 96 | 97 | 0 or 1 |
| `predator_exit` | 1 | 774 | 96 | 97 | 0 or 1 |
| `trip` | 6 | 775 | 96 | 98 | unsigned 6 bit integer |
| `trip_known` | 1 | 781 | 97 | 98 | 0 or 1 |
| `pred_bearing` | 3 | 782 | 97 | 99 | unsigned 3 bit integer |
| `pred_bearing_known` | 1 | 785 | 98 | 99 | 0 or 1 |
| `disagree` | 8 | 786 | 98 | 100 | unsigned 8 bit integer |
| `breed_x` | 4 | 794 | 99 | 100 | 4 bit bins across 1000 km |
| `breed_y` | 4 | 798 | 99 | 101 | 4 bit bins across 1000 km |
