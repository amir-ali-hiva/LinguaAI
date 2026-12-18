"""Offline multimodal textbook extraction script (ADR-003).

Renders scanned/image-based PDF pages with PyMuPDF and extracts structured lesson JSON
via Gemini (`google-genai`) for human verification before loading into SQLite.
"""

import argparse
import json
import os
from pathlib import Path

import pymupdf
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field


class ExtractedVocab(BaseModel):
    en: str
    fa: str


class ExtractedLesson(BaseModel):
    lesson_code: str
    title: str
    objective: str
    vocabulary: list[ExtractedVocab] = Field(default_factory=list)
    grammar_rules: list[str] = Field(default_factory=list)
    sample_dialogues: list[str] = Field(default_factory=list)


def extract_pages(pdf_path: Path, start_page: int, end_page: int, model: str) -> ExtractedLesson:
    """Render PDF page range to PNG bytes and extract structured lesson data."""
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is required in backend/.env for live PDF extraction.")

    doc = pymupdf.open(str(pdf_path))
    parts: list[types.Part] = [
        types.Part.from_text(
            text=(
                "Extract the exact English lesson title, lesson objective, target vocabulary "
                "(with concise Persian translations), grammar rules, and sample dialogues from "
                "these textbook pages. Only include content actually shown on the pages."
            )
        )
    ]
    for page_num in range(start_page, min(end_page, len(doc)) + 1):
        png_bytes = doc[page_num - 1].get_pixmap(dpi=150).tobytes("png")
        parts.append(types.Part.from_bytes(data=png_bytes, mime_type="image/png"))

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=[types.Content(role="user", parts=parts)],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ExtractedLesson,
        ),
    )
    return ExtractedLesson.model_validate_json(response.text)


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract structured lesson JSON from textbook PDF pages.")
    parser.add_argument("--pdf", type=Path, default=Path(__file__).resolve().parents[2] / "SB_Evolve-1.pdf")
    parser.add_argument("--start-page", type=int, required=True)
    parser.add_argument("--end-page", type=int, required=True)
    parser.add_argument("--model", type=str, default="gemini-4-hydrogen")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    extracted = extract_pages(args.pdf, args.start_page, args.end_page, args.model)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(extracted.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved extracted lesson to {args.out}")


if __name__ == "__main__":
    main()
