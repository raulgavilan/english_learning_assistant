
import json
from datetime import datetime

import pandas as pd
import streamlit as st

from database.connection import SessionLocal, engine
from lessons.parser import parse_lesson
from lessons.service import build_lesson_items
from lessons.repository import (
    get_all_lessons,
    save_lesson,
    delete_lesson,
    get_lesson_exercise_items,
    add_accepted_answer,
    get_lesson_note,
    save_lesson_note,
)
from admin.repository import admin_insert, admin_update, admin_delete
from sqlalchemy import select, text

from ai.grader import GradeRequest, GradingError, grade_answers

from exercises.selection import order_for_practice

from exercises.repository import (
    create_exercise_session,
    record_exercise_answer,
    get_item_scores,
    get_item_progress,
    get_lesson_average_scores,
    get_lesson_sessions,
)

from database.models import Base, Lesson, LessonItem


@st.cache_resource
def ensure_schema():
    # No migration tool in this project - create any missing
    # tables (e.g. exercise_sessions/exercise_answers) once per
    # server process. No-op against tables that already exist.
    Base.metadata.create_all(bind=engine)

    # Idempotent column patches for existing databases created before
    # these columns existed (scripts/migrate_es_en.py does the data
    # migration for databases that still have translation graphs).
    with engine.begin() as conn:
        for statement in (
            "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS "
            "exercises_per_session INTEGER NOT NULL DEFAULT 5",
            "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS constraints TEXT",
            "ALTER TABLE lesson_items ADD COLUMN IF NOT EXISTS "
            "accepted_answers JSONB NOT NULL DEFAULT '[]'::jsonb",
            "ALTER TABLE exercise_answers ADD COLUMN IF NOT EXISTS feedback TEXT",
            "ALTER TABLE exercise_answers ADD COLUMN IF NOT EXISTS corrected_answer TEXT",
            "ALTER TABLE exercise_answers ADD COLUMN IF NOT EXISTS "
            "graded_by VARCHAR(20) NOT NULL DEFAULT 'llm'",
        ):
            conn.execute(text(statement))

    return True


ensure_schema()



# Page configurations

st.set_page_config(
    page_title="English Learning",
    layout="wide",
)

st.markdown(
    """
    <style>
        .block-container {
            padding-top: 2rem;
            padding-bottom: 2rem;
        }

        .st-emotion-cache-4cktc5 h1 {
            font-size: 2.75rem;
            font-weight: 700;
            /* padding: 1.25rem 0px 1rem; */
        }

        .st-emotion-cache-4cktc5 h2 {
            font-size: 2.25rem;
            font-weight: 600;
            /* padding: 1rem 0px; */    
        }

    </style>
    """,
    unsafe_allow_html=True,
)


if "uploader_version" not in st.session_state:
    st.session_state.uploader_version = 0


STATUS_ICONS = {
    "correct": "✅",
    "almost_correct": "🟡",
    "incorrect": "❌",
}


def _save_notes(lesson_id, notes_key):

    with SessionLocal() as session:
        save_lesson_note(session, lesson_id, st.session_state[notes_key])
        session.commit()

    st.session_state[f"{notes_key}_saved_at"] = datetime.now().strftime("%H:%M")


def _render_notes_readonly(lesson_id):

    with SessionLocal() as session:
        content = get_lesson_note(session, lesson_id)

    st.subheader("My notes")

    with st.container(border=True, height=400):

        if content.strip():
            st.markdown(content)
        else:
            st.caption("No notes yet — add them after checking your answers.")


def _render_notes_editor(lesson_id, state_prefix):
    """
    Editable notepad shown on the review screen. Saves on blur
    (on_change) as well as via the button, so leaving the screen
    without pressing Save doesn't lose edits.
    """

    notes_key = f"{state_prefix}_notes_{lesson_id}"

    # Widget state is dropped whenever the editor isn't rendered,
    # so this re-seeds from the DB each time the review screen
    # appears (keeping the Vocabulary/Sentences tabs in sync).
    if notes_key not in st.session_state:
        with SessionLocal() as session:
            st.session_state[notes_key] = get_lesson_note(session, lesson_id)

    st.subheader("My notes")

    st.text_area(
        "My notes",
        key=notes_key,
        height=400,
        label_visibility="collapsed",
        placeholder="Write down your mistakes and the rules behind them...",
        on_change=_save_notes,
        args=(lesson_id, notes_key),
    )

    save_col, status_col = st.columns([1, 2], vertical_alignment="center")

    with save_col:
        st.button(
            "Save notes",
            key=f"{notes_key}_save",
            on_click=_save_notes,
            args=(lesson_id, notes_key),
        )

    with status_col:
        saved_at = st.session_state.get(f"{notes_key}_saved_at")
        if saved_at:
            st.caption(f"Saved {saved_at}")


def _render_progress(lesson_id, item_type):
    """
    Graded vs not-graded report for one item type of a lesson.
    "Graded" means the item has at least one recorded answer.
    """

    with SessionLocal() as session:

        items = get_lesson_exercise_items(session, lesson_id, item_type)

        progress = get_item_progress(session, lesson_id, item_type)

        rows = [
            {
                "order": item.item_order,
                "Spanish": item.source_text,
                "English": (item.accepted_answers or [item.target_text])[0],
                "Score": progress[item.id].score if item.id in progress else None,
                "Attempts": progress[item.id].attempts if item.id in progress else 0,
                "Last practised": (
                    progress[item.id].last_practised if item.id in progress else None
                ),
            }
            for item in items
        ]

    if not rows:
        st.info("This lesson has no items of this type.")
        return

    graded = [row for row in rows if row["Attempts"]]

    pct_graded = len(graded) / len(rows)

    avg_score = (
        sum(row["Score"] for row in graded) / len(graded)
        if graded
        else None
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Items", len(rows))
    col2.metric("Graded", len(graded))
    col3.metric("Not graded", len(rows) - len(graded))
    col4.metric(
        "Avg score",
        f"{avg_score:.0%}" if avg_score is not None else "—",
    )

    st.progress(pct_graded, text=f"{pct_graded:.0%} graded")

    show = st.segmented_control(
        "Show",
        ["All", "Not graded", "Graded"],
        default="All",
        key=f"progress_filter_{item_type}",
    )

    if show == "Not graded":
        rows = [row for row in rows if not row["Attempts"]]
    elif show == "Graded":
        rows = [row for row in rows if row["Attempts"]]

    # Same priority as practice: not graded first, then lowest score.
    rows.sort(key=lambda row: (
        row["Attempts"] > 0,
        row["Score"] if row["Score"] is not None else 0.0,
        row["order"],
    ))

    st.dataframe(
        pd.DataFrame(rows).drop(columns="order") if rows else pd.DataFrame(),
        hide_index=True,
        width="stretch",
        column_config={
            "Score": st.column_config.ProgressColumn(
                "Score",
                min_value=0.0,
                max_value=1.0,
                format="percent",
            ),
            "Last practised": st.column_config.DatetimeColumn(
                "Last practised",
                format="YYYY-MM-DD HH:mm",
            ),
        },
    )


def _render_practice_batch(selected_lesson, item_type, exercise_type, state_prefix):
    """
    Render a fixed-size batch of Spanish -> English exercises for a
    lesson, graded all at once by the LLM via a single form (Enter
    submits it). Items never attempted come first, then the lowest
    scores (weighted average of the last attempts), random tie-break.
    """

    batch_key = f"{state_prefix}_batch"
    version_key = f"{state_prefix}_batch_version"
    graded_key = f"{state_prefix}_batch_graded"

    for key, default in (
        (batch_key, None),
        (version_key, 0),
        (graded_key, None),
    ):
        if key not in st.session_state:
            st.session_state[key] = default

    # Sample a fresh batch when there isn't one yet.
    if st.session_state[batch_key] is None:

        with SessionLocal() as session:

            items = get_lesson_exercise_items(
                session,
                selected_lesson.id,
                item_type,
            )

            scores = get_item_scores(session, selected_lesson.id, item_type)

            items_by_id = {item.id: item for item in items}

            ordered_ids = order_for_practice(list(items_by_id), scores)

            batch = [
                {
                    "item_id": item_id,
                    "question": items_by_id[item_id].source_text,
                    "expected_answers": list(items_by_id[item_id].accepted_answers),
                }
                for item_id in ordered_ids[:selected_lesson.exercises_per_session]
            ]

        st.session_state[batch_key] = batch
        st.session_state[graded_key] = None
        st.session_state[version_key] += 1

    batch = st.session_state[batch_key]

    if not batch:

        st.info(f"This lesson has no {exercise_type} items.")

        return

    exercises_col, notes_col = st.columns([3, 2])

    if st.session_state[graded_key] is None:

        with notes_col:
            _render_notes_readonly(selected_lesson.id)

        version = st.session_state[version_key]

        with exercises_col.form(key=f"{state_prefix}_form_{version}"):

            given_answers = []

            for idx, exercise in enumerate(batch):

                q_col, a_col = st.columns([2, 3])

                with q_col:
                    st.markdown(f"**{exercise['question']}**")

                with a_col:
                    given_answers.append(
                        st.text_input(
                            "Your answer",
                            key=f"{state_prefix}_answer_{version}_{idx}",
                            label_visibility="collapsed",
                        )
                    )

            submitted = st.form_submit_button("Check", type="primary")

        if submitted:

            requests = [
                GradeRequest(
                    item_type=item_type,
                    prompt=exercise["question"],
                    accepted_answers=exercise["expected_answers"],
                    answer=given,
                )
                for exercise, given in zip(batch, given_answers, strict=True)
            ]

            try:
                with exercises_col, st.spinner("Grading your answers..."):
                    grades = grade_answers(selected_lesson.constraints, requests)
            except GradingError as exc:
                # Nothing is recorded; the form keeps the typed answers
                # (same version key), so the student can press Check again.
                exercises_col.error(f"Your answers couldn't be graded. Try again. ({exc})")
                return

            with SessionLocal() as session:

                exercise_session = create_exercise_session(
                    session,
                    lesson_id=selected_lesson.id,
                    exercise_type=exercise_type,
                )

                results = []

                for exercise, given, grade in zip(batch, given_answers, grades, strict=True):

                    record_exercise_answer(
                        session,
                        exercise_session_id=exercise_session.id,
                        lesson_item_id=exercise["item_id"],
                        question=exercise["question"],
                        given_answer=given,
                        expected_answers=exercise["expected_answers"],
                        result=grade,
                    )

                    # A correct answer the lesson didn't list becomes an
                    # accepted alternative.
                    if grade.status == "correct":
                        add_accepted_answer(session, exercise["item_id"], given)

                    results.append({
                        "question": exercise["question"],
                        "given_answer": given,
                        "expected_answers": exercise["expected_answers"],
                        "status": grade.status,
                        "score": grade.score,
                        "corrected_answer": grade.corrected_answer,
                        "feedback": grade.feedback,
                    })

                session.commit()

            st.session_state[graded_key] = results

            st.rerun()

    else:

        with notes_col:
            _render_notes_editor(selected_lesson.id, state_prefix)

        with exercises_col:

            results = st.session_state[graded_key]

            avg_score = sum(r["score"] for r in results) / len(results)

            st.metric("Session grade", f"{avg_score:.0%}")

            for r in results:

                with st.container(border=True):

                    icon = STATUS_ICONS.get(r["status"], "")

                    st.write(f"Q: {r['question']}")

                    st.write(
                        f"Your answer: {r['given_answer'] or '—'} — "
                        f"{icon} {r['status'].replace('_', ' ')} ({r['score']:.0%})"
                    )

                    if r["status"] != "correct" and r["corrected_answer"]:
                        st.write(f"Correct: **{r['corrected_answer']}**")

                    if r["feedback"]:
                        st.info(r["feedback"])

                    if r["expected_answers"]:
                        st.caption("Accepted: " + " / ".join(r["expected_answers"]))

            if st.button("Practice again", key=f"{state_prefix}_new_session"):

                st.session_state[batch_key] = None
                st.session_state[graded_key] = None

                st.rerun()


# =========================================================
# Saved lessons / Selected lesson
#
# Only one of these is shown at a time: the list of saved
# lessons, or the currently selected lesson's detail view.
# =========================================================

selected_lesson_id = st.session_state.get("selected_lesson_id")
manage_lesson_id = st.session_state.get("manage_lesson_id")

if manage_lesson_id:

    with SessionLocal() as session:
        manage_lesson = session.get(Lesson, manage_lesson_id)

    if not manage_lesson:

        # Stale/deleted selection - fall back to the list.
        st.session_state["manage_lesson_id"] = None

        st.rerun()

    else:

        if st.button("← Back to lessons", key="manage_back"):

            st.session_state["manage_lesson_id"] = None

            st.rerun()

        st.header(f"Manage: {manage_lesson.title}")

        def _json_to_text(value):
            return json.dumps(value, indent=2) if value is not None else ""

        def _text_to_json(value, empty=None):
            value = (value or "").strip()
            if not value:
                return {} if empty is None else empty
            return json.loads(value)

        def _render_crud_grid(
            model,
            filter_clause,
            columns,
            editor_key,
            num_rows="dynamic",
            lock_field=None,
            lock_value=None,
        ):
            """
            columns: list of (field_name, column_config, is_json) tuples.
            """

            with SessionLocal() as session:
                rows = session.scalars(select(model).where(filter_clause)).all()

                records = []
                for row in rows:
                    record = {"id": row.id}
                    for field, _cfg, is_json in columns:
                        value = getattr(row, field)
                        record[field] = _json_to_text(value) if is_json else value
                    records.append(record)

            original_df = pd.DataFrame(
                records, columns=["id"] + [c[0] for c in columns]
            )

            column_config = {
                "id": st.column_config.NumberColumn("id", disabled=True)
            }
            for field, cfg, _is_json in columns:
                column_config[field] = cfg

            edited_df = st.data_editor(
                original_df,
                num_rows=num_rows,
                key=editor_key,
                column_config=column_config,
                use_container_width=True,
            )

            if st.button("Save changes", key=f"{editor_key}_save"):

                errors = []
                original_ids = {
                    row["id"] for row in original_df.to_dict("records")
                    if pd.notna(row["id"])
                }
                edited_ids = set()

                with SessionLocal() as session:

                    for _, row in edited_df.iterrows():

                        row = row.to_dict()
                        raw_id = row.pop("id")

                        parsed = {}
                        row_failed = False

                        for field, _cfg, is_json in columns:
                            value = row[field]
                            if is_json:
                                try:
                                    parsed[field] = _text_to_json(
                                        value,
                                        empty=[] if field == "accepted_answers" else None,
                                    )
                                except json.JSONDecodeError as exc:
                                    errors.append(
                                        f"Row id={raw_id}: invalid JSON in "
                                        f"'{field}': {exc}"
                                    )
                                    row_failed = True
                            else:
                                parsed[field] = value

                        if row_failed:
                            continue

                        if pd.isna(raw_id):
                            if lock_field:
                                parsed[lock_field] = lock_value
                            admin_insert(session, model, **parsed)
                        else:
                            edited_ids.add(int(raw_id))
                            admin_update(session, model, int(raw_id), **parsed)

                    deleted_ids = original_ids - edited_ids

                    for del_id in deleted_ids:
                        admin_delete(session, model, int(del_id))

                    if errors:
                        session.rollback()
                    else:
                        session.commit()

                if errors:
                    for err in errors:
                        st.error(err)
                else:
                    st.success("Saved.")
                    st.rerun()

        manage_tab1, manage_tab2 = st.tabs(
            ["Lesson", "Items"]
        )

        with manage_tab1:

            _render_crud_grid(
                Lesson,
                Lesson.id == manage_lesson_id,
                [
                    ("title", st.column_config.TextColumn("title"), False),
                    (
                        "original_text",
                        st.column_config.TextColumn("original_text", width="large"),
                        False,
                    ),
                    (
                        "exercises_per_session",
                        st.column_config.NumberColumn(
                            "exercises_per_session",
                            min_value=1,
                            step=1,
                            required=True,
                        ),
                        False,
                    ),
                ],
                editor_key="manage_lesson_grid",
                num_rows="fixed",
            )

            st.divider()

            manage_confirm_delete_lesson = "manage_confirm_delete_lesson"

            if st.session_state.get(manage_confirm_delete_lesson):

                st.warning(
                    f"Delete '{manage_lesson.title}'? This cannot be undone."
                )

                del_yes_col, del_cancel_col = st.columns([1, 1])

                with del_yes_col:
                    if st.button(
                        "Yes, delete lesson", key="manage_delete_yes", type="primary"
                    ):
                        with SessionLocal() as session:
                            delete_lesson(session, manage_lesson_id)
                            session.commit()

                        st.session_state.pop(manage_confirm_delete_lesson, None)
                        st.session_state["manage_lesson_id"] = None
                        st.rerun()

                with del_cancel_col:
                    if st.button("Cancel", key="manage_delete_cancel"):
                        st.session_state.pop(manage_confirm_delete_lesson, None)
                        st.rerun()

            else:
                if st.button("Delete this lesson", key="manage_delete_lesson"):
                    st.session_state[manage_confirm_delete_lesson] = True
                    st.rerun()

        with manage_tab2:

            _render_crud_grid(
                LessonItem,
                LessonItem.lesson_id == manage_lesson_id,
                [
                    (
                        "item_type",
                        st.column_config.SelectboxColumn(
                            "item_type", options=["VOCABULARY", "SENTENCE"]
                        ),
                        False,
                    ),
                    (
                        "source_text",
                        st.column_config.TextColumn("source_text (Spanish)", width="large"),
                        False,
                    ),
                    (
                        "target_text",
                        st.column_config.TextColumn("target_text (English)", width="large"),
                        False,
                    ),
                    (
                        "accepted_answers",
                        st.column_config.TextColumn("accepted_answers (JSON list)", width="large"),
                        True,
                    ),
                    ("item_order", st.column_config.NumberColumn("item_order"), False),
                    (
                        "item_metadata",
                        st.column_config.TextColumn("item_metadata (JSON)", width="large"),
                        True,
                    ),
                ],
                editor_key="manage_items_grid",
                lock_field="lesson_id",
                lock_value=manage_lesson_id,
            )

elif not selected_lesson_id:

    # =========================================================
    # NavBar: app title (left) + Upload popover (right)
    # =========================================================


    nav_left, nav_right = st.columns([6, 1], vertical_alignment="center")

    with nav_left:
        st.title("English Learning Assistant")

    with nav_right:
        with st.popover("⬆ Upload", use_container_width=True):

            st.subheader("Upload Lesson")

            uploaded_file = st.file_uploader(
                "Select a lesson",
                type=["txt"],
                key=f"lesson_uploader_{st.session_state.uploader_version}",
            )

            if uploaded_file:

                text = uploaded_file.read().decode(
                    "utf-8"
                )

                st.subheader("Lesson preview")

                st.text_area(
                    "Content",
                    text,
                    height=300,
                )

                process_col, cancel_col = st.columns([1, 1])

                with process_col:
                    process_clicked = st.button(
                        "Process lesson",
                        type="primary",
                        use_container_width=True,
                    )

                with cancel_col:
                    cancel_clicked = st.button(
                        "Cancel",
                        use_container_width=True,
                    )

                if cancel_clicked:

                    st.session_state.uploader_version += 1

                    st.rerun()

                if process_clicked:

                    try:

                        # -------------------------------------------------
                        # 1. Parse lesson
                        # -------------------------------------------------

                        with st.spinner(
                            "Parsing lesson..."
                        ):

                            lesson = parse_lesson(text)

                        # -------------------------------------------------
                        # 2. Build the Spanish -> English items
                        # -------------------------------------------------

                        generated_lesson = build_lesson_items(
                            lesson=lesson,
                            original_text=text,
                        )

                        # -------------------------------------------------
                        # 3. Save everything in one transaction
                        # -------------------------------------------------

                        with st.spinner(
                            "Saving lesson..."
                        ):

                            with SessionLocal() as session:

                                try:

                                    saved_lesson = save_lesson(
                                        session=session,
                                        generated_lesson=(
                                            generated_lesson
                                        ),
                                    )

                                    session.commit()

                                    lesson_id = saved_lesson.id

                                except Exception:

                                    session.rollback()

                                    raise

                        st.success(
                            f"Lesson '{lesson.title}' "
                            "saved successfully."
                        )

                        st.info(
                            f"Lesson ID: {lesson_id}"
                        )

                        # Drop the uploaded file (fresh uploader key) and
                        # rerun so the newly saved lesson appears immediately.
                        st.session_state.uploader_version += 1

                        st.rerun()

                    except Exception as exc:

                        st.error(
                            "The lesson could not be processed."
                        )

                        st.exception(exc)

    # st.divider()

    st.subheader("Saved Lessons")

    with SessionLocal() as session:

        lessons = get_all_lessons(session)

        lesson_averages = get_lesson_average_scores(
            session,
            [lesson.id for lesson in lessons],
        )

    if not lessons:

        st.info(
            "No lessons have been saved yet."
        )

    else:

        for lesson in lessons:

            with st.container(border=True):

                averages = lesson_averages.get(
                    lesson.id,
                    {"vocabulary": None, "sentence": None},
                )

                vocab_avg = averages["vocabulary"]
                sentence_avg = averages["sentence"]

                vocab_avg_text = (
                    f"{vocab_avg:.0%}" if vocab_avg is not None else "—"
                )
                sentence_avg_text = (
                    f"{sentence_avg:.0%}" if sentence_avg is not None else "—"
                )

                confirm_delete_key = f"confirm_delete_{lesson.id}"

                if st.session_state.get(confirm_delete_key):

                    # -----------------------------------------
                    # Delete confirmation
                    # -----------------------------------------

                    warn_col, yes_col, cancel_col = st.columns(
                        [4, 1, 1],
                        vertical_alignment="center",
                    )

                    with warn_col:
                        st.warning(
                            f"Delete '{lesson.title}'? "
                            "This cannot be undone."
                        )

                    with yes_col:

                        if st.button(
                            "Yes, delete",
                            key=f"confirm_delete_yes_{lesson.id}",
                            type="primary",
                        ):

                            with SessionLocal() as session:

                                delete_lesson(session, lesson.id)

                                session.commit()

                            st.session_state.pop(confirm_delete_key, None)

                            st.rerun()

                    with cancel_col:

                        if st.button(
                            "Cancel",
                            key=f"confirm_delete_cancel_{lesson.id}",
                        ):

                            st.session_state.pop(confirm_delete_key, None)

                            st.rerun()

                else:

                    title_col, vocab_col, sentence_col, open_col, manage_col, delete_col = (
                        st.columns(
                            [3, 1.3, 1.3, 1, 1, 1],
                            vertical_alignment="center",
                        )
                    )

                    with title_col:
                        st.markdown(f"**{lesson.title}**")

                    with vocab_col:
                        st.caption(f"Vocabulary: {vocab_avg_text}")

                    with sentence_col:
                        st.caption(f"Sentences: {sentence_avg_text}")

                    with open_col:

                        if st.button("Open", key=f"open_lesson_{lesson.id}"):

                            # Starting a (possibly different) lesson
                            # should not resume a previous lesson's
                            # exercise progress.
                            for key in (
                                "vocab_batch",
                                "vocab_batch_graded",
                                "vocab_batch_version",
                                "sentence_batch",
                                "sentence_batch_graded",
                                "sentence_batch_version",
                            ):
                                st.session_state.pop(key, None)

                            # Drop any pending upload/preview too.
                            st.session_state.uploader_version += 1

                            st.session_state["selected_lesson_id"] = lesson.id

                            st.rerun()

                    with manage_col:

                        if st.button("⚙", key=f"manage_lesson_{lesson.id}"):

                            st.session_state["manage_lesson_id"] = lesson.id

                            st.rerun()

                    with delete_col:

                        if st.button("🗑", key=f"delete_lesson_{lesson.id}"):

                            st.session_state[confirm_delete_key] = True

                            st.rerun()

else:

    with SessionLocal() as session:

        selected_lesson = session.get(
            Lesson,
            selected_lesson_id,
        )

    if not selected_lesson:

        # Stale/deleted selection - fall back to the list.
        st.session_state["selected_lesson_id"] = None

        st.rerun()

    else:

        exercise_left, exercise_right = st.columns([2, 5], vertical_alignment="center")

        with exercise_left:

            if st.button("← Back to lessons"):

                # Drop any pending upload/preview too.
                st.session_state.uploader_version += 1

                st.session_state["selected_lesson_id"] = None

                st.rerun()

        with exercise_right:        

            st.header(
                selected_lesson.title
            )

        tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs(
            [
                "Lesson",
                "Vocabulary",
                "Sentences",
                "Questions",
                "Pronunciation",
                "History",
                "Progress",
            ], on_change="rerun"
        )

        with tab1:
            st.text_area(
                "Original lesson",
                selected_lesson.original_text,
                height=400,
                disabled=True,
            )

        with tab2:

            if tab2.open:

                st.subheader("Vocabulary Exercises")

                _render_practice_batch(
                    selected_lesson,
                    "VOCABULARY",
                    "vocabulary",
                    "vocab",
                )

        with tab3:

            if tab3.open:

                st.subheader("Sentence Exercises")

                _render_practice_batch(
                    selected_lesson,
                    "SENTENCE",
                    "sentence",
                    "sentence",
                )

        with tab6:

            if tab6.open:

                st.subheader("Practice History")

                with SessionLocal() as session:

                    history_sessions = get_lesson_sessions(
                        session,
                        selected_lesson_id,
                    )

                    if not history_sessions:

                        st.info("No practice sessions yet.")

                    else:

                        for history_session in history_sessions:

                            scores = [
                                answer.score
                                for answer in history_session.answers
                            ]

                            avg_score = (
                                sum(scores) / len(scores)
                                if scores
                                else 0.0
                            )

                            with st.container(border=True):

                                st.write(
                                    f"**{history_session.exercise_type.title()}** · "
                                    f"{history_session.created_at:%Y-%m-%d %H:%M} · "
                                    f"Avg: {avg_score:.0%}"
                                )

                                with st.expander(
                                    f"{len(history_session.answers)} answers"
                                ):

                                    for answer in history_session.answers:

                                        st.write(f"Q: {answer.question}")

                                        st.write(
                                            f"Your answer: {answer.given_answer} "
                                            f"— {answer.status} ({answer.score:.0%})"
                                        )

                                        if answer.corrected_answer and answer.status != "correct":

                                            st.write(f"Correct: {answer.corrected_answer}")

                                        if answer.feedback:

                                            st.caption(answer.feedback)

                                        elif answer.matched_answer:

                                            st.caption(
                                                f"Matched: {answer.matched_answer}"
                                            )

                                        st.divider()

        with tab7:

            if tab7.open:

                st.subheader("Progress")

                vocab_tab, sentence_tab = st.tabs(["Vocabulary", "Sentences"])

                with vocab_tab:
                    _render_progress(selected_lesson_id, "VOCABULARY")

                with sentence_tab:
                    _render_progress(selected_lesson_id, "SENTENCE")
