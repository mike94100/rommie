"""Full-sync deletion guard: malformed/implausible RomM responses must not mass-delete."""

import pytest

from rommie.tasks.romm_sync import _plan_deletions


def test_normal_deletions_allowed():
    existing = {str(i) for i in range(100)}
    seen = {str(i) for i in range(95)}  # 5 legitimately removed
    assert _plan_deletions(existing, seen) == {str(i) for i in range(95, 100)}


def test_empty_seen_with_existing_rows_aborts():
    with pytest.raises(RuntimeError, match="no games"):
        _plan_deletions({"a", "b"}, set())


def test_mass_deletion_aborts():
    existing = {str(i) for i in range(100)}
    seen = {str(i) for i in range(10)}  # would delete 90/100
    with pytest.raises(RuntimeError, match="mass deletion"):
        _plan_deletions(existing, seen)


def test_small_mirror_allows_full_churn_below_threshold():
    # <=10 removals never trips the ratio guard (e.g. tiny test libraries).
    assert _plan_deletions({"a", "b", "c"}, {"a"}) == {"b", "c"}


def test_empty_mirror_no_guard():
    assert _plan_deletions(set(), set()) == set()
    assert _plan_deletions(set(), {"x"}) == set()
