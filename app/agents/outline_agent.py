import json
import logging
from sqlalchemy.orm import Session
from app.claude_client.client import call_llm, extract_text_from_response
from app.claude_client.prompts import OUTLINE_AGENT_SYSTEM_PROMPT
from app.db.crud import save_outline, log_agent_trace
from app.utils.json_validator import validate_outline_json

logger = logging.getLogger(__name__)


def _build_user_message(topic: str, num_slides: int, style_preference: str, research_results: list[dict]) -> str:
    lines = [
        f"Topic: {topic}",
        f"Number of slides: {num_slides}",
        f"Style preference: {style_preference}",
        "",
        "Research findings:",
    ]
    for item in research_results:
        lines.append(f"\nSubtopic: {item['subtopic']}")
        for fact in item.get("facts", []):
            lines.append(f"  - {fact}")
        sources = item.get("sources", [])
        if sources:
            lines.append(f"  Sources: {', '.join(sources)}")

    lines += [
        "",
        "Return only a valid JSON array of slide objects. Each slide must have:",
        "  slide_number (integer), slide_title (string), slide_type (one of: title_slide, bullet_content, chart, image_text),",
        "  bullet_points (list of strings).",
        "Optional fields: chart_data, image_query.",
        "No markdown, no explanation — just the JSON array.",
    ]
    return "\n".join(lines)


def _parse_outline(raw: str) -> list:
    # Strip markdown code fences if present
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        text = text.rsplit("```", 1)[0]
    return json.loads(text)


def run_outline_agent(
    topic: str,
    num_slides: int,
    style_preference: str,
    research_results: list[dict],
    run_id: str,
    db: Session,
) -> list[dict]:
    user_message = _build_user_message(topic, num_slides, style_preference, research_results)

    # Step 1 & 2: first attempt
    slides = None
    validation_errors = []

    def attempt(message: str):
        response = call_llm(
            system_prompt=OUTLINE_AGENT_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": message}],
            reasoning_enabled=False,
        )
        raw = extract_text_from_response(response)
        try:
            parsed = _parse_outline(raw)
        except json.JSONDecodeError as e:
            return None, [f"Response was not valid JSON: {e}"]
        is_valid, errors = validate_outline_json(parsed)
        if is_valid:
            return parsed, []
        return None, errors

    slides, validation_errors = attempt(user_message)

    if slides is None:
        # Retry once with errors appended
        error_detail = "\n".join(f"  - {e}" for e in validation_errors)
        retry_message = (
            user_message
            + f"\n\nYour previous response failed validation with these errors:\n{error_detail}\n"
            "Please fix all errors and return corrected JSON only."
        )
        logger.warning(f"Outline validation failed on first attempt for run {run_id}; retrying.")
        slides, validation_errors = attempt(retry_message)

    if slides is None:
        raise RuntimeError(
            f"Outline agent failed validation after retry for run {run_id}. "
            f"Errors: {validation_errors}"
        )

    # Step 3: persist outline
    save_outline(db=db, run_id=run_id, slide_json=slides)

    # Step 4: log trace
    log_agent_trace(
        db=db,
        run_id=run_id,
        agent_name="outline_agent",
        step_index=2,
        input_summary=f"{topic} | {num_slides} slides",
        output_summary=f"{len(slides)} slides generated",
        tool_calls=[],
    )

    # Step 5: return slides
    return slides
