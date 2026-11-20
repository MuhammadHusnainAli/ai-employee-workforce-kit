"""Model requests: an employee asks to think with another model; someone above decides. No I/O.

Who decides is fixed when the request is made, from the org chart:

- the head of the employee's department, when there is an active one and it is not the employee;
- otherwise the co-CEO, when there is an active one and it is not the employee;
- otherwise the person (the CEO).

A person may always decide (the CEO can overrule anyone). An employee may decide only a request
it is the approver of, so nobody approves their own upgrade. Approving publishes a new version
with the new model; running tasks keep the version they started with.
"""

from __future__ import annotations

from core_python.workforce.domain.org import Member

#: The models the Model Gateway serves (deployments/local/litellm/config.yaml).
ALLOWED_MODELS: tuple[str, ...] = ("local-mock", "claude-haiku", "claude-sonnet")
MAX_REASON = 2_000


class InvalidModelRequest(ValueError):
    pass


def check_request(current_model: str, to_model: str, reason: str, allowed: tuple[str, ...]) -> None:
    """Raise InvalidModelRequest unless this is a request someone could approve."""
    if to_model not in allowed:
        raise InvalidModelRequest(
            f"{to_model!r} is not a model this company uses; pick one of {', '.join(allowed)}"
        )
    if to_model == current_model:
        raise InvalidModelRequest(f"you already think with {to_model}")
    if not reason.strip():
        raise InvalidModelRequest("say why you need the other model")
    if len(reason) > MAX_REASON:
        raise InvalidModelRequest(f"the reason is at most {MAX_REASON:,} characters")


def approver_for(
    members: dict[str, Member], heads: dict[str, str | None], employee_id: str
) -> str | None:
    """Who decides `employee_id`'s request: an employee id, or None for the person."""
    me = members.get(employee_id)
    if me is None:
        raise InvalidModelRequest(f"there is no employee {employee_id!r}")

    def able(eid: str | None) -> bool:
        m = members.get(eid or "")
        return m is not None and m.status == "active" and m.employee_id != employee_id

    head = heads.get(me.department_id) if me.department_id else None
    if able(head):
        return head
    co_ceo = next((m.employee_id for m in members.values() if m.is_co_ceo), None)
    if able(co_ceo):
        return co_ceo
    return None


def decide_refusal(approver_id: str | None, *, by_person: bool, by_id: str) -> str | None:
    """Why this caller may not decide the request, or None when it may."""
    if by_person:
        return None
    if approver_id is None:
        return "only the person (the CEO) decides this request"
    if by_id != approver_id:
        return f"only {approver_id} or the person decides this request"
    return None
