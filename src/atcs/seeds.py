"""Named seed splits. Train, validation and test seeds never overlap."""

from __future__ import annotations

from atcs.config import SeedSplit

SPLIT_BASE: dict[SeedSplit, int] = {"train": 0, "validation": 10_000, "test": 20_000}
SPLIT_SIZE = 10_000


def seeds_for(split: SeedSplit, n: int, offset: int = 0) -> list[int]:
    if offset + n > SPLIT_SIZE:
        raise ValueError("seed range exceeds split size")
    base = SPLIT_BASE[split]
    return [base + offset + i for i in range(n)]


TRAIN_BLOCK = 2_500  # train seeds reserved for each training seed (0-3)


def split_of(seed: int) -> SeedSplit:
    for split, base in SPLIT_BASE.items():
        if base <= seed < base + SPLIT_SIZE:
            return split
    raise ValueError(f"seed {seed} outside all splits")
