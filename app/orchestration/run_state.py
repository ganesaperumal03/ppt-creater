from sqlalchemy.orm import Session
from app.db.crud import update_run_status, log_agent_trace

QUEUED = "queued"
RESEARCHING = "researching"
OUTLINING = "outlining"
REVIEWING = "reviewing"
BUILDING = "building"
COMPLETED = "completed"
FAILED = "failed"


def transition_status(db: Session, run_id: str, new_status: str, previous_status: str = "") -> None:
    update_run_status(db=db, run_id=run_id, new_status=new_status)
    log_agent_trace(
        db=db,
        run_id=run_id,
        agent_name="pipeline",
        step_index=0,
        input_summary=previous_status or new_status,
        output_summary=f"status changed to {new_status}",
        tool_calls=[],
    )
