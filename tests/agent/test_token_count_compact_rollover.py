"""Regression proof: compact token counts must roll over at a unit boundary.

``format_token_count_compact`` scales a count into K/M/B and rounds to a
tier-dependent number of decimals. At the 0-decimal tier the rounding can carry
the scaled value up to ``1000`` (e.g. ``999,999 / 1_000 == 999.999`` which
formats as ``"1000"``), producing the impossible 4-digit mantissa ``"1000K"``
instead of rolling over to the next unit (``"1M"``). This pins the boundary
behaviour so the rollover cannot regress.
"""

from __future__ import annotations

import pytest

from agent.usage_pricing import format_token_count_compact


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # --- the rollover bug: must promote to the next unit, never "1000X" ---
        (999_500, "1M"),
        (999_999, "1M"),
        (-999_999, "-1M"),
        (999_500_000, "1B"),
        (999_999_999, "1B"),
        (-999_999_999, "-1B"),
        # --- unaffected normal cases (guard against over-correction) ---
        (999, "999"),
        (0, "0"),
        (1_500, "1.5K"),
        (999_499, "999K"),
        (1_000_000, "1M"),
        (1_234_567, "1.23M"),
        (1_000_000_000, "1B"),
    ],
)
def test_compact_token_count_rolls_over_at_unit_boundary(value: int, expected: str) -> None:
    assert format_token_count_compact(value) == expected


def test_no_result_ever_has_a_four_digit_mantissa() -> None:
    """No formatted count should read like ``1000K`` / ``1000M`` — that always
    means a rollover was missed."""
    for value in (999_500, 999_900, 999_999, 999_500_000, 999_999_999):
        out = format_token_count_compact(value).lstrip("-")
        assert not out.startswith("1000"), f"{value} -> {out!r} (missed rollover)"
