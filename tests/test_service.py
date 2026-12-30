from lessons.parser import parse_lesson
from lessons.service import build_lesson_items

LESSON = """[LESSON]
Test lesson

[VOCABULARY]
Tummy / Belly : Panza
Still : Todavía / Aún

[CONSTRAINTS]
Use much or many.

[SENTENCES]
I have a headache. / My head hurts. : Me duele la cabeza.
"""


def test_one_item_per_spanish_variant_with_all_english_variants():
    generated = build_lesson_items(parse_lesson(LESSON), LESSON)

    items = [(i.item_type, i.source_text, i.accepted_answers) for i in generated.items]

    assert items == [
        ("VOCABULARY", "Panza", ["Tummy", "Belly"]),
        ("VOCABULARY", "Todavía", ["Still"]),
        ("VOCABULARY", "Aún", ["Still"]),
        ("SENTENCE", "Me duele la cabeza.", ["I have a headache.", "My head hurts."]),
    ]
    assert [i.item_order for i in generated.items] == [0, 1, 2, 3]
    assert generated.constraints == "Use much or many."
