"""Cleanup cutoffs must be month-boundary safe (regression: replace(day=...) crash)."""

from datetime import UTC, datetime

from rommie.tasks.cleanup import _cutoff


def test_cutoff_30_days_on_first_of_month():
    now = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
    assert _cutoff(30, now=now) == datetime(2026, 1, 30, 12, 0, tzinfo=UTC)


def test_cutoff_90_days_crossing_year():
    now = datetime(2026, 1, 15, tzinfo=UTC)
    assert _cutoff(90, now=now) == datetime(2025, 10, 17, tzinfo=UTC)
