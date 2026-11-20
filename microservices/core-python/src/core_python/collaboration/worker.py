"""The collaboration module's background part: the Standup and WeeklyReview worker (queue
`collab`) and the inbox that turns its own events into workflow starts and signals."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode
from temporalio.worker import Worker

from wfk_platform.db import Conn
from wfk_platform.outbox import CloudEvent

from core_python.collaboration.review.activities import ReviewActivities
from core_python.collaboration.review.types import ReviewInput
from core_python.collaboration.review.workflow import WeeklyReview
from core_python.collaboration.standup.activities import StandupActivities
from core_python.collaboration.standup.types import TASK_QUEUE, StandupInput
from core_python.collaboration.standup.workflow import Standup

log = logging.getLogger(__name__)

CONSUMER = "collaboration-standups"


def build_worker(
    client: Client,
    activities: StandupActivities,
    queue: str = TASK_QUEUE,
    reviews: ReviewActivities | None = None,
) -> Worker:
    acts = activities.all() + (reviews.all() if reviews else [])
    return Worker(client, task_queue=queue, workflows=[Standup, WeeklyReview], activities=acts)


def workflow_id(standup_id: str) -> str:
    return f"standup-{standup_id}"


def review_workflow_id(review_id: str) -> str:
    return f"weekly-review-{review_id}"


class StandupEvents:
    """collab.* events, handled once through the inbox; every action is safe to repeat.

    collab.standup_started         start the Standup (REJECT_DUPLICATE: a standup runs once)
    collab.message_posted          the person spoke in a standup: person_posted
    collab.standup_end_requested   end_discussion
    collab.review_started          start the WeeklyReview (REJECT_DUPLICATE: a review runs once)
    """

    def __init__(self, client: Client, queue: str = TASK_QUEUE) -> None:
        self.client = client
        self.queue = queue

    async def __call__(self, conn: Conn, event: CloudEvent) -> None:
        data: dict[str, Any] = event.data
        match event.type:
            case "collab.standup_started":
                inp = StandupInput(
                    tenant_id=str(event.tenantid),
                    standup_id=str(data["standup_id"]),
                    department_id=str(data.get("department_id", "")),
                    discussion_s=int(data.get("discussion_s", 0)),
                    assign_next_steps=bool(data.get("assign_next_steps", False)),
                )
                try:
                    await self.client.start_workflow(
                        Standup.run,
                        inp,
                        id=workflow_id(inp.standup_id),
                        task_queue=self.queue,
                        id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
                    )
                except WorkflowAlreadyStartedError:
                    log.info("standup already started", extra={"standup_id": inp.standup_id})
            case "collab.review_started":
                review = ReviewInput(
                    tenant_id=str(event.tenantid),
                    review_id=str(data["review_id"]),
                    since=datetime.fromisoformat(str(data["since"])),
                    until=datetime.fromisoformat(str(data["until"])),
                )
                try:
                    await self.client.start_workflow(
                        WeeklyReview.run,
                        review,
                        id=review_workflow_id(review.review_id),
                        task_queue=self.queue,
                        id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
                    )
                except WorkflowAlreadyStartedError:
                    log.info("weekly review already started", extra={"review_id": review.review_id})
            case "collab.message_posted":
                if data.get("kind") == "standup" and data.get("author_kind") == "person":
                    await self._signal(str(data["conversation_id"]), Standup.person_posted)
            case "collab.standup_end_requested":
                await self._signal(str(data["standup_id"]), Standup.end_discussion)
            case _:
                pass

    async def _signal(self, standup_id: str, signal: Any) -> None:
        try:
            await self.client.get_workflow_handle(workflow_id(standup_id)).signal(signal)
        except RPCError as exc:
            if exc.status != RPCStatusCode.NOT_FOUND:
                raise
            log.info("no open standup to signal", extra={"standup_id": standup_id})


async def run_workers(settings: Any, *, stop: Any, db: Any) -> None:
    """The Standup worker and the collab.* inbox, until `stop` is set (core-python part
    `collab-workers`). `settings` is the collaboration Settings; `db` is collab_db."""
    import asyncio

    import grpc
    from temporalio.contrib.pydantic import pydantic_data_converter

    from wfk.agent_runtime.v1 import runs_pb2_grpc
    from wfk.task_service.v1 import tasks_pb2_grpc
    from wfk.workforce_service.v1 import workforce_pb2_grpc
    from wfk_platform.messaging import run_inbox_consumer

    from core_python.collaboration.adapters.answerer import gateway_provider
    from core_python.collaboration.adapters.postgres.conversations import Conversations
    from core_python.collaboration.adapters.postgres.reviews import Reviews
    from core_python.collaboration.adapters.postgres.standups import Standups
    from core_python.collaboration.app import STREAM, source
    from core_python.collaboration.offboarding import CONSUMER as OFFBOARDING_CONSUMER
    from core_python.collaboration.offboarding import OffboardingEvents

    client = await Client.connect(
        settings.temporal_address,
        namespace=settings.temporal_namespace,
        data_converter=pydantic_data_converter,
    )
    conversations = Conversations(db, source(settings))
    workforce = workforce_pb2_grpc.WorkforceServiceStub(
        grpc.aio.insecure_channel(settings.workforce_address)
    )
    tasks = tasks_pb2_grpc.TaskServiceStub(grpc.aio.insecure_channel(settings.task_address))
    provider = gateway_provider(settings.model_gateway_url, settings.model_gateway_key)
    activities = StandupActivities(
        Standups(db, source(settings), conversations), workforce, tasks, provider
    )
    reviews = ReviewActivities(
        Reviews(db, source(settings)),
        workforce,
        tasks,
        runs_pb2_grpc.RunServiceStub(grpc.aio.insecure_channel(settings.runs_address)),
        provider,
    )
    inbox = asyncio.create_task(
        run_inbox_consumer(
            db,
            settings.nats_url,
            stream=STREAM,
            consumer=CONSUMER,
            subject="collab.>",
            handler=StandupEvents(client),
            stop=stop,
        )
    )
    # Someone left: tell the team and leads, stop the leaver's open work (once, via the inbox).
    leavers = asyncio.create_task(
        run_inbox_consumer(
            db,
            settings.nats_url,
            stream="EMPLOYEES",
            consumer=OFFBOARDING_CONSUMER,
            subject="employee.offboarded",
            handler=OffboardingEvents(conversations, tasks),
            stop=stop,
        )
    )
    try:
        async with build_worker(client, activities, reviews=reviews):
            log.info("standup worker started")
            await stop.wait()
    finally:
        stop.set()
        await asyncio.gather(inbox, leavers, return_exceptions=True)
