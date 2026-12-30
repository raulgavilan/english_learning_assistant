import random

from exercises.selection import order_for_practice, weighted_score


def test_weighted_score_uses_last_three_newest_first():
    # (1.0*3 + 0.5*2 + 0.0*1) / 6
    assert weighted_score([1.0, 0.5, 0.0, 0.0]) == 4 / 6


def test_weighted_score_with_fewer_attempts():
    assert weighted_score([0.5]) == 0.5
    assert weighted_score([1.0, 0.0]) == 3 / 5


def test_weighted_score_without_attempts_is_none():
    assert weighted_score([]) is None


def test_unattempted_items_come_first_then_lowest_score():
    scores = {1: 0.9, 2: 0.2, 3: 0.5}
    order = order_for_practice([1, 2, 3, 4, 5], scores, random.Random(0))

    assert set(order[:2]) == {4, 5}
    assert order[2:] == [2, 3, 1]


def test_order_is_deterministic_with_seeded_rng():
    ids = list(range(20))
    assert order_for_practice(ids, {}, random.Random(7)) == order_for_practice(
        ids, {}, random.Random(7)
    )
