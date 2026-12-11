"""Data shapes shared by the fetchers, the catalogue and main."""
from dataclasses import dataclass, field
from typing import Callable, Optional


@dataclass
class Fetched:
    series: list                     # [{"name", "kind", "points"}]; series[0] is the main actual series
    pair: Optional[tuple] = None     # (latest, previous) when not derived from series[0]
    facts: list = field(default_factory=list)  # [["Rentenniveau 2025", "48,0 %"], ...]
    window_days: Optional[int] = None  # `pair` compares means over this many days (None: single periods)


@dataclass
class Topic:
    id: str
    group: str
    title: str
    unit: str
    frequency: str                   # daily | monthly | quarterly | yearly
    worse: str                       # up | down
    source: dict                     # {"name", "dataset", "url", "license"}
    value_range: tuple
    stale_after_days: int
    fetch: Callable[[], Fetched]
    suffix: str = ""                 # appended to values, e.g. " %"
    decimals: int = 1
    label: Optional[str] = None      # substitute label shown on the card
    needs: Optional[str] = None      # env var that must be set, else the topic is skipped
