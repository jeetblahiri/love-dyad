"""Discrete simulated clock: days × windows. Simulated time never uses wall-clock time.

Day 0 is the pre-contact baseline day (instruments only). Simulation days run 1..D.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

ALL_WINDOWS = ("morning", "afternoon", "evening", "night")
WINDOW_HOURS = {"morning": 8, "afternoon": 13, "evening": 18, "night": 22}
BASE_DATE = datetime(2027, 3, 1)  # a Monday; fictional calendar anchor
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


@dataclass(frozen=True)
class SimClock:
    windows: tuple[str, ...] = ALL_WINDOWS

    @property
    def n_windows(self) -> int:
        return len(self.windows)

    def window_name(self, w: int) -> str:
        return self.windows[w]

    def timestamp(self, day: int, w: int) -> str:
        dt = BASE_DATE + timedelta(days=day - 1, hours=WINDOW_HOURS[self.windows[w]])
        return dt.strftime("%Y-%m-%dT%H:%M")

    def weekday_index(self, day: int) -> int:
        return (day - 1) % 7

    def weekday(self, day: int) -> str:
        return WEEKDAYS[self.weekday_index(day)]

    def is_weekend(self, day: int) -> bool:
        return self.weekday_index(day) >= 5

    def abs_window(self, day: int, w: int) -> int:
        """Monotone window index used for latencies (in windows)."""
        return day * self.n_windows + w

    def describe(self, day: int, w: int) -> str:
        return f"Day {day} ({self.weekday(day)}), {self.window_name(w)}"
