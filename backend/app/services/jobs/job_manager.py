"""Reaction job execution coordinator with lifecycle state transitions and SSE streaming."""

import asyncio
import datetime
import uuid
from typing import Dict, Optional, AsyncGenerator, List, Any

from app.core.config import settings
from app.schemas.reaction import (
    ReactionSubmissionRequest,
    JobSubmissionResponse,
    JobStatusResponse,
    JobEvent,
    ReactionJobStatus,
    ReactionResult,
)
from app.services.reaction_models import get_reaction_model_provider


class JobRecord:
    def __init__(self, job_id: str, request: ReactionSubmissionRequest):
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self.job_id = job_id
        self.request = request
        self.status: ReactionJobStatus = "queued"
        self.created_at = now
        self.updated_at = now
        self.progress_pct: int = 0
        self.current_stage_message: str = "Job submitted and queued for simulation."
        self.events: List[JobEvent] = []
        self.result: Optional[ReactionResult] = None
        self.error_message: Optional[str] = None
        self.cancelled: bool = False
        self.event_queue: asyncio.Queue = asyncio.Queue()

    def add_event(
        self, stage: ReactionJobStatus, progress_pct: int, message: str, details: Optional[Dict[str, Any]] = None
    ):
        self.status = stage
        self.progress_pct = progress_pct
        self.current_stage_message = message
        self.updated_at = datetime.datetime.now(datetime.timezone.utc).isoformat()

        event = JobEvent(
            eventId=f"evt-{uuid.uuid4().hex[:8]}",
            jobId=self.job_id,
            timestamp=self.updated_at,
            stage=stage,
            progressPct=progress_pct,
            message=message,
            details=details,
        )
        self.events.append(event)
        self.event_queue.put_nowait(event)


class JobManager:
    """Manages reaction job lifecycle, background tasks, and event subscriptions."""

    def __init__(self):
        self._jobs: Dict[str, JobRecord] = {}
        self._tasks: Dict[str, asyncio.Task] = {}

    def submit_job(self, request: ReactionSubmissionRequest) -> JobSubmissionResponse:
        job_id = request.jobId or f"job-{uuid.uuid4().hex[:10]}"

        # Check idempotency
        if job_id in self._jobs:
            existing = self._jobs[job_id]
            return JobSubmissionResponse(
                jobId=existing.job_id,
                status=existing.status,
                message="Retrieved existing job with matching ID.",
                createdAt=existing.created_at,
            )

        record = JobRecord(job_id=job_id, request=request)
        record.add_event(
            stage="queued",
            progress_pct=5,
            message="Reaction simulation task queued and awaiting processor.",
        )
        self._jobs[job_id] = record

        # Launch async execution task in background
        task = asyncio.create_task(self._run_job_lifecycle(record))
        self._tasks[job_id] = task

        return JobSubmissionResponse(
            jobId=job_id,
            status="queued",
            message="Reaction simulation accepted and started.",
            createdAt=record.created_at,
        )

    def get_job_status(self, job_id: str) -> Optional[JobStatusResponse]:
        record = self._jobs.get(job_id)
        if not record:
            return None

        return JobStatusResponse(
            jobId=record.job_id,
            status=record.status,
            createdAt=record.created_at,
            updatedAt=record.updated_at,
            progressPct=record.progress_pct,
            currentStageMessage=record.current_stage_message,
            events=record.events,
            result=record.result,
            errorMessage=record.error_message,
        )

    def cancel_job(self, job_id: str) -> bool:
        record = self._jobs.get(job_id)
        if not record:
            return False

        if record.status in ("completed", "failed", "cancelled"):
            return False

        record.cancelled = True
        record.add_event(
            stage="cancelled",
            progress_pct=record.progress_pct,
            message="Simulation cancelled upon user request.",
        )
        task = self._tasks.get(job_id)
        if task and not task.done():
            task.cancel()
        return True

    def retry_job(self, job_id: str) -> Optional[JobSubmissionResponse]:
        record = self._jobs.get(job_id)
        if not record:
            return None

        # Reset record
        record.cancelled = False
        record.error_message = None
        record.result = None
        record.add_event(
            stage="queued",
            progress_pct=5,
            message="Retrying reaction simulation.",
        )
        task = asyncio.create_task(self._run_job_lifecycle(record))
        self._tasks[job_id] = task

        return JobSubmissionResponse(
            jobId=job_id,
            status="queued",
            message="Job restart initiated.",
            createdAt=record.created_at,
        )

    async def subscribe_events(
        self, job_id: str
    ) -> AsyncGenerator[str, None]:
        """Yield Server-Sent Events (SSE) for the job lifecycle."""
        record = self._jobs.get(job_id)
        if not record:
            yield "event: error\ndata: {\"message\": \"Job not found\"}\n\n"
            return

        # 1. Send all existing events first (for reconnections)
        for evt in record.events:
            yield f"event: job_event\ndata: {evt.model_dump_json()}\n\n"

        # 2. Stream new live events
        while True:
            if record.status in ("completed", "failed", "cancelled") and record.event_queue.empty():
                yield f"event: close\ndata: {{\"status\": \"{record.status}\"}}\n\n"
                break

            try:
                event: JobEvent = await asyncio.wait_for(record.event_queue.get(), timeout=2.0)
                yield f"event: job_event\ndata: {event.model_dump_json()}\n\n"
            except asyncio.TimeoutError:
                # Keep-alive heartbeat
                yield ": keepalive\n\n"

    async def _run_job_lifecycle(self, record: JobRecord):
        """Asynchronous execution simulating realistic scientific calculation stages."""
        step_delay = settings.MOCK_JOB_DURATION_SECONDS / 4.0

        try:
            # Stage 1: Preparing
            await asyncio.sleep(step_delay)
            if record.cancelled:
                return
            record.add_event(
                stage="preparing",
                progress_pct=25,
                message="Sanitizing molecular graphs and generating conformer coordinates...",
            )

            # Stage 2: Predicting
            await asyncio.sleep(step_delay)
            if record.cancelled:
                return
            record.add_event(
                stage="predicting",
                progress_pct=55,
                message="Evaluating transition state geometries and orbital interactions...",
            )

            # Stage 3: Simulating
            await asyncio.sleep(step_delay)
            if record.cancelled:
                return
            record.add_event(
                stage="simulating",
                progress_pct=80,
                message="Integrating reaction coordinate trajectory and bond modifications...",
            )

            # Invoke model provider
            provider = get_reaction_model_provider()
            result = await provider.predict_reaction(record.request, record.job_id)

            # Stage 4: Assembling
            await asyncio.sleep(step_delay * 0.5)
            if record.cancelled:
                return
            record.add_event(
                stage="assembling",
                progress_pct=95,
                message="Validating mass balance and packaging results payload...",
            )

            # Complete
            record.result = result
            record.add_event(
                stage="completed",
                progress_pct=100,
                message="Reaction simulation complete. Results ready for visual exploration.",
            )

        except asyncio.CancelledError:
            record.status = "cancelled"
            record.current_stage_message = "Simulation was cancelled."
        except Exception as exc:
            record.status = "failed"
            record.error_message = str(exc)
            record.add_event(
                stage="failed",
                progress_pct=record.progress_pct,
                message=f"Simulation failed: {str(exc)}",
            )


# Global singleton instance
job_manager = JobManager()
