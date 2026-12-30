from dataclasses import dataclass


@dataclass
class Vocabulary:
    source: str
    target: str


@dataclass
class Sentence:
    source: str
    target: str


@dataclass
class ParsedLesson:
    title: str
    vocabulary: list[Vocabulary]
    sentences: list[Sentence]
    constraints: str | None


SEPARATOR = " : "


def _clean(text: str) -> str:
    """Strip surrounding whitespace and a leading list dash from a pair side."""

    text = text.strip()

    if text.startswith("- "):
        text = text[2:].strip()

    return text


def parse_lesson(text: str) -> ParsedLesson:

    sections = {}

    current_section = None

    for raw_line in text.splitlines():

        line = raw_line.strip()

        if not line:
            continue

        if line.startswith("[") and line.endswith("]"):
            current_section = line[1:-1].upper()
            sections[current_section] = []
            continue

        if current_section:
            sections[current_section].append(line)

    # ---------------------------------------------------------
    # LESSON
    # ---------------------------------------------------------

    lesson_lines = sections.get("LESSON", [])

    title = (
        lesson_lines[0]
        if lesson_lines
        else "Untitled lesson"
    )

    # ---------------------------------------------------------
    # VOCABULARY
    # ---------------------------------------------------------

    vocabulary = []

    for line in sections.get("VOCABULARY", []):

        if SEPARATOR not in line:
            continue

        source, target = line.split(SEPARATOR, 1)

        vocabulary.append(
            Vocabulary(
                source=_clean(source),
                target=_clean(target),
            )
        )

    # ---------------------------------------------------------
    # SENTENCES
    # ---------------------------------------------------------

    sentences = []

    for line in sections.get("SENTENCES", []):

        if SEPARATOR not in line:
            continue

        source, target = line.split(SEPARATOR, 1)

        sentences.append(
            Sentence(
                source=_clean(source),
                target=_clean(target),
            )
        )

    # ---------------------------------------------------------
    # CONSTRAINTS
    # ---------------------------------------------------------

    constraints_lines = sections.get("CONSTRAINTS", [])

    constraints = (
        "\n".join(constraints_lines)
        if constraints_lines
        else None
    )

    return ParsedLesson(
        title=title,
        vocabulary=vocabulary,
        sentences=sentences,
        constraints=constraints,
    )