"""WeeklyReview: every active employee's week, reported to the CEO (workflow id
`weekly-review-<review id>`).

1. Roster: every active employee with its lead, model and weekly salary.
2. Cases, in batches of 5: the facts of each week (tasks and runs) and the employee's case.
3. Recommendations, in batches of 5: each lead reads the facts and the case. Leads come after
   every case is in, so no recommendation waits on a case that is still being written.
4. Standing: the computed figures and the co-CEO's note. The review is then done and the person
   records a verdict per employee (DecideReport), outside the workflow.

A failure in any step marks the review failed with the reason; whatever was stored stays.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ApplicationError

with workflow.unsafe.imports_passed_through():
    from core_python.collaboration.domain.review import (
        REVIEW_BATCH,
        Case,
        Person,
        Recommendation,
    )
    from core_python.collaboration.review.types import (
        CaseInput,
        FailInput,
        FinishInput,
        LeadInput,
        ReviewInput,
        StatusInput,
    )

TASK_QUEUE = "collab"
RETRY = RetryPolicy(maximum_attempts=4, initial_interval=timedelta(seconds=1))


async def _do(name: str, arg: Any, result_type: Any, timeout_s: float = 120) -> Any:
    return await workflow.execute_activity(
        name,
        arg,
        result_type=result_type,
        start_to_close_timeout=timedelta(seconds=timeout_s),
        retry_policy=RETRY,
    )


@workflow.defn(name="WeeklyReview")
class WeeklyReview:
    def __init__(self) -> None:
        self._stage = "collecting"

    @workflow.query
    def stage(self) -> str:
        return self._stage

    @workflow.run
    async def run(self, inp: ReviewInput) -> str:
        try:
            people: list[Person] = await _do("review_roster", inp, list[Person])
            await _do(
                "review_status",
                StatusInput(inp=inp, status="collecting", people=len(people)),
                type(None),
            )
            for i in range(0, len(people), REVIEW_BATCH):
                await asyncio.gather(
                    *(
                        _do("review_case", CaseInput(inp=inp, person=p), Case, timeout_s=180)
                        for p in people[i : i + REVIEW_BATCH]
                    )
                )
            self._stage = "recommending"
            await _do("review_status", StatusInput(inp=inp, status="recommending"), type(None))
            by_id = {p.employee_id: p for p in people}
            for i in range(0, len(people), REVIEW_BATCH):
                await asyncio.gather(
                    *(
                        _do(
                            "review_lead",
                            LeadInput(inp=inp, person=p, people=by_id),
                            Recommendation,
                            timeout_s=180,
                        )
                        for p in people[i : i + REVIEW_BATCH]
                    )
                )
            self._stage = "summarising"
            await _do("review_status", StatusInput(inp=inp, status="summarising"), type(None))
            await _do("review_finish", FinishInput(inp=inp, people=people), type(None), 300)
            self._stage = "done"
            return "done"
        except ActivityError as exc:
            cause = exc.cause
            why = cause.message if isinstance(cause, ApplicationError) else str(cause or exc)
            self._stage = "failed"
            await _do("review_fail", FailInput(inp=inp, error=why), type(None))
            return "failed"
