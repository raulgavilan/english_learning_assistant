"""
One-off migration to the Spanish -> English item model.

- lesson_items keep only Spanish-source rows; their accepted English
  answers move from translation_nodes into lesson_items.accepted_answers.
- lessons.constraints is backfilled from each lesson's original text.
- Existing exercise_answers are marked graded_by = 'fuzzy'.
- translation_graphs / translation_nodes / translation_edges and the
  language columns are dropped.

Everything runs in one transaction. Take a pg_dump backup first:

    python scripts/migrate_es_en.py --i-have-a-backup
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text  # noqa: E402

from database.connection import engine  # noqa: E402
from lessons.parser import parse_lesson  # noqa: E402

COUNTS = {
    "lessons": "SELECT count(*) FROM lessons",
    "lesson_items": "SELECT count(*) FROM lesson_items",
    "exercise_answers": "SELECT count(*) FROM exercise_answers",
    "lesson_notes": "SELECT count(*) FROM lesson_notes",
}


def _counts(conn):
    return {name: conn.execute(text(sql)).scalar() for name, sql in COUNTS.items()}


def _has_column(conn, table, column):
    return conn.execute(
        text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = :t AND column_name = :c"
        ),
        {"t": table, "c": column},
    ).first() is not None


def migrate(conn):

    if not _has_column(conn, "lesson_items", "source_language"):
        print("Already migrated - nothing to do.")
        return

    before = _counts(conn)
    print("Before:", before)

    # Answers from the other direction would be lost below.
    en_answers = conn.execute(text(
        "SELECT count(*) FROM exercise_answers a "
        "JOIN lesson_items i ON i.id = a.lesson_item_id "
        "WHERE i.source_language <> 'es'"
    )).scalar()
    if en_answers:
        raise SystemExit(f"Aborting: {en_answers} answers belong to non-Spanish items.")

    # 1. New columns.
    for sql in (
        "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS constraints TEXT",
        "ALTER TABLE lesson_items ADD COLUMN IF NOT EXISTS "
        "accepted_answers JSONB NOT NULL DEFAULT '[]'::jsonb",
        "ALTER TABLE exercise_answers ADD COLUMN IF NOT EXISTS feedback TEXT",
        "ALTER TABLE exercise_answers ADD COLUMN IF NOT EXISTS corrected_answer TEXT",
        "ALTER TABLE exercise_answers ADD COLUMN IF NOT EXISTS "
        "graded_by VARCHAR(20) NOT NULL DEFAULT 'llm'",
    ):
        conn.execute(text(sql))

    # 2. Accepted English answers for Spanish items, from their graph nodes.
    rows = conn.execute(text(
        "SELECT i.id, i.target_text, n.text "
        "FROM lesson_items i "
        "LEFT JOIN translation_graphs g ON g.lesson_item_id = i.id "
        "LEFT JOIN translation_nodes n ON n.graph_id = g.id AND n.language = 'en' "
        "WHERE i.source_language = 'es' "
        "ORDER BY i.id, n.position, n.id"
    )).all()

    answers: dict[int, list[str]] = {}
    targets: dict[int, str | None] = {}
    for item_id, target_text, node_text in rows:
        targets[item_id] = target_text
        bucket = answers.setdefault(item_id, [])
        if node_text and node_text.strip() and node_text.strip() not in bucket:
            bucket.append(node_text.strip())

    for item_id, accepted in answers.items():
        if not accepted and targets[item_id]:
            accepted = [targets[item_id]]
        conn.execute(
            text(
                "UPDATE lesson_items SET accepted_answers = CAST(:a AS jsonb), "
                "target_text = :t WHERE id = :id"
            ),
            {
                "a": json.dumps(accepted, ensure_ascii=False),
                "t": accepted[0] if accepted else targets[item_id],
                "id": item_id,
            },
        )
    print(f"Accepted answers set on {len(answers)} Spanish items.")

    # 3. Constraints from the original lesson text.
    lessons = conn.execute(text("SELECT id, original_text FROM lessons")).all()
    for lesson_id, original_text in lessons:
        conn.execute(
            text("UPDATE lessons SET constraints = :c WHERE id = :id"),
            {"c": parse_lesson(original_text or "").constraints, "id": lesson_id},
        )

    # 4. History graded by the old fuzzy evaluator.
    conn.execute(text("UPDATE exercise_answers SET graded_by = 'fuzzy'"))

    # 5. English-source items (never practised); their graphs cascade.
    deleted = conn.execute(text(
        "DELETE FROM lesson_items WHERE source_language <> 'es'"
    )).rowcount
    print(f"Deleted {deleted} English-source items.")

    # 6. Graph tables and language columns.
    for sql in (
        "DROP TABLE IF EXISTS translation_edges",
        "DROP TABLE IF EXISTS translation_nodes",
        "DROP TABLE IF EXISTS translation_graphs",
        "ALTER TABLE lesson_items DROP COLUMN IF EXISTS source_language",
        "ALTER TABLE lesson_items DROP COLUMN IF EXISTS target_language",
    ):
        conn.execute(text(sql))

    after = _counts(conn)
    print("After: ", after)

    for name in ("lessons", "exercise_answers", "lesson_notes"):
        if after[name] != before[name]:
            raise SystemExit(f"Aborting: {name} changed {before[name]} -> {after[name]}.")


if __name__ == "__main__":

    if "--i-have-a-backup" not in sys.argv:
        raise SystemExit("Take a pg_dump backup first, then pass --i-have-a-backup.")

    with engine.begin() as conn:
        migrate(conn)

    print("Migration committed.")
