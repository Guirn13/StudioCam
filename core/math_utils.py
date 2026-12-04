from __future__ import annotations


def clamp(value: float, min_value: float, max_value: float) -> float:
    return max(min_value, min(max_value, float(value)))


def make_even(value: int) -> int:
    return max(2, value - (value % 2))


def make_odd(value: int) -> int:
    return value if value % 2 == 1 else value + 1
