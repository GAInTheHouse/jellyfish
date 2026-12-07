import random

from players.group7.player import Player7
from players.group7.timing import WINTER_FIRST, birth_start


def test_one_year_lifespan_waits():
    # A founder with S = 1 (dies on day 360) should hold births until late,
    # so its young have time to breed before they die next winter.
    start = birth_start(271, 270, 360, 6)
    assert start > WINTER_FIRST + 30
    assert start + 6 <= 360  # and still has every birth before it dies


def test_long_lifespan_does_not_wait():
    assert birth_start(271, 270, 205 * 360, 6) == WINTER_FIRST


def test_parent_about_to_die_gives_birth_now():
    # Dies in 3 days: no time to wait.
    assert birth_start(300, 357, 360, 6) <= 300


def test_gene_byte_never_overlaps_maps():
    for m in (16, 32, 64, 128, 256, 512, 1024):
        p = Player7(m, 1080, random.Random(1))
        used = p.layout.total_bytes
        if p.grid:
            used = max(used, p.grid.offset) + p.grid.nbytes * len(p.grid.zones)
        assert p.gene_at == m - 1 >= used
