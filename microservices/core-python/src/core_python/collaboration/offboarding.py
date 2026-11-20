"""When someone leaves: tell its team and leads, and stop its open work.

workforce announces `employee.offboarded` (with who to inform) in the same transaction as the
change. This handler consumes it from the EMPLOYEES stream through collab_db's inbox, so each
event is handled once; and every action inside is keyed, so a redelivery after a crash halfway
repeats nothing:

- one direct message from the person to each employee to inform (key `offboarded:<who>:<to>`);
- `CancelTask` for each of the leaver's open tasks (a task already finished is left alone).
"""

from __future__ import annotations

import logging
from typing import Any

import grpc

from wfk.common.v1 import common_pb2
from wfk.task_service.v1 import tasks_pb2 as tasks
from wfk_platform.db import Conn
from wfk_platform.outbox import CloudEvent

from core_python.collaboration.adapters.postgres.conversations import (
    PERSON_WHO,
    Conversations,
    Who,
)

log = logging.getLogger(__name__)

CONSUMER = "collaboration-offboarding"
OPEN = (tasks.TASK_STATUS_QUEUED, tasks.TASK_STATUS_RUNNING, tasks.TASK_STATUS_WAITING_HUMAN)


def message_for(data: dict[str, Any], to: str) -> str:
    """What one person is told. Their new manager, when theirs changed."""
    who = str(data.get("name") or data["employee_id"])
    title = f" ({data['title']})" if data.get("title") else ""
    reason = f" {str(data['reason']).rstrip('.')}." if data.get("reason") else ""
    text = f"{who}{title} has left the company.{reason}"
    if to in (data.get("reports") or []):
        new = data.get("reports_moved_to") or "the person (the CEO)"
        text += f" You now report to {new}."
    return text + (
        " Their open work has been stopped; if any of it was yours to finish, say so to your lead."
    )


class OffboardingEvents:
    def __init__(self, conversations: Conversations, tasks_stub: Any, *, deadline_s: float = 10.0):
        self.conversations = conversations
        self.tasks = tasks_stub
        self.deadline_s = deadline_s

    async def __call__(self, conn: Conn, event: CloudEvent) -> None:
        if event.type != "employee.offboarded":
            return
        tenant = str(event.tenantid)
        data: dict[str, Any] = event.data
        leaver = str(data["employee_id"])
        for to in data.get("inform") or []:
            await self.conversations.send(
                tenant,
                PERSON_WHO,
                Who(to, "employee", to),
                message_for(data, to),
                f"offboarded:{leaver}:{to}",
            )
        await self._stop_work(tenant, leaver)

    async def _stop_work(self, tenant: str, leaver: str) -> None:
        ctx = common_pb2.TenantContext(
            tenant_id=tenant,
            actor=common_pb2.Actor(kind=common_pb2.ACTOR_KIND_SERVICE, id="collaboration"),
        )
        listed = await self.tasks.ListTasks(
            tasks.ListTasksRequest(tenant=ctx, employee_id=leaver, limit=200),
            timeout=self.deadline_s,
        )
        for t in listed.tasks:
            if t.status not in OPEN:
                continue
            try:
                await self.tasks.CancelTask(
                    tasks.CancelTaskRequest(
                        tenant=ctx, task_id=t.task_id, reason=f"{leaver} left the company"
                    ),
                    timeout=self.deadline_s,
                )
            except grpc.aio.AioRpcError as exc:
                # Finished in the meantime: nothing to stop.
                if exc.code() not in (
                    grpc.StatusCode.FAILED_PRECONDITION,
                    grpc.StatusCode.NOT_FOUND,
                ):
                    raise
                log.info("task already finished", extra={"task_id": t.task_id})
