# Group 3 player changes, by submission cycle

Brief for a report writer. COMS 4444 Fall 2026, Project 4 (Jellyfish). Source is the git history of `players/group3` in this repository, read on Sunday, December 13, 2026. All times below are Eastern Time (EST, UTC−5).

This document says what changed in group 3’s player in each submission window and why. It is source material. It is not the course report.

## How a cycle is defined

Submission cutoffs are Mondays and Wednesdays at 1:00 PM Eastern. A commit counts for a cutoff when its author timestamp is strictly before that cutoff. Every commit to `players/group3` in one window is one submission. The next window starts at the previous cutoff.

The TA often merged that day’s pull requests after 1:00 PM, sometimes as late as about 2:00 PM. A merge in that window still belongs to the 1:00 PM submission. The submitted player for a cutoff is the group 3 code that remained on `main` after the TA’s pull, through 2:00 PM Eastern. A merge a few minutes after 2:00 PM is named on its own. The snapshot of `main` at 1:00:00 exactly is recorded only so a reader can see what the late pull added. It is not the submission.

| Cutoff | When group 3 reached `main` | Player that stayed |
| --- | --- | --- |
| Mon Nov 23 | 1:03 PM, pull request #12 (`6721c31`) | The full geometric player, including the 12:40 PM predator-aware router |
| Wed Nov 25 | No new group 3 pull | The November 23 player, already on `main` |
| Mon Nov 30 | 1:10 PM (`9edd1d8`) | Season timing, the predator-safe anchor, and the 64/32/16-byte packs |
| Wed Dec 2 | 1:04 PM, pull request #24 (`bd5a83b`) | Season, predator, sprint, rim, and park. The 8-byte compact player was merged at 2:04 PM and reverted at 2:04 PM, so it did not stay |
| Mon Dec 7 | 1:17 PM, pull request #40 (`198e17d`) | Chart, Route, and Sweep, plus the 12:15 PM tweaks |
| Wed Dec 9 | On `main` before 1:00 PM. Last commit 10:55 AM (`6431fc9`) | The current player: nested memory, the Pace/Atlas school, late birthing, and the one-byte recovery |

There are 16 commits that touch `players/group3`, from November 19 through December 9, 2026. Five cutoffs changed the player. Wednesday, November 25 had no new player commits. Nothing has been committed since December 9 at 10:55 AM, so Monday, December 14 still has the December 9 player.

Authors, as git records them:

- TonyWang wrote the November 23 player.
- Gautam Agarwal wrote the season, predator-rescue, tiny-memory, Atlas, and nested-memory changes.
- kwang3704 wrote the December 2 compact player and the December 9 lifetime changes.
- Sai Srivatsa wrote the December 7 morning tweaks.
- ryn-77 created the November 19 stub.
- anylah reverted the December 2 compact player.

## The thread in one paragraph

The November 23 player is a geometric navigator. It works when it has 263 bytes and the predator is not in the way. It won the day-1 class run and died on three of five random seeds. November 28 makes the commute wait for the season and packs the same plan down to 16 bytes, because 64 bytes was the class setting on day 2 and the float layout did not fit. November 30 answers the seed that still dies when every current points the same way: leave on the fastest exit, slide the route off the disk, and wait out the crossing. The TA pulled that player at 1:04 PM on December 2, which is the Wednesday submission. An 8-byte compact player from that morning was merged at 2:04 PM and reverted 27 seconds later, so it did not stay. December 4 admits that under 16 bytes the geometric plan cannot be stored, and ships a different policy per size from a bake-off. December 7 finds that those winners survive fewer of the fixed maps as memory grows, so 2 and 4 bytes become a two-policy school and 16 bytes keeps the 8-byte behavior. December 9 makes memory a single prefix, so each added byte can only add a field, and then specializes 1, 8, and 16 bytes for a one-year or two-year life.

Two experiments must stay separate. The December 4 table is 10 random seeds. The December 7 and December 9 tables are 9 fixed maps by 5 seeds. Chart won the first experiment at 4 and 8 bytes, then lost maps to Pace and Atlas, which is why the shipped 2-byte and 4-byte policy changed two days later.

## Cycle index

| Cutoff | Authors | What the commits produced | Why |
| --- | --- | --- | --- |
| Mon Nov 23, 1:00 PM | TonyWang, ryn-77 | Stub, then explore / comb / loiter / commute, with predator-aware routes | First design that can learn unknown circles from zone membership alone. Seeds 2–4 were already dying of predation that morning. |
| Wed Nov 25, 1:00 PM | none | No new commits | Monday’s player is what the class ran. It won a 1024-byte seed and died on seeds 2–4 in the internal grid. |
| Mon Nov 30, 1:00 PM | Gautam Agarwal | Season timing and packed memory | Leave so the path hits the disk at the season boundary. Pack the same plan into 64, 32, and 16 bytes. |
| Wed Dec 2, 1:00 PM | Gautam Agarwal, kwang3704 | Predator rescues. The 8-byte attempt did not stay | Sprint, rim, and park, pulled at 1:04 PM. The compact player was merged at 2:04 PM and reverted 27 seconds later. |
| Mon Dec 7, 1:00 PM | anylah, Gautam Agarwal, Sai Srivatsa | Tiny memory | Revert the 8-byte experiment. Ship Chart, Route, and Sweep. Tighten feeding departure and replan after the predator center is known. |
| Wed Dec 9, 1:00 PM | Gautam Agarwal, kwang3704 | Current player | Nested memory, a Pace/Atlas school, late birthing on a 1-year life, and a 1-byte recovery on a 2-year life. |

## Fixed-map survival by memory size

Alive runs out of 45. Nine fixed maps, seeds 1–5, J=10, lifetime 3 years, 3600 days, group 3 alone. A run is alive when it does not crash, `extinct_day` is empty, and at least one jellyfish remains at day 3600. Numbers are from the pull-request descriptions for December 7 and December 9.

| Bytes | Dec 7 evening (Atlas school) | Dec 9 morning (nested shuttle) |
| --- | --- | --- |
| 1 | 25/45 | 25/45 |
| 2 | 27/45 | 27/45 |
| 4 | 27/45 | 28/45 |
| 8 | 32/45 | 33/45 |
| 16 | 32/45 | 34/45 |
| 32, 64, and 1024 | 35/45 | 35/45 |

The November 23 player is a different experiment: random seeds at 1024 bytes. Seeds 1 and 5 lived on all 9 settings. Seeds 2, 3, and 4 went extinct. That is 18 of 45 runs, and only 2 of 5 seeds.

---

## Monday, November 23, 2026, 1:00 PM

**Commits**

- November 19, 10:09 AM and 10:14 AM, ryn-77. Project scaffold, then an empty-player pass. `players/group3/player.py` is a 17-line stub. `act` returns a depth and does not navigate.
- November 23, 11:58 AM, TonyWang. “Implement group 3 player: memory interface, navigation math, mode state machine.” Adds `memory.py`, `navigation.py`, and the real `player.py`.
- November 23, 12:03 PM, TonyWang. Unit and integration tests. The zone-center estimate rejects ambiguous chords.
- November 23, 12:07 PM, TonyWang. `evaluate.py`: a seeded headless grid that writes a CSV.
- November 23, 12:20 PM, TonyWang. Design notes (`docs/algorithm.md`, `docs/project_description.md`), the first evaluation CSV, and `run.sh`. The message calls this the first iteration: no predator avoidance, simple course plotting. The predator-aware router arrives in the next commit, twenty minutes later.
- November 23, 12:40 PM, TonyWang. “Travel planning avoids the predator zone first, then picks the fastest route.”

**What the player does**

This is the design in `players/group3/docs/algorithm.md`. All per-jellyfish state lives in the simulator’s byte array. The player class holds no per-jellyfish fields.

The jellyfish dead-reckons a position from its birth point. Each day it adds the velocity of the depth it rode yesterday, and it skips that update on a day it has not yet drifted. It samples each of the four currents on the first days, then combs the ocean: 25 days on the fastest current (1000 km), then a sideways leg long enough to move about 333 km across the sweep. The sideways current is the one with the largest component perpendicular to the fast current.

The first time it enters and leaves a zone, it estimates the center from that chord. The border point is the position after the crossing, backed up by half a day’s velocity. The two possible centers are disambiguated by the direction of travel: entering moves toward the center. A very short chord is discarded. A center that later contradicts what the jellyfish senses is thrown away.

It loiters inside a zone it cares about. A loiter plan is a short cycle, at most 20 days, with little net drift and a limited excursion, so the jellyfish stays near the anchor. Once it knows both centers, it commutes. A travel plan is a pair of currents whose day counts sum to the destination, checked on all nine torus images of the point. Eat and reproduce are always requested. Both are no-ops outside the right zone and season.

The memory layout is one fixed float32 struct, 263 bytes. `choose_field_formats` says the widths are hard-coded for the 1024-byte maximum and can shrink later. If `memory_size` is below that struct, `act` returns deep and does nothing else. The simulator default of 8 bytes, and the 64-byte setting used on class day 2, both take that fallback.

The 12:40 PM commit changes route choice. Among routes that reach the destination, the planner prefers the one that spends fewer days inside the predator disk, and then the fastest.

**Why**

The spec gives no position and no map. A jellyfish knows its depth, the current, whether it is in each zone, the calendar, its birth date, its memory, and its remaining reproduction capacity. The chord-and-comb design is how it can learn circles it cannot see and move in a direction no single current points.

The same morning’s evaluation, `players/group3/results/eval_20261123_120702.csv`, is 5 seeds × J in {10, 20, 40} × lifetime in {3, 4, 5} years, 3600 days, 1024 bytes. Seeds 1 and 5 hit the 2000 cap on every setting (day to 10×J is 632). Seeds 2, 3, and 4 went extinct. Seed 2 died around day 592–1277 with 0 or 1 birth, entirely to predators. Seed 3 and seed 4 also died of predation, with only a handful of births at small J. The predator-aware router is the response to that result, still inside the same morning. The design notes explicitly leave predator avoidance during loiter as later work.

**What the late pull left on `main`**

At 1:00:00 PM, `main` still held the 17-line stub. The TA merged `group3-algorithm-player` at 1:03 PM (`6721c31`, course pull request #12). That is inside the late-pull window. The Monday, November 23 submission is the full geometric player, including the predator-aware router from 12:40 PM.

## Wednesday, November 25, 2026, 1:00 PM

No commits to `players/group3` in this window. By 11:59 AM the Monday player was on `main`, along with the day-1 class log (`92bd8e1`, “results from day 1”).

**What that log shows**

`resultsday1.txt` runs group 3 alone:

`uv run main.py --players -J 100 -S 205 -T 1800 -M 1024 --seed 95527`

Final population 16,370, peak 16,408, 16,948 births, 678 eaten, 0 dead of old age. Time to 10×J is day 992. Time to 100×J is day 1712. The run took 467 seconds, far more than any other group in that file, because the population is large and `act` does real work.

That is the Monday player on a kind seed at full memory. It matches the internal grid, where seed 1 also lives. It says nothing about seeds 2, 3, and 4, which die.

## Monday, November 30, 2026, 1:00 PM

**Commit.** November 28, 8:38 PM, Gautam Agarwal. “Time the commute to the season and shrink group 3 memory.” Pull request: [Time the commute to the season and shrink group 3 memory](https://github.com/GAInTheHouse/jellyfish/pull/1). Merged to the fork at 8:38 PM the same night.

**What changed**

Four switches. The graded player, the one `main.py` runs with no environment variable, is season plus the predator-safe anchor. The other two stay off unless `GROUP3_STRATEGIES` names them. `full` still turns every switch on for comparison. `baseline` turns them all off.

- **Season.** Leave so the planned path enters the breeding disk just before day 271, and the feeding disk just before day 91, with a 5-day margin. The timer counts the day the path enters the disk, which is earlier than the day it reaches the center. A trip that cannot arrive before the season ends waits a year. Travel stops the day the target zone is sensed. An early arrival holds at the anchor through fall. New file: `schedule.py`.
- **Predator.** Loiter and travel aim at `safe_anchor`: the zone center when the predator is at least 250 km away, otherwise the far side of the zone disk. A jellyfish holding station inside the predator rides the current most aligned with the outward direction, or the reverse of the entry velocity when the center is unknown. A comb or a trip that merely crosses the disk keeps its plan. Reversing out and resuming the same leg walks straight back in.
- **Stagger, off by default.** Each original draws one salt byte on day 1 and offsets its first search lane by `salt % 16` days. Half the salts take the opposite side of the sweep. Offspring inherit the salt and do not explore again.
- **Linear algebra, off by default.** A lane offset uses the same two-current solve as travel. Loiter searches for a short kernel cycle and falls back to one day at deep when the currents share a half-plane. Extra border crossings become rows of a circle fit, and a later fit may only refine a center it already has.
- **Memory.** Float32 above the float layout. Below that, packed layouts at 64, 32, and 16 bytes. The 64-byte pack keeps uint16 headings, int16 coordinates at 0.1 km, border scratch, and the stored plan. The 32-byte pack uses uint8 headings and both zone centers plus the predator; plans are recomputed each day. The 16-byte pack uses 6-bit headings and 12-bit coordinates, and stores position and the two zone centers, with no predator center and no salt. Below 16 bytes the jellyfish stays at deep.

`ablate.py` runs each switch alone and stacked. The comparison table is `players/group3/results/ablation_20261128_201700.csv` (308 rows across hand-built scenarios plus random seeds). The pull request says the unit tests cover departure day, the safe anchor, fleeing, kernel loiter, the circle fit, the packed layouts, and the shipped default.

**Why**

Two failures of the Monday player.

The float layout does not fit 64 bytes. Class day 2 used 64 bytes. On the Monday player that setting is the deep fallback: the jellyfish drifts at 5 km/day and breeds only if it happens to be inside the zone.

Leaving at the first day of fall also wasted the summer. The pull request says the short trip used to enter the breeding zone on day 189. The timed trip enters on day 273. Season alone then lost random seed 5. Adding the predator anchor brought that seed back to the population cap. Stagger and linear algebra each dropped a map the current player already survived, so they stayed off the graded player and remained available for comparison.

**What the late pull left on `main`**

At 12:27 PM, `main` (`ec5cfd2`) still had the 520-line November 23 player. The TA merged the season-and-memory work at 1:10 PM the same day (`9edd1d8`). That is inside the late-pull window. The Monday, November 30 submission is season timing, the predator-safe anchor, and the 64-, 32-, and 16-byte packs. Stagger and linear algebra stay off.

## Wednesday, December 2, 2026, 1:00 PM

Two commits. They pull in different directions.

### Predator rescues

**Commit.** November 30, 6:53 PM, Gautam Agarwal. “Add one-way current rescues for predator crossings.” Pull request: [Add one-way current rescues for predator crossings](https://github.com/GAInTheHouse/jellyfish/pull/2).

**What changed**

Four rescues for oceans where every current shares a half-plane, so a jellyfish cannot cross the predator and then come back. The graded player is season, predator, sprint, rim, and park. Clear stays off. `full` remains the original four switches, with the rescues off, so the older ablation still means what it used to.

- **Sprint.** Leave the predator on the current that reaches the rim in the fewest days, including during search and travel. When the center is unknown, that is the fastest current.
- **Clear, off.** Do not end a trip, or stop a search, while the jellyfish is still inside the predator.
- **Rim.** When the currents share a half-plane and the center is known, step sideways until the road ahead misses the disk by 20 km.
- **Park.** On that same one-way ocean, wait on the depth that stays inside the zone and outside the predator the longest. The day that wait would enter the disk, cross on the exit-time current.

**Why, from the seed-2 table in the pull request**

Seed 2, 64 bytes, 10 jellyfish, 3-year lifetime. Season and predator alone go extinct on day 1003 with 1 birth.

| Switches on top of season+predator | At day 1440 | Births | Eaten |
| --- | --- | --- | --- |
| none | extinct day 1003 | 1 | 11 |
| sprint | extinct day 1081 | 5 | 13 |
| clear | extinct day 999 | 1 | 11 |
| rim | extinct day 1034 | 3 | 13 |
| park | alive, 25 jellyfish by day 1380 | 31 | 15 |
| sprint+park | alive, population 5 | 12 | 15 |
| sprint+rim+park | alive, population 8 | 17 | 18 |
| all four | alive, population 8 | 17 | 18 |

Park alone grows seed 2 fastest and goes extinct on seed 4. Sprint plus park survives seeds 1 through 5, and seed 2 reaches 25 jellyfish on day 2435. Adding rim keeps those five seeds and brings seed 2 to 25 on day 1715. That is the shipped set. Clear stays off because, alone, it dies earlier than doing nothing (day 999 versus day 1003).

### The 8-byte compact player, later reverted

**Commit.** December 2, 10:36 AM, kwang3704. Message: “12/2 deliverable.” One file, `player.py`, +172 lines.

**What it did**

A second policy for memory the packed layouts refuse. The check is `memory_size < required_memory_bytes`. At 64, 32, and 16 bytes the packed machine still runs, because `required_memory_bytes` returns 64, 32, or 16. Below that:

- At 8 bytes and up, `compact_action` stores 6-bit headings in 3 bytes, a position quantized to 256 steps per 1000 km, and a feeding landmark. Originals sample the four depths on the first four days, comb until they have seen the feeding zone, then commute. Inside the predator they ride the surface. Near the target they hold on the depth whose velocity is closest to the remaining error.
- Below 8 bytes, `sensor_sweep_action` camps deep when it is in the season’s zone, rides the surface inside the predator, and otherwise sweeps: 25 days at the surface and the rest of a 43-day cycle at a rotating sideways depth.

**What happened to it**

The course merged this at 2:04:07 PM (`d5abe27`, pull request #34) and reverted it at 2:04:34 PM (`8ee08d2`, pull request #39, author anylah, message `Revert "Group 3 - 12/2 deliverable"`). Both timestamps are four minutes after 2:00 PM, just outside the late-pull window used here, and the revert landed 27 seconds after the merge. The compact policy was on `main` for those 27 seconds and did not remain. The revert message gives no reason. At 64 bytes the rescued geometric player still runs, so the compact code would only have affected the default 8-byte case and anything smaller. The player that stayed, and the player the next cycle starts from, is sprint, rim, and park.

**What the late pull left on `main`**

At 1:00:00 PM, `main` still held the November 28 season player (`9edd1d8`). The TA merged the fork at 1:04 PM (`bd5a83b`, pull request #24). That merge contains sprint, rim, and park and does not contain `compact_action`. It is inside the late-pull window. The Wednesday, December 2 submission is season, predator, sprint, rim, and park.

**Class day 2**

`resultsday2.txt` was committed at 1:12 PM (`c94c8d1`, “results from day 2”), eight minutes after the rescue player was on `main`. The group 3 line is:

`uv run main.py --players 10 -J 20 -S 205 -T 1800 -M 64 --seed 2`

Group 3 finishes at 0. Peak 20, 3 births, 23 eaten, 0 dead of old age. Every other group in that file is alive. The log does not name the commit that was executed. The rescue pull request’s own seed-2 run used J=10 and a 3-year life, and that run survived with sprint, rim, and park. Day 2 used J=20, a 205-year lifetime, and 1800 days, so the class log is a different experiment from the table that justified shipping the rescues.

## Monday, December 7, 2026, 1:00 PM

### The revert

December 2, 2:04 PM, anylah. The revert described above. The player is again season, predator, sprint, rim, and park, with 64/32/16-byte packs and a deep fallback below 16 bytes.

### Tiny-memory policies

**Commit.** December 4, 12:26 AM, Gautam Agarwal. “Ship the tiny-memory policy that won each size.” Pull request: [Ship a tiny-memory policy for 8, 4, 2, and 1 byte](https://github.com/GAInTheHouse/jellyfish/pull/4). New files: `tiny.py`, `tiny_bakeoff.py`, `tests/test_tiny.py`, `results/tiny_20261204_050836.csv`.

**What changed**

Below 16 bytes the commute cannot store headings, a position, and both zone targets, so those jellyfish had been sitting at deep. Three policies that fail on different oceans now cover that range. Each size ships the one that won a fixed bake-off. Sizes between the named tiers round down (9–15 use the 8-byte pack, and so on). Eat and reproduce stay on. A day that starts inside the predator rides the surface. The other policies stay callable through `tiny_policy` or `GROUP3_TINY`.

- **Chart** remembers places. At 8 and 4 bytes it is the existing mode machine on a packed layout: a coarse position, sentinel headings, and, at 8 bytes, the feeding entry point. Breeding is the birth origin, and offspring rebase into that frame. At 2 and 1 byte it stores a 24-degree bearing per goal and re-derives the depth from today’s heading.
- **Route** remembers depths. Four depth slots, two for feeding and two for breeding, alternate on odd and even days. Extra bytes add patience, an eat counter, and the length of the last breeding trip.
- **Sweep** covers the ocean. A 32-day cycle is 24 days on the surface and 8 days at a sideways depth, then a camp inside the season’s zone.

**Why, from the bake-off**

Group 3 alone, headless, J=10, lifetime 3 years, 3600 days, seeds 1–10, at 1, 2, 4, and 8 bytes. Same seeds for every policy. Sort is median survival, then median births, then fewer predator deaths, then an earlier day to 100 jellyfish. Deep-only is the baseline: 0 of 10 seeds alive, 0 births, at every size. Full rows are in `players/group3/results/tiny_20261204_050836.csv`.

| Bytes | Shipped | Alive | Median births | Median predator deaths | Median day to 100 |
| --- | --- | --- | --- | --- | --- |
| 8 | Chart | 8/10 | 5633 | 525 | 828 |
| 4 | Chart | 6/10 | 4558.5 | 2260.5 | 674 |
| 2 | Route | 6/10 | 486.5 | 289.5 | 1371 |
| 1 | Sweep | 6/10 | 476.5 | 279 | 1352 |

Day to 100 is the median of the seeds that reached it. Every winner beat deep-only. Sweep was still alive on 6 of 10 seeds at year 10, so a stable population fit in one byte.

### Morning tweaks

**Commit.** December 7, 12:15 PM, Sai Srivatsa (git author Sai81, co-authored as Sai Srivatsa). Message: “tweaks.” Pull request: [tweaks](https://github.com/GAInTheHouse/jellyfish/pull/6). Three edits.

- In `handle_travel`, if a one-shot plan is still running and the predator center has just become known, and the current plan spends days inside the disk, replace it when a freshly planned route spends fewer days there.
- In `schedule.py`, feeding departure uses a 2-day margin (`ARRIVAL_MARGIN_DAYS_FEEDING = 2`) instead of the 5-day margin still used for breeding. The comment says the earlier arrival is there to maximize eat days.
- In `tiny.py`, Route’s patience limit drops from 120 missed trips to 90. The comment says this is faster learning from failed routes.

**What the late pull left on `main`**

At 1:00:00 PM, `main` still held the December 2 rescue player (`8ee08d2`). The TA merged the fork at 1:17 PM (`198e17d`, pull request #40), inside the same 1:15–1:18 PM batch as the other groups. That merge contains Chart, Route, Sweep, the bake-off CSV, and the 12:15 PM tweaks (the replan, the 2-day feeding margin, and patience 90). It does not contain Pace, Atlas, or the fixed-map regression. Those were committed at 7:16 PM the same day and belong to Wednesday, December 9. The Monday, December 7 submission is the tiny-memory player.

## Wednesday, December 9, 2026, 1:00 PM

This window is the current player. All three commits were on `main` before 1:00 PM. The last is 10:55 AM. No later commit exists as of December 13.

### Keep survival from falling as memory grows

**Commit.** December 7, 7:16 PM, Gautam Agarwal. “Keep group 3 survival from falling as memory grows.” Pull request: [Keep group 3 survival from falling as memory grows](https://github.com/GAInTheHouse/jellyfish/pull/5). New file: `map_regression.py`, plus the `results/maps_20261207_*.csv` grids. The shipped grid is `maps_20261207_232413.csv`.

**The scoring rule**

Nine fixed layouts under `maps/group1`, `maps/group3`, `maps/group5`, `maps/group7`, and `maps/template`. Seeds 1–5. Memory sizes 1, 2, 4, 8, 16, and 1024 bytes. Each run is J=10, a 3-year lifetime, 3600 days, group 3 alone. A run is alive when it does not crash, `extinct_day` is empty, and at least one jellyfish is left at day 3600. That is 45 runs per memory size. A larger memory is required to survive at least as many of those runs as the size below it.

**What each size does, and why**

| Bytes | What runs | Alive | Median births | Median predator deaths | Median day to 100 |
| --- | --- | --- | --- | --- | --- |
| 1 | Sweep | 25/45 | 3441 | 12 | 1354 |
| 2 | Pace and Atlas, half the founders each | 27/45 | 3805 | 11 | 1711 |
| 4 | The same school | 27/45 | 3805 | 11 | 1711 |
| 8 | Chart, and Pace when the ocean is one heading or a pair of opposite lanes | 32/45 | 6074 | 146 | 637 |
| 16 | That same 8-byte chart | 32/45 | 6074 | 146 | 637 |
| 1024 | Commute, with the same Pace gates, and a replan once the predator center is known | 35/45 | 6050 | 54 | 636 |

Medians are over the runs that stay alive. Day to 100 is the day the population first reaches 10×J.

- **Sweep (1 byte)** camps deep inside the season’s zone and flees the predator. It is the only shipped policy that survives a seed of `classic_collinear_disjoint`, and it survives 4 of 5 seeds of `heavy_overlap`. It dies on `wraparound` and on `classic_collinear`. Score 25/45.
- **Pace** rides deep inside the season’s zone and on the surface everywhere else, including inside the predator.
- **Atlas** stores one quadrant per depth. Founders sample depths 0–3 on days 0–3. Offspring inherit the record. The school rides the depth whose quadrant matches the bearing learned on arrival.
- **2 and 4 bytes** split the founders half and half between Pace and Atlas. Offspring keep that choice. Pace holds `heavy_overlap` (5/5), where the fast entry current crosses the safe sliver. Atlas holds `top_right` (5/5) and a seed of `classic`, where camping deep misses the crossing. Together they score 27/45. Adding the 4-byte geometric chart as a third lineage scored 26, so the school stays two lineages. Route’s patience counter, now 90 missed trips, is unused by this school.
- **Chart at 8 bytes** is the mode machine, replaced by Pace when every stored heading falls in one 24° bin, or when the ocean is exactly two such bins half a circle apart. `group7_birth_lanes` is that second case: the only currents are east and west, and the breeding disk overlaps the predator, so a loiter dies there and Pace lives 5/5. The bins have to agree inside each lane. Wraparound seed 1 has headings in opposite quadrants that are not two bins, and the chart already survives it. Feeding trips in this machine leave so the arrival is 2 days before summer, which is Sai Srivatsa’s morning change. Score 32/45.
- **16 bytes** keeps the commute’s name and runs this 8-byte chart in the first 8 bytes. The 16-byte pack stores the feeding and breeding centers and does not store the predator center, so the geometric commute holds station inside `heavy_overlap`. The 8-byte chart keeps that map at 5/5, and 16 bytes therefore ties 8 bytes at 32/45.
- **The 1024-byte commute** keeps the same Pace gates and adds a geometric replan. Once the predator center is known, a one-shot travel plan that spends days inside the disk is replaced when a new plan spends fewer. That center is what the 8-byte and 16-byte charts do not have. The commute survives every `wraparound` seed (5/5) and reaches 35/45. Among survivors its median predator deaths are 54, against 146 for the chart. Median births stay about 6050, and the median day to 100 jellyfish stays 636.

Per map, out of 5 seeds:

| Map | 1 byte | 2 and 4 | 8 and 16 | 1024 |
| --- | --- | --- | --- | --- |
| `classic_collinear` | 0 | 1 | 0 | 0 |
| `classic_collinear_disjoint` | 1 | 0 | 0 | 0 |
| `sheltered` | 5 | 5 | 5 | 5 |
| `heavy_overlap` | 4 | 5 | 5 | 5 |
| `opposed_currents` | 5 | 5 | 5 | 5 |
| `group7_birth_lanes` | 5 | 5 | 5 | 5 |
| `classic` | 1 | 1 | 5 | 5 |
| `top_right` | 4 | 5 | 5 | 5 |
| `wraparound` | 0 | 0 | 2 | 5 |

Both group-1 collinear maps stay at 0/5 for the chart and the commute. Pure Pace is the only candidate with a survivor on `classic_collinear`, and only on 1 of 5 seeds. The school keeps that one seed at 2 and 4 bytes. The chart and the commute sample headings for four days before they would Pace, and they miss it. `sheltered`, `opposed_currents`, and `group7_birth_lanes` are 5/5 at every shipped size. `classic` and `top_right` become 5/5 once the chart is available. `wraparound` is the gain from 16 bytes to 1024: 2/5 becomes 5/5.

### Nested memory

**Commit.** December 9, 9:13 AM, Gautam Agarwal. “Nest group 3 memory so each added byte can raise survival.” Pull request: [Nest group 3 memory so each added byte can raise survival](https://github.com/GAInTheHouse/jellyfish/pull/7). New file: `layout.py`. Large edits to `memory.py`, `tiny.py`, `player.py`, and `map_regression.py`.

**What changed**

Memory is one prefix. A field is present only when its last bit fits, and a missing field decodes as the smaller policy’s default. `required_memory_bytes` stays 1, so a short array never falls back to a deep hold.

Small arrays run the shuttle. One byte is the sweep that clears the 25/45 floor. Two and three bytes split the founders between Pace and Atlas. Four bytes keeps the second founder on Atlas, which is the disjoint seed the even split loses. From 8 bytes up the geometric machine runs, except on the heavy overlap: once the four headings match that map, the school paces, because the commute walks feeders into the predator. A Pace jellyfish whose headings spread, and are not that heavy set, joins the machine. That is what holds the third wraparound seed.

The 32-byte prefix stores the commute and 0.1 km zone centers. A 0.1 km position written before those centers dropped the classic template, so position stays on the 14-bit fix until the float pair fits (byte 60). Offspring keep the parent’s frame once the breeding anchor fits, and the border chord is solved once those bytes exist.

**Why, from the new scores**

Scored with the official maps, seeds 1–5, stop at population 2000. The pull request reports 121 tests passed.

- 1 byte stays 25/45.
- 2 bytes stays 27/45.
- 3 bytes is at least the 2-byte row on every map.
- 4 bytes rises to 28/45, from keeping the second founder on Atlas.
- 8 bytes rises to 33/45.
- 16 bytes rises to 34/45, and 16 is at least 8 on every map.
- 32, 64, and 1024 bytes are each 35/45. Both collinear maps are 1/5 (seed 3). Wraparound is 3/5. Sheltered, heavy overlap, opposed, birth lanes, classic, and top-right are 5/5.

The monotone rule is the reason for the nesting. A larger layout that forgot the predator center, or that wrote a precise position before the centers existed, had been surviving fewer maps than the smaller policy. A prefix cannot drop a field the smaller policy was using.

### Late birthing and the one-byte recovery

**Commit.** December 9, 10:55 AM, kwang3704. “Changes to 1, 8, 16 byte players, added late birthing.” Pull request: [Changes to 1, 8, 16 byte players, added late birthing](https://github.com/GAInTheHouse/jellyfish/pull/9). The pull request body is empty. The commit body says “Modifications to 8 and 16 byte player” and “Added late birthing and one-byte recovery.” The whole diff is `player.py`, +123/−20. The behavior below is what that diff does. The pull request does not record a separate experimental table.

All of this runs only when the tiny policy is the shuttle.

- **1 byte, and a lifetime of exactly 2 years.** `one_byte_recovery` replaces the ordinary sweep. The high bit of the single memory byte is set while the jellyfish is camped in the feeding zone and is not trying to breed. After it drifts out, and it is not yet breeding season, it tries one other current: medium if the sweep’s sideways depth is deep, otherwise that sideways depth. Inside the predator it still rides the surface. Inside the season’s goal it still camps at deep. The point of the bit is to notice that the sweep just lost a zone it had been holding, and to try a different current once instead of repeating the same cycle.
- **8 and 16 bytes, and a lifetime of exactly 1 year.** Two related changes.
  - **Late birthing.** In winter, inside the breeding zone, outside the predator, with reproduction capacity left, `reproduce` is forced off while the remaining window is longer than `capacity + 10` days. The window is the smaller of the days left in winter and the days left in the jellyfish’s life. Offspring are therefore born late. On a one-year life, a jellyfish born early in winter dies at the start of the following winter, before it can breed. One born near the end of winter lives through the next summer and into that winter.
  - **Age-aware departure.** `should_leave_with_age_deadline` replaces the ordinary season departure for these two sizes at a one-year life. The engine checks old age before it runs the day’s action, so the last day the jellyfish can breed is the day before it would die. If that day falls before winter starts, it does not leave for breeding at all. While it is safely in the feeding zone in summer, it stays an extra few eat-days when those days produce one more offspring and that offspring still fits in the remaining winter days. Otherwise it leaves as soon as another day’s delay would cost a birth.

**What the late pull left on `main`**

This player was already on `main` before 1:00 PM. The last commit is 10:55 AM (`6431fc9`). Nothing further was merged by 2:30 PM. That commit is still the tip of `main` on December 13.

## Facts a report should keep straight

Treat a TA merge through about 2:00 PM Eastern as that day’s 1:00 PM submission. The table in “How a cycle is defined” is the list of those pulls.

- Monday, November 23 is the full geometric player. The stub was what `main` held at 1:00:00. The TA pulled the real player at 1:03 PM.
- Monday, November 30 is season timing plus the packed layouts. The November 23 player was what `main` held at 12:27 PM. The TA pulled the new player at 1:10 PM.
- Wednesday, December 2 is sprint, rim, and park on top of the season player. The TA pulled that at 1:04 PM. The 8-byte compact player was merged at 2:04 PM and reverted at 2:04 PM, so it is an attempt from that morning and it is not the player that remained.
- Monday, December 7 is Chart, Route, Sweep, and the morning tweaks. The TA pulled those at 1:17 PM. Pace, Atlas, and the map grid came at 7:16 PM and are the Wednesday, December 9 submission, together with the December 9 morning commits.
- Wednesday, December 9 was on `main` before 1:00 PM. There was no late pull that day.

The December 4 bake-off (10 random seeds, reported as alive/10) and the December 7 map grid (9 maps by 5 seeds, reported as alive/45) are different experiments. Chart’s bake-off win at 4 and 8 bytes is why it was shipped on December 4. Its losses on `heavy_overlap` and `group7_birth_lanes` are why December 7 replaced the 2-byte and 4-byte policy with the Pace/Atlas school and gated the 8-byte chart with Pace.

## File map at the current tip

| File | Role |
| --- | --- |
| `players/group3/player.py` | State machine, shuttle dispatch, late birthing, one-byte recovery |
| `players/group3/memory.py` | Prefix packer. A field exists only when its bits fit |
| `players/group3/layout.py` | Which fields fit at which byte |
| `players/group3/navigation.py` | Dead reckoning, chords, travel, loiter, comb, sprint, rim, park |
| `players/group3/schedule.py` | Season departure. Feeding margin is 2 days. Breeding margin is 5 |
| `players/group3/strategies.py` | Season, predator, stagger, linalg, and the rescue switches |
| `players/group3/tiny.py` | Sweep, Pace, Atlas, Chart, Route, and the school split |
| `players/group3/map_regression.py` | The 45-run fixed-map grid |
| `players/group3/tiny_bakeoff.py` | The December 4 random-seed bake-off |
| `players/group3/ablate.py` | The November 28 switch ablation |
| `players/group3/evaluate.py` | The November 23 random-seed grid |
| `players/group3/docs/algorithm.md` | Design notes, including the season/predator/stagger/linalg iteration |
| `players/group3/results/` | The CSVs cited above |

## Commit list, in cycle order

Author times are Eastern.

**Monday, November 23**

- `306c97d` 2026-11-19 10:09 ryn-77 — project 4
- `566f171` 2026-11-19 10:14 ryn-77 — empty players
- `06d228c` 2026-11-23 11:58 TonyWang — memory interface, navigation math, mode state machine
- `2c8ae33` 2026-11-23 12:03 TonyWang — tests; reject ambiguous chords
- `5f39cb8` 2026-11-23 12:07 TonyWang — evaluation script
- `1a747f9` 2026-11-23 12:20 TonyWang — design notes and first evaluation CSV
- `b0d1108` 2026-11-23 12:40 TonyWang — predator-aware travel, then fastest route

**Wednesday, November 25**

No commits.

**Monday, November 30**

- `640e2f1` 2026-11-28 20:38 Gautam Agarwal — season timing and packed memory

**Wednesday, December 2**

- `28cccbc` 2026-11-30 18:53 Gautam Agarwal — sprint, rim, park; clear stays off
- `c8c7abe` 2026-12-02 10:36 kwang3704 — 8-byte compact player and sub-8-byte sweep

**Monday, December 7**

- `d7c8e05` 2026-12-02 14:04 anylah — revert the 12/2 deliverable
- `25b8562` 2026-12-04 00:26 Gautam Agarwal — Chart, Route, and Sweep
- `0aee41b` 2026-12-07 12:15 Sai Srivatsa — replan, 2-day feeding margin, patience 90

**Wednesday, December 9**

- `8b846d2` 2026-12-07 19:16 Gautam Agarwal — Pace/Atlas school and the map grid
- `bd528b6` 2026-12-09 09:13 Gautam Agarwal — nested prefix memory
- `6431fc9` 2026-12-09 10:55 kwang3704 — late birthing and one-byte recovery
