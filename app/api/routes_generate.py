from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.db.crud import create_run
from app.orchestration.pipeline import run_pipeline

router = APIRouter()


class GenerateRequest(BaseModel):
    topic: str
    num_slides: int
    style_preference: str


@router.post("/generate")
def generate(request: GenerateRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    run = create_run(
        db=db,
        topic=request.topic,
        num_slides=request.num_slides,
        style_preference=request.style_preference,
    )
    background_tasks.add_task(
        run_pipeline,
        run_id=run.run_id,
        topic=request.topic,
        num_slides=request.num_slides,
        style_preference=request.style_preference,
        db=db,
    )
    return {"run_id": run.run_id, "status": run.status}
