import logging
import os
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import ChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.util import Inches, Pt

logger = logging.getLogger(__name__)

TEMPLATE_PATH = Path(__file__).parent / "templates" / "default_template.pptx"
OUTPUT_DIR = Path(__file__).parent.parent.parent / "app" / "storage" / "output"

# Layout indices within the default (and most custom) theme
_LAYOUT = {
    "title_slide": "Title Slide",
    "bullet_content": "Title and Content",
    "chart": "Title Only",
    "image_text": "Two Content",
}


def _get_layout(prs: Presentation, name: str):
    for layout in prs.slide_layouts:
        if layout.name == name:
            return layout
    return prs.slide_layouts[0]


def _add_title_slide(prs: Presentation, slide_dict: dict) -> None:
    layout = _get_layout(prs, _LAYOUT["title_slide"])
    slide = prs.slides.add_slide(layout)
    slide.placeholders[0].text = slide_dict.get("slide_title", "")
    bullets = slide_dict.get("bullet_points", [])
    if bullets and len(slide.placeholders) > 1:
        try:
            slide.placeholders[1].text = bullets[0]
        except Exception:
            pass


def _add_bullet_slide(prs: Presentation, slide_dict: dict) -> None:
    layout = _get_layout(prs, _LAYOUT["bullet_content"])
    slide = prs.slides.add_slide(layout)
    slide.placeholders[0].text = slide_dict.get("slide_title", "")
    tf = slide.placeholders[1].text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    tf.clear()
    for i, point in enumerate(slide_dict.get("bullet_points", [])):
        if i == 0:
            tf.paragraphs[0].text = point
            tf.paragraphs[0].level = 0
        else:
            p = tf.add_paragraph()
            p.text = point
            p.level = 0


def _add_chart_slide(prs: Presentation, slide_dict: dict) -> None:
    layout = _get_layout(prs, _LAYOUT["chart"])
    slide = prs.slides.add_slide(layout)
    slide.placeholders[0].text = slide_dict.get("slide_title", "")

    chart_data_raw = slide_dict.get("chart_data")
    try:
        if not chart_data_raw or not isinstance(chart_data_raw, dict):
            raise ValueError("chart_data missing or not a dict")
        labels = chart_data_raw.get("labels", [])
        values = chart_data_raw.get("values", [])
        if not labels or not values or len(labels) != len(values):
            raise ValueError("chart_data must have equal-length 'labels' and 'values' lists")

        cd = ChartData()
        cd.categories = labels
        cd.add_series("Series 1", values)

        chart = slide.shapes.add_chart(
            XL_CHART_TYPE.COLUMN_CLUSTERED,
            Inches(1), Inches(1.5), Inches(8), Inches(5),
            cd,
        )
    except Exception as e:
        logger.warning(f"Chart insertion failed ({e}); falling back to bullet text.")
        from pptx.util import Inches as _Inches
        txBox = slide.shapes.add_textbox(_Inches(1), _Inches(1.5), _Inches(8), _Inches(5))
        tf = txBox.text_frame
        tf.word_wrap = True
        tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
        for i, point in enumerate(slide_dict.get("bullet_points", [])):
            if i == 0:
                tf.paragraphs[0].text = point
            else:
                p = tf.add_paragraph()
                p.text = point


def _add_image_text_slide(prs: Presentation, slide_dict: dict) -> None:
    layout = _get_layout(prs, _LAYOUT["image_text"])
    slide = prs.slides.add_slide(layout)
    slide.placeholders[0].text = slide_dict.get("slide_title", "")

    # idx=1 is left content, idx=2 is right content in Two Content layout
    bullets = slide_dict.get("bullet_points", [])
    try:
        tf = slide.placeholders[1].text_frame
        tf.word_wrap = True
        tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
        tf.clear()
        for i, point in enumerate(bullets):
            if i == 0:
                tf.paragraphs[0].text = point
                tf.paragraphs[0].level = 0
            else:
                p = tf.add_paragraph()
                p.text = point
                p.level = 0
    except Exception as e:
        logger.warning(f"Could not populate bullet placeholder on image_text slide: {e}")

    image_query = slide_dict.get("image_query", "")
    try:
        ph = slide.placeholders[2]
        ph.text = f"[Image placeholder: {image_query}]" if image_query else "[Image placeholder]"
    except Exception as e:
        logger.warning(f"Could not populate image placeholder on image_text slide: {e}")


_SLIDE_BUILDERS = {
    "title_slide": _add_title_slide,
    "bullet_content": _add_bullet_slide,
    "chart": _add_chart_slide,
    "image_text": _add_image_text_slide,
}


def build_ppt(slide_json: list, run_id: str, topic: str) -> str:
    # Step 1: create presentation
    if TEMPLATE_PATH.exists():
        prs = Presentation(str(TEMPLATE_PATH))
    else:
        prs = Presentation()

    # Step 2: add slides in order
    sorted_slides = sorted(slide_json, key=lambda s: s.get("slide_number", 0))
    for slide_dict in sorted_slides:
        slide_type = slide_dict.get("slide_type", "bullet_content")
        builder = _SLIDE_BUILDERS.get(slide_type, _add_bullet_slide)
        builder(prs, slide_dict)

    # Step 3: save
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    safe_topic = "".join(c if c.isalnum() or c in " _-" else "_" for c in topic)
    file_name = f"{run_id}.pptx"
    file_path = OUTPUT_DIR / file_name
    prs.save(str(file_path))
    logger.info(f"Presentation saved to {file_path}")
    return str(file_path)
