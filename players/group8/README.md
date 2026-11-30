# Group 8 player

Summer in the feeding zone, spawn in winter, travel in between.

| File            | Job                                                      |
| :-------------- | :------------------------------------------------------- |
| `player.py`     | Yearly cycle, exploration, dead reckoning                |
| `navigation.py` | Routes over current pairs, predator detours, zone dwell  |
| `zones.py`      | Zone-centre estimates, recalibrated on every observation |
| `memory.py`     | Bit-packed state; layout chosen from the memory size     |
| `genes.py`      | Heritable settings that mutate in offspring              |
| `tiny.py`       | Fallback for 1-5 bytes (evolving route, no map)          |
| `evaluate.py`   | Multi-seed comparison                                    |

## Memory tiers (bits per field)

| Bytes | Position (each axis) | Heading (each) | Feeding (each axis) | Predator (each axis) | Genes |
| :---- | -------------------: | -------------: | ------------------: | -------------------: | ----: |
| 6     |                    7 |              3 |                   5 |                    3 |     0 |
| 7     |                    8 |              4 |                   6 |                    3 |     0 |
| 8-9   |                    9 |              5 |                   6 |                    4 |     0 |
| 10-15 |                   11 |              6 |                   7 |                    6 |     3 |
| 16+   |                   16 |              8 |                   8 |                    8 |     6 |

Positions are relative to the estimated breeding-zone centre, so it needs no
storage. Bytes beyond 16 are unused.

```bash
uv run python -m pytest players/group8/tests
uv run python -m players.group8.evaluate --memory 1 6 8 16 1024 --seeds 20
```
