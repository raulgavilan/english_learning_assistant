from datetime import datetime

from pytest import approx

from exercises.selection import summarize_history


def test_summarize_history_counts_attempts_and_latest_date():

    t1, t2, t3 = (datetime(2026, 11, d) for d in (1, 2, 3))

    # Deliberately unordered.
    rows = [(1, 0.0, t1), (1, 1.0, t3), (1, 0.5, t2), (2, 0.8, t2)]

    progress = summarize_history(rows)

    assert set(progress) == {1, 2}

    assert progress[1].attempts == 3
    assert progress[1].last_practised == t3
    # Newest first: 1.0*3 + 0.5*2 + 0.0*1 over 6.
    assert progress[1].score == approx((3.0 + 1.0) / 6)

    assert progress[2].attempts == 1
    assert progress[2].score == approx(0.8)


def test_summarize_history_empty():

    assert summarize_history([]) == {}
