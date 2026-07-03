import json
from datetime import datetime
from sqlalchemy.orm import Session
from app.db.models import Run, ResearchResult, Outline, AgentTrace


def create_run(db: Session, topic: str, num_slides: int, style_preference: str) -> Run:
    run = Run(topic=topic, num_slides=num_slides, style_preference=style_preference, status="queued")
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def update_run_status(db: Session, run_id: str, new_status: str) -> Run:
    run = db.query(Run).filter(Run.run_id == run_id).first()
    run.status = new_status
    if new_status in ("completed", "failed"):
        run.completed_at = datetime.utcnow()
    db.commit()
    db.refresh(run)
    return run


def set_output_path(db: Session, run_id: str, file_path: str) -> Run:
    run = db.query(Run).filter(Run.run_id == run_id).first()
    run.output_file_path = file_path
    db.commit()
    db.refresh(run)
    return run


def save_research(db: Session, run_id: str, subtopic: str, facts, sources) -> ResearchResult:
    result = ResearchResult(
        run_id=run_id,
        subtopic=subtopic,
        facts=json.dumps(facts),
        sources=json.dumps(sources),
    )
    db.add(result)
    db.commit()
    db.refresh(result)
    return result


def get_research_by_run(db: Session, run_id: str) -> list[ResearchResult]:
    return db.query(ResearchResult).filter(ResearchResult.run_id == run_id).all()


def save_outline(db: Session, run_id: str, slide_json) -> Outline:
    existing = db.query(Outline).filter(Outline.run_id == run_id).order_by(Outline.version.desc()).first()
    version = (existing.version + 1) if existing else 1
    outline = Outline(run_id=run_id, slide_json=json.dumps(slide_json), version=version)
    db.add(outline)
    db.commit()
    db.refresh(outline)
    return outline


def get_latest_outline(db: Session, run_id: str) -> Outline:
    return db.query(Outline).filter(Outline.run_id == run_id).order_by(Outline.version.desc()).first()


def log_agent_trace(db: Session, run_id: str, agent_name: str, step_index: int, input_summary: str, output_summary: str, tool_calls) -> AgentTrace:
    trace = AgentTrace(
        run_id=run_id,
        agent_name=agent_name,
        step_index=step_index,
        input_summary=input_summary,
        output_summary=output_summary,
        tool_calls=json.dumps(tool_calls),
    )
    db.add(trace)
    db.commit()
    db.refresh(trace)
    return trace


def get_trace_by_run(db: Session, run_id: str) -> list[AgentTrace]:
    return db.query(AgentTrace).filter(AgentTrace.run_id == run_id).order_by(AgentTrace.step_index).all()


def get_run(db: Session, run_id: str) -> Run:
    return db.query(Run).filter(Run.run_id == run_id).first()


def list_runs(db: Session) -> list[Run]:
    return db.query(Run).order_by(Run.created_at.desc()).all()


def delete_run(db: Session, run_id: str) -> None:
    db.query(AgentTrace).filter(AgentTrace.run_id == run_id).delete()
    db.query(Outline).filter(Outline.run_id == run_id).delete()
    db.query(ResearchResult).filter(ResearchResult.run_id == run_id).delete()
    db.query(Run).filter(Run.run_id == run_id).delete()
    db.commit()
