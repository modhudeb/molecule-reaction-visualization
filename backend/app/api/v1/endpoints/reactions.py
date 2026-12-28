"""Reaction simulation and job tracking endpoints."""

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse

from app.schemas.reaction import (
    ReactionSubmissionRequest,
    JobSubmissionResponse,
    JobStatusResponse,
    ReactionResult,
)
from app.services.jobs.job_manager import job_manager

router = APIRouter()


@router.post(
    "",
    response_model=JobSubmissionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_reaction(request: ReactionSubmissionRequest):
    """Submit a reaction prediction/simulation job."""
    if not request.reactants:
        raise HTTPException(
            status_code=400,
            detail="At least one chemical reactant must be provided.",
        )

    # Ensure reactants have values
    for idx, r in enumerate(request.reactants):
        if not r.inputValue.strip():
            raise HTTPException(
                status_code=400,
                detail=f"Reactant #{idx + 1} has empty structure or SMILES input.",
            )

    return job_manager.submit_job(request)


@router.get("/{job_id}", response_model=JobStatusResponse)
async def get_reaction_job(job_id: str):
    """Retrieve reaction job status and execution progress."""
    job_status = job_manager.get_job_status(job_id)
    if not job_status:
        raise HTTPException(
            status_code=404,
            detail=f"Reaction job '{job_id}' not found.",
        )
    return job_status


@router.get("/{job_id}/events")
async def stream_job_events(job_id: str):
    """Stream real-time SSE progress updates for the reaction job."""
    job_status = job_manager.get_job_status(job_id)
    if not job_status:
        raise HTTPException(
            status_code=404,
            detail=f"Reaction job '{job_id}' not found.",
        )

    return StreamingResponse(
        job_manager.subscribe_events(job_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{job_id}/result", response_model=ReactionResult)
async def get_reaction_result(job_id: str):
    """Retrieve normalized scientific results of completed reaction."""
    job_status = job_manager.get_job_status(job_id)
    if not job_status:
        raise HTTPException(
            status_code=404,
            detail=f"Reaction job '{job_id}' not found.",
        )

    if job_status.status != "completed" or not job_status.result:
        raise HTTPException(
            status_code=409,
            detail=f"Job is currently in '{job_status.status}' state; results are only available once completed.",
        )

    return job_status.result


@router.post("/{job_id}/cancel")
async def cancel_reaction_job(job_id: str):
    """Cancel an active reaction job."""
    if not job_manager.get_job_status(job_id):
        raise HTTPException(
            status_code=404,
            detail=f"Reaction job '{job_id}' not found.",
        )
    cancelled = job_manager.cancel_job(job_id)
    if not cancelled:
        raise HTTPException(
            status_code=409,
            detail="Job could not be cancelled because it is already in a terminal state.",
        )
    return {"message": "Job cancellation requested.", "jobId": job_id}


@router.post("/{job_id}/retry", response_model=JobSubmissionResponse)
async def retry_reaction_job(job_id: str):
    """Retry a failed or cancelled reaction job."""
    try:
        resp = job_manager.retry_job(job_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    if not resp:
        raise HTTPException(
            status_code=404,
            detail=f"Job '{job_id}' could not be retried.",
        )
    return resp
