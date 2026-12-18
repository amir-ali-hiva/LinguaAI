"""Idempotent loader seeding the verified Structured Curriculum Tree into SQLite."""

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CurriculumBook, CurriculumLesson, CurriculumUnit

DEFAULT_CURRICULUM_PATH = Path(__file__).resolve().parents[2] / "data" / "evolve1_units_1_2.json"


def seed_curriculum(db: Session, json_path: Path = DEFAULT_CURRICULUM_PATH) -> CurriculumBook:
    """Insert or update the MVP curriculum tree idempotently."""
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    book_data = payload["book"]

    book = db.scalar(select(CurriculumBook).where(CurriculumBook.slug == book_data["slug"]))
    if book is None:
        book = CurriculumBook(**book_data)
        db.add(book)
        db.flush()

    lesson_by_code: dict[str, CurriculumLesson] = {
        lesson.lesson_code: lesson
        for lesson in db.scalars(select(CurriculumLesson)).all()
    }

    for unit_data in payload["units"]:
        unit = db.scalar(
            select(CurriculumUnit).where(
                CurriculumUnit.book_id == book.id,
                CurriculumUnit.unit_number == unit_data["unit_number"],
            )
        )
        if unit is None:
            unit = CurriculumUnit(
                book_id=book.id,
                unit_number=unit_data["unit_number"],
                title=unit_data["title"],
                objectives=unit_data.get("objectives", []),
            )
            db.add(unit)
            db.flush()

        for l_data in unit_data["lessons"]:
            lesson = lesson_by_code.get(l_data["lesson_code"])
            prereq_code = l_data.get("prerequisite_lesson_code")
            prereq_id = lesson_by_code[prereq_code].id if prereq_code and prereq_code in lesson_by_code else None

            if lesson is None:
                lesson = CurriculumLesson(
                    unit_id=unit.id,
                    lesson_code=l_data["lesson_code"],
                    order_index=l_data["order_index"],
                    title=l_data["title"],
                    objective=l_data["objective"],
                    prerequisite_lesson_id=prereq_id,
                    lesson_slice=l_data["lesson_slice"],
                    cold_recall_items=l_data["cold_recall_items"],
                )
                db.add(lesson)
                db.flush()
                lesson_by_code[lesson.lesson_code] = lesson
            else:
                lesson.title = l_data["title"]
                lesson.objective = l_data["objective"]
                lesson.prerequisite_lesson_id = prereq_id
                lesson.lesson_slice = l_data["lesson_slice"]
                lesson.cold_recall_items = l_data["cold_recall_items"]

    db.commit()
    return book
