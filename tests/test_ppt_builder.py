import os
import shutil
from pathlib import Path
from unittest.mock import patch
import pytest

from app.generation.ppt_builder import build_ppt


SLIDE_JSON_ALL_TYPES = [
    {
        "slide_number": 1,
        "slide_title": "Welcome to AI",
        "slide_type": "title_slide",
        "bullet_points": ["A brief introduction"],
    },
    {
        "slide_number": 2,
        "slide_title": "Key Points",
        "slide_type": "bullet_content",
        "bullet_points": ["Point one", "Point two", "Point three"],
    },
    {
        "slide_number": 3,
        "slide_title": "Adoption Over Time",
        "slide_type": "chart",
        "bullet_points": ["Fallback bullet"],
        "chart_data": {
            "labels": ["2021", "2022", "2023"],
            "values": [10, 40, 90],
        },
    },
    {
        "slide_number": 4,
        "slide_title": "Visual Context",
        "slide_type": "image_text",
        "bullet_points": ["Context note one", "Context note two"],
        "image_query": "futuristic AI robot",
    },
]

RUN_ID = "test-run-abc123"
TOPIC = "Artificial Intelligence"


@pytest.fixture(autouse=True)
def redirect_output(tmp_path, monkeypatch):
    """Redirect OUTPUT_DIR to tmp_path so tests don't write to app/storage/output."""
    monkeypatch.setattr("app.generation.ppt_builder.OUTPUT_DIR", tmp_path)
    yield tmp_path


def test_build_ppt_all_slide_types_creates_file(redirect_output):
    file_path = build_ppt(slide_json=SLIDE_JSON_ALL_TYPES, run_id=RUN_ID, topic=TOPIC)

    assert Path(file_path).exists(), "Output .pptx file should exist"
    assert file_path.endswith(".pptx")


def test_build_ppt_file_path_matches_run_id(redirect_output):
    file_path = build_ppt(slide_json=SLIDE_JSON_ALL_TYPES, run_id=RUN_ID, topic=TOPIC)

    assert RUN_ID in file_path
    assert file_path.endswith(f"{RUN_ID}.pptx")


def test_chart_slide_with_malformed_chart_data_falls_back(redirect_output):
    slides = [
        {
            "slide_number": 1,
            "slide_title": "Bad Chart",
            "slide_type": "chart",
            "bullet_points": ["Fallback point A", "Fallback point B"],
            "chart_data": {"labels": ["only labels"], "values": []},  # mismatched lengths
        }
    ]
    # Should not raise; fallback to bullet text
    file_path = build_ppt(slide_json=slides, run_id="run-bad-chart", topic="Test")

    assert Path(file_path).exists()


def test_chart_slide_with_missing_chart_data_falls_back(redirect_output):
    slides = [
        {
            "slide_number": 1,
            "slide_title": "No Chart Data",
            "slide_type": "chart",
            "bullet_points": ["Only text here"],
            # chart_data intentionally absent
        }
    ]
    file_path = build_ppt(slide_json=slides, run_id="run-no-chart", topic="Test")

    assert Path(file_path).exists()


def test_build_ppt_slides_sorted_by_slide_number(redirect_output):
    reversed_slides = list(reversed(SLIDE_JSON_ALL_TYPES))
    file_path = build_ppt(slide_json=reversed_slides, run_id="run-sorted", topic=TOPIC)

    from pptx import Presentation
    prs = Presentation(file_path)
    # First slide title should be "Welcome to AI" regardless of input order
    first_title = prs.slides[0].placeholders[0].text
    assert first_title == "Welcome to AI"
