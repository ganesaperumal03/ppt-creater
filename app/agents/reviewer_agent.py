import json
import logging
from sqlalchemy.orm import Session
from app.claude_client.client import call_llm, extract_text_from_response
from app.claude_client.prompts import REVIEWER_AGENT_SYSTEM_PROMPT, OUTLINE_AGENT_SYSTEM_PROMPT
from app.db.crud import save_outline, log_agent_trace
from app.utils.json_validator import validate_outline_json

logger = logging.getLogger(__name__)


def _parse_review(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        text = text.rsplit("```", 1)[0]
    return json.loads(text)


def _parse_outline(raw: str) -> list:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        text = text.rsplit("```", 1)[0]
    return json.loads(text)


def run_reviewer_agent(slide_json: list, run_id: str, db: Session) -> list:
    approved = True
    suggested_changes = []
    final_slides = slide_json

    # Step 1 & 2: call reviewer LLM
    try:
        user_message = (
            "Review the following presentation outline and return a JSON object with:\n"
            '  "approved": boolean,\n'
            '  "suggested_changes": list of strings (empty list if approved)\n'
            "Return only valid JSON, no explanation.\n\n"
            f"Outline:\n{json.dumps(slide_json, indent=2)}"
        )
        response = call_llm(
            system_prompt=REVIEWER_AGENT_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_message}],
            reasoning_enabled=False,
        )
        raw = extract_text_from_response(response)
        try:
            review = _parse_review(raw)
            approved = bool(review.get("approved", True))
            suggested_changes = review.get("suggested_changes", [])
        except Exception as e:
            logger.warning(f"Could not parse reviewer response for run {run_id}; treating as approved. Error: {e}")
            approved = True
            suggested_changes = []
    except Exception as e:
        logger.error(f"Reviewer LLM call failed for run {run_id}: {e}. Returning original outline.")
        _log_trace(db, run_id, len(slide_json), approved=True, num_changes=0)
        return slide_json

    # Step 3: if not approved, attempt revision
    if not approved and suggested_changes:
        changes_text = "\n".join(f"  - {c}" for c in suggested_changes)
        revision_message = (
            f"Revise the following presentation outline based on this feedback:\n{changes_text}\n\n"
            "Original outline:\n"
            f"{json.dumps(slide_json, indent=2)}\n\n"
            "Return only a valid JSON array of slide objects with the same structure as the original. "
            "No markdown, no explanation."
        )
        try:
            revision_response = call_llm(
                system_prompt=OUTLINE_AGENT_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": revision_message}],
                reasoning_enabled=False,
            )
            raw_revision = extract_text_from_response(revision_response)
            revised = _parse_outline(raw_revision)
            is_valid, errors = validate_outline_json(revised)
            if is_valid:
                save_outline(db=db, run_id=run_id, slide_json=revised)
                final_slides = revised
                logger.info(f"Reviewer revision accepted and saved for run {run_id}.")
            else:
                logger.warning(
                    f"Revised outline failed validation for run {run_id}; keeping original. Errors: {errors}"
                )
        except Exception as e:
            logger.error(f"Revision LLM call failed for run {run_id}: {e}. Keeping original outline.")

    # Step 4: log trace
    _log_trace(db, run_id, len(slide_json), approved=approved, num_changes=len(suggested_changes))

    # Step 5: return final outline
    return final_slides


def _log_trace(db: Session, run_id: str, num_slides: int, approved: bool, num_changes: int):
    try:
        log_agent_trace(
            db=db,
            run_id=run_id,
            agent_name="reviewer_agent",
            step_index=3,
            input_summary=f"{num_slides} slides reviewed",
            output_summary=f"approved={approved}, suggested_changes={num_changes}",
            tool_calls=[],
        )
    except Exception as e:
        logger.error(f"Failed to log reviewer trace for run {run_id}: {e}")
