import random
from dataclasses import dataclass
from datetime import datetime

# Weights for the most recent attempts, newest first.
SCORE_WEIGHTS = (3, 2, 1)


def weighted_score(scores_newest_first: list[float]) -> float | None:
    """
    Weighted average of the last len(SCORE_WEIGHTS) scores, newest
    weighted most. None when there are no scores.
    """

    recent = scores_newest_first[:len(SCORE_WEIGHTS)]

    if not recent:
        return None

    weights = SCORE_WEIGHTS[:len(recent)]

    return sum(s * w for s, w in zip(recent, weights, strict=True)) / sum(weights)


def order_for_practice(
    item_ids: list[int],
    scores: dict[int, float],
    rng: random.Random | None = None,
) -> list[int]:
    """
    Never-attempted items first (random order), then attempted items
    from lowest to highest score (random tie-break).
    """

    rng = rng or random.Random()

    def key(item_id):
        score = scores.get(item_id)
        if score is None:
            return (0, 0.0, rng.random())
        return (1, score, rng.random())

    return sorted(item_ids, key=key)


@dataclass
class ItemProgress:

    # Weighted average of the last attempts (see weighted_score).
    score: float

    attempts: int

    last_practised: datetime


def summarize_history(
    rows: list[tuple[int, float, datetime]],
) -> dict[int, ItemProgress]:
    """
    Fold (lesson_item_id, score, answered_at) rows into one ItemProgress
    per item. Order within an item doesn't matter. Items with no rows
    are absent.
    """

    history: dict[int, list[tuple[datetime, float]]] = {}

    for item_id, score, answered_at in rows:
        history.setdefault(item_id, []).append((answered_at, score))

    progress = {}

    for item_id, attempts in history.items():

        attempts.sort(key=lambda attempt: attempt[0], reverse=True)

        progress[item_id] = ItemProgress(
            score=weighted_score([score for _, score in attempts]),
            attempts=len(attempts),
            last_practised=attempts[0][0],
        )

    return progress
