import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.db.crud import get_research_by_run, get_latest_outline, get_trace_by_run

router = APIRouter()


@router.get("/runs/{run_id}/research")
def get_research(run_id: str, db: Session = Depends(get_db)):
    rows = get_research_by_run(db, run_id)
    return [
        {
            "research_id": r.research_id,
            "subtopic": r.subtopic,
            "facts": json.loads(r.facts),
            "sources": json.loads(r.sources),
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/runs/{run_id}/outline")
def get_outline(run_id: str, db: Session = Depends(get_db)):
    outline = get_latest_outline(db, run_id)
    if not outline:
        raise HTTPException(status_code=404, detail=f"No outline found for run '{run_id}'.")
    return {
        "outline_id": outline.outline_id,
        "version": outline.version,
        "slide_json": json.loads(outline.slide_json),
        "created_at": outline.created_at,
    }


@router.get("/runs/{run_id}/history")
def get_history(run_id: str, db: Session = Depends(get_db)):
    traces = get_trace_by_run(db, run_id)
    return [
        {
            "trace_id": t.trace_id,
            "agent_name": t.agent_name,
            "step_index": t.step_index,
            "input_summary": t.input_summary,
            "output_summary": t.output_summary,
            "tool_calls": json.loads(t.tool_calls),
            "timestamp": t.timestamp,
        }
        for t in traces
    ]
