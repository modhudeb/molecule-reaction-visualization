"""Reaction job execution coordinator with lifecycle state transitions and SSE streaming."""

import asyncio
import datetime
import time
import uuid
from typing import Dict, Optional, AsyncGenerator, List, Any, Set, Tuple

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

_TERMINAL_STATUSES = frozenset({"completed", "failed", "cancelled"})


class JobRecord:
    def __init__(self, job_id: str, request: ReactionSubmissionRequest):
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self.job_id = job_id
        self.request = request
        self.status: ReactionJobStatus = "queued"
        self.created_at = now
        self.updated_at = now
        self.updated_monotonic: float = time.monotonic()
        self.progress_pct: int = 0
        self.current_stage_message: str = "Job submitted and queued for simulation."
        self.events: List[JobEvent] = []
        self.result: Optional[ReactionResult] = None
        self.error_message: Optional[str] = None
        self.cancelled: bool = False
        self._subscribers: Set[asyncio.Queue[JobEvent]] = set()

    def add_event(
        self, stage: ReactionJobStatus, progress_pct: int, message: str, details: Optional[Dict[str, Any]] = None
    ):
        self.status = stage
        self.progress_pct = progress_pct
        self.current_stage_message = message
        self.updated_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self.updated_monotonic = time.monotonic()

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
        for queue in list(self._subscribers):
            queue.put_nowait(event)

    def subscribe(self) -> Tuple[List[JobEvent], asyncio.Queue[JobEvent]]:
        """Atomically snapshot existing events and register a live subscriber queue."""
        queue: asyncio.Queue[JobEvent] = asyncio.Queue()
        self._subscribers.add(queue)
        return list(self.events), queue

    def unsubscribe(self, queue: asyncio.Queue[JobEvent]) -> None:
        """Remove a subscriber queue."""
        self._subscribers.discard(queue)


class JobManager:
    """Manages reaction job lifecycle, background tasks, and event subscriptions."""

    def __init__(self, max_jobs: int = 200, job_ttl_seconds: float = 3600.0):
        self._jobs: Dict[str, JobRecord] = {}
        self._tasks: Dict[str, asyncio.Task] = {}
        self._max_jobs = max(1, max_jobs)
        self._job_ttl_seconds = max(0.0, job_ttl_seconds)

    def _is_evictable(self, job_id: str, record: JobRecord) -> bool:
        if record.status not in _TERMINAL_STATUSES:
            return False
        task = self._tasks.get(job_id)
        return task is None or task.done()

    def _evict_old_jobs(self, reserve_slot: bool = False) -> None:
        now = time.monotonic()
        expired_ids = [
            job_id
            for job_id, record in self._jobs.items()
            if self._is_evictable(job_id, record)
            and (now - record.updated_monotonic) >= self._job_ttl_seconds
        ]
        for job_id in expired_ids:
            self._jobs.pop(job_id, None)
            self._tasks.pop(job_id, None)

        limit = max(0, self._max_jobs - 1) if reserve_slot else self._max_jobs
        if len(self._jobs) <= limit:
            return

        evictable = [
            (record.updated_monotonic, job_id)
            for job_id, record in self._jobs.items()
            if self._is_evictable(job_id, record)
        ]
        evictable.sort()
        for _, job_id in evictable:
            if len(self._jobs) <= limit:
                break
            self._jobs.pop(job_id, None)
            self._tasks.pop(job_id, None)

    def submit_job(self, request: ReactionSubmissionRequest) -> JobSubmissionResponse:
        self._evict_old_jobs(reserve_slot=False)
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

        self._evict_old_jobs(reserve_slot=True)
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

        if record.status in _TERMINAL_STATUSES:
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

        if record.status not in _TERMINAL_STATUSES:
            raise ValueError(
                f"Job '{job_id}' is currently '{record.status}' and cannot be retried while active."
            )

        existing_task = self._tasks.get(job_id)
        if existing_task and not existing_task.done():
            raise ValueError(
                f"Job '{job_id}' still has an unfinished background task and cannot be retried yet."
            )
        self._tasks.pop(job_id, None)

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

        history, queue = record.subscribe()
        try:
            # 1. Send all existing events first (for reconnections)
            for evt in history:
                yield f"event: job_event\ndata: {evt.model_dump_json()}\n\n"

            # 2. Stream new live events
            while True:
                if record.status in _TERMINAL_STATUSES and queue.empty():
                    yield f"event: close\ndata: {{\"status\": \"{record.status}\"}}\n\n"
                    break

                try:
                    event: JobEvent = await asyncio.wait_for(queue.get(), timeout=2.0)
                    yield f"event: job_event\ndata: {event.model_dump_json()}\n\n"
                except asyncio.TimeoutError:
                    # Keep-alive heartbeat
                    yield ": keepalive\n\n"
        finally:
            record.unsubscribe(queue)

    async def _run_job_lifecycle(self, record: JobRecord):
        """Asynchronous execution enforcing JOB_TIMEOUT_SECONDS and only sleeping for mock mode."""
        is_mock = settings.MODEL_PROVIDER.lower() == "mock"
        step_delay = (settings.MOCK_JOB_DURATION_SECONDS / 4.0) if is_mock else 0.0

        try:
            # Stage 1: Preparing
            if step_delay:
                await asyncio.sleep(step_delay)
            if record.cancelled:
                return
            record.add_event(
                stage="preparing",
                progress_pct=25,
                message="Sanitizing molecular graphs and preparing reaction request...",
            )

            # Stage 2: Predicting
            if step_delay:
                await asyncio.sleep(step_delay)
            if record.cancelled:
                return
            record.add_event(
                stage="predicting",
                progress_pct=55,
                message="Calling configured reaction model provider...",
            )

            # Stage 3: Simulating
            if step_delay:
                await asyncio.sleep(step_delay)
            if record.cancelled:
                return
            record.add_event(
                stage="simulating",
                progress_pct=80,
                message="Awaiting reaction prediction result...",
            )

            # Invoke model provider with explicit JOB_TIMEOUT_SECONDS deadline
            provider = get_reaction_model_provider()
            result = await asyncio.wait_for(
                provider.predict_reaction(record.request, record.job_id),
                timeout=settings.JOB_TIMEOUT_SECONDS,
            )

            # Stage 4: Assembling
            if step_delay:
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
            if not record.cancelled and record.status not in _TERMINAL_STATUSES:
                record.cancelled = True
                record.add_event(
                    stage="cancelled",
                    progress_pct=record.progress_pct,
                    message="Simulation was cancelled.",
                )
            raise
        except asyncio.TimeoutError:
            record.error_message = f"Simulation timed out after {settings.JOB_TIMEOUT_SECONDS}s."
            record.add_event(
                stage="failed",
                progress_pct=record.progress_pct,
                message=record.error_message,
            )
        except ValueError as exc:
            # Explicit scientific/validation boundary errors (e.g. custom reaction without live model)
            record.error_message = str(exc)
            record.add_event(
                stage="failed",
                progress_pct=record.progress_pct,
                message=record.error_message,
            )
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Job %s failed", record.job_id)
            record.error_message = "Reaction simulation failed due to an internal or provider error."
            record.add_event(
                stage="failed",
                progress_pct=record.progress_pct,
                message=record.error_message,
            )
        finally:
            if self._tasks.get(record.job_id) is asyncio.current_task():
                self._tasks.pop(record.job_id, None)


# Global singleton instance
job_manager = JobManager()
