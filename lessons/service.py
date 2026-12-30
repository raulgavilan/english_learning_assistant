from dataclasses import dataclass

from lessons.parser import ParsedLesson


@dataclass
class GeneratedItem:

    item_type: str

    # Spanish prompt.
    source_text: str

    # All accepted English answers, primary first.
    accepted_answers: list[str]

    item_order: int


@dataclass
class GeneratedLesson:

    title: str
    original_text: str
    constraints: str | None

    items: list[GeneratedItem]


def _split_variants(text: str) -> list[str]:
    return [part.strip() for part in text.split("/") if part.strip()]


def _build_items(
    english_text: str,
    spanish_text: str,
    item_type: str,
    item_order: int,
) -> tuple[list[GeneratedItem], int]:
    """
    One Spanish -> English item per Spanish '/' variant; each accepts
    every English '/' variant.
    """

    english_variants = _split_variants(english_text)

    items: list[GeneratedItem] = []

    for spanish in _split_variants(spanish_text):

        items.append(GeneratedItem(
            item_type=item_type,
            source_text=spanish,
            accepted_answers=list(english_variants),
            item_order=item_order,
        ))

        item_order += 1

    return items, item_order


def build_lesson_items(
    lesson: ParsedLesson,
    original_text: str,
) -> GeneratedLesson:

    items: list[GeneratedItem] = []

    item_order = 0

    # Lesson files are written "English : Spanish".
    for vocabulary in lesson.vocabulary:

        new_items, item_order = _build_items(
            english_text=vocabulary.source,
            spanish_text=vocabulary.target,
            item_type="VOCABULARY",
            item_order=item_order,
        )

        items.extend(new_items)

    for sentence in lesson.sentences:

        new_items, item_order = _build_items(
            english_text=sentence.source,
            spanish_text=sentence.target,
            item_type="SENTENCE",
            item_order=item_order,
        )

        items.extend(new_items)

    return GeneratedLesson(
        title=lesson.title,
        original_text=original_text,
        constraints=lesson.constraints,
        items=items,
    )
