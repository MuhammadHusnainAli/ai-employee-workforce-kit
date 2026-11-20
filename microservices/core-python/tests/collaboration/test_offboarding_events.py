"""When someone leaves: the team hears once, open work stops. collab_db is real (just up); the
task module is faked at its gRPC surface."""

import uuid

import grpc
import pytest

from wfk.task_service.v1 import tasks_pb2 as tasks
from wfk_platform.db import Database
from wfk_platform.outbox import new_event

from core_python.collaboration.adapters.postgres.conversations import Conversations
from core_python.collaboration.offboarding import OffboardingEvents, message_for

from .test_standup_workflow import Fake

pytestmark = pytest.mark.integration
SOURCE = "//cell-test/workforce-service"


def test_the_message_says_who_left_and_who_you_report_to_now() -> None:
    data = {
        "employee_id": "lee", "name": "Lee", "title": "Team Lead", "reason": "Moving on.",
        "reports": ["ivy"], "reports_moved_to": "sam",
    }  # fmt: skip
    to_ivy = message_for(data, "ivy")
    assert to_ivy.startswith("Lee (Team Lead) has left the company. Moving on.")
    assert "You now report to sam." in to_ivy
    assert "report to" not in message_for(data, "sam")


def listed(_: tasks.ListTasksRequest) -> tasks.ListTasksResponse:
    return tasks.ListTasksResponse(
        tasks=[
            tasks.Task(task_id="t-run", status=tasks.TASK_STATUS_RUNNING),
            tasks.Task(task_id="t-wait", status=tasks.TASK_STATUS_WAITING_HUMAN),
            tasks.Task(task_id="t-done", status=tasks.TASK_STATUS_COMPLETED),
        ]
    )


async def test_the_team_hears_once_and_open_work_stops(collab_db: Database) -> None:
    tenant = str(uuid.uuid4())
    conversations = Conversations(collab_db, "//cell-test/collaboration")
    finished_meanwhile = grpc.aio.AioRpcError(
        grpc.StatusCode.FAILED_PRECONDITION, grpc.aio.Metadata(), grpc.aio.Metadata(), "done"
    )
    task = Fake({"ListTasks": listed, "CancelTask": tasks.CancelTaskResponse()})
    handler = OffboardingEvents(conversations, task)
    event = new_event(
        "employee.offboarded",
        SOURCE,
        tenant,
        {
            "employee_id": "lee",
            "name": "Lee",
            "title": "Team Lead",
            "reason": "",
            "inform": ["ivy", "max", "sam"],
            "reports": ["ivy", "max"],
            "reports_moved_to": "sam",
        },
        subject="lee",
    )
    async with collab_db.tx() as conn:
        await handler(conn, event)
    for who in ["ivy", "max", "sam"]:
        (msg,) = await conversations.inbox(tenant, who)
        assert msg["author"] == "person" and "Lee (Team Lead) has left" in msg["text"]
    assert [r.task_id for r in task.sent("CancelTask")] == ["t-run", "t-wait"]

    # A redelivery (a crash after the messages, say) sends nothing twice, and a task that
    # finished in the meantime is no error.
    task.replies["CancelTask"] = finished_meanwhile
    async with collab_db.tx() as conn:
        await handler(conn, event)
    for who in ["ivy", "max", "sam"]:
        assert await conversations.inbox(tenant, who) == [], "already read, and nothing new"

    other = new_event("employee.placed", SOURCE, tenant, {"employee_id": "x"}, subject="x")
    async with collab_db.tx() as conn:
        await handler(conn, other)
    assert len(task.sent("ListTasks")) == 2, "other events are ignored"
