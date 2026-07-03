from sqlalchemy.orm import Session
from app.utils.logger import logger
from app.orchestration.run_state import (
    transition_status,
    RESEARCHING, OUTLINING, REVIEWING, BUILDING, COMPLETED, FAILED,
)
from app.agents.research_agent import run_research_agent
from app.agents.outline_agent import run_outline_agent
from app.agents.reviewer_agent import run_reviewer_agent
from app.generation.ppt_builder import build_ppt
from app.db.crud import set_output_path


def run_pipeline(
    run_id: str,
    topic: str,
    num_slides: int,
    style_preference: str,
    db: Session,
) -> dict:
    # Step 1: Research
    transition_status(db, run_id, RESEARCHING, previous_status="queued")
    try:
        research_results = run_research_agent(topic=topic, run_id=run_id, db=db)
    except Exception as e:
        logger.error(f"[{run_id}] Research stage failed: {e}")
        transition_status(db, run_id, FAILED, previous_status=RESEARCHING)
        return {"run_id": run_id, "status": FAILED, "output_file_path": None}

    # Step 2: Outline
    transition_status(db, run_id, OUTLINING, previous_status=RESEARCHING)
    try:
        slide_json = run_outline_agent(
            topic=topic,
            num_slides=num_slides,
            style_preference=style_preference,
            research_results=research_results,
            run_id=run_id,
            db=db,
        )
    except Exception as e:
        logger.error(f"[{run_id}] Outline stage failed: {e}")
        transition_status(db, run_id, FAILED, previous_status=OUTLINING)
        return {"run_id": run_id, "status": FAILED, "output_file_path": None}

    # Step 3: Review
    transition_status(db, run_id, REVIEWING, previous_status=OUTLINING)
    try:
        slide_json = run_reviewer_agent(slide_json=slide_json, run_id=run_id, db=db)
    except Exception as e:
        logger.error(f"[{run_id}] Review stage failed: {e}")
        transition_status(db, run_id, FAILED, previous_status=REVIEWING)
        return {"run_id": run_id, "status": FAILED, "output_file_path": None}

    # Step 4: Build
    transition_status(db, run_id, BUILDING, previous_status=REVIEWING)
    try:
        file_path = build_ppt(slide_json=slide_json, run_id=run_id, topic=topic)
    except Exception as e:
        logger.error(f"[{run_id}] Build stage failed: {e}")
        transition_status(db, run_id, FAILED, previous_status=BUILDING)
        return {"run_id": run_id, "status": FAILED, "output_file_path": None}

    # Step 5: Finalise
    set_output_path(db=db, run_id=run_id, file_path=file_path)
    transition_status(db, run_id, COMPLETED, previous_status=BUILDING)

    # Step 6: Return summary
    return {"run_id": run_id, "status": COMPLETED, "output_file_path": file_path}
