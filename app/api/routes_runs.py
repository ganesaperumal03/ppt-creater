import os
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.db.crud import get_run, list_runs, delete_run

router = APIRouter()


@router.get("/runs")
def get_runs(db: Session = Depends(get_db)):
    runs = list_runs(db)
    return [
        {
            "run_id": r.run_id,
            "topic": r.topic,
            "status": r.status,
            "created_at": r.created_at,
        }
        for r in runs
    ]


@router.get("/runs/{run_id}/status")
def get_run_status(run_id: str, db: Session = Depends(get_db)):
    run = get_run(db, run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")
    return {
        "run_id": run.run_id,
        "status": run.status,
        "created_at": run.created_at,
        "completed_at": run.completed_at,
    }


@router.get("/runs/{run_id}/download")
def download_run(run_id: str, db: Session = Depends(get_db)):
    run = get_run(db, run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")
    if run.status != "completed" or not run.output_file_path:
        raise HTTPException(
            status_code=400,
            detail=f"Run '{run_id}' is not completed yet (current status: {run.status}).",
        )
    if not os.path.exists(run.output_file_path):
        raise HTTPException(status_code=404, detail="Output file not found on disk.")
    return FileResponse(
        path=run.output_file_path,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename=f"{run_id}.pptx",
    )


@router.delete("/runs/{run_id}")
def remove_run(run_id: str, db: Session = Depends(get_db)):
    run = get_run(db, run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")
    if run.output_file_path and os.path.exists(run.output_file_path):
        os.remove(run.output_file_path)
    delete_run(db, run_id)
    return {"detail": f"Run '{run_id}' deleted."}
