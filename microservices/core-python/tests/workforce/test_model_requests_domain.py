"""Model requests: who decides, and what may be asked."""

import pytest

from core_python.workforce.domain.model_requests import (
    ALLOWED_MODELS,
    InvalidModelRequest,
    approver_for,
    check_request,
    decide_refusal,
)
from core_python.workforce.domain.org import Member


def chart(**over: dict[str, object]) -> dict[str, Member]:
    base: dict[str, dict[str, object]] = {
        "cora": {"is_co_ceo": True},
        "sam": {"department_id": "sales", "manager_id": "cora"},
        "ivy": {"department_id": "sales", "manager_id": "sam"},
        "olu": {"manager_id": "cora"},
    }
    for k, v in over.items():
        base[k] = {**base.get(k, {}), **v}
    return {
        k: Member.model_validate({"employee_id": k, "name": k.title(), **v})
        for k, v in base.items()
    }


HEADS: dict[str, str | None] = {"sales": "sam"}


def test_the_department_head_decides() -> None:
    assert approver_for(chart(), HEADS, "ivy") == "sam"


def test_the_head_itself_and_people_outside_departments_go_to_the_co_ceo() -> None:
    assert approver_for(chart(), HEADS, "sam") == "cora"
    assert approver_for(chart(), HEADS, "olu") == "cora"
    assert approver_for(chart(), {"sales": None}, "ivy") == "cora"


def test_a_paused_head_is_skipped_and_the_co_ceo_goes_to_the_person() -> None:
    assert approver_for(chart(sam={"status": "paused"}), HEADS, "ivy") == "cora"
    assert approver_for(chart(), HEADS, "cora") is None
    no_ceo = chart(cora={"is_co_ceo": False})
    assert approver_for(no_ceo, HEADS, "sam") is None


def test_an_unknown_employee_is_refused() -> None:
    with pytest.raises(InvalidModelRequest):
        approver_for(chart(), HEADS, "nobody")


@pytest.mark.parametrize(
    ("current", "to", "reason", "error"),
    [
        ("claude-haiku", "gpt-9", "faster", "not a model"),
        ("claude-haiku", "claude-haiku", "faster", "already"),
        ("claude-haiku", "claude-sonnet", "   ", "say why"),
        ("claude-haiku", "claude-sonnet", "x" * 2001, "at most"),
    ],
)
def test_bad_requests(current: str, to: str, reason: str, error: str) -> None:
    with pytest.raises(InvalidModelRequest, match=error):
        check_request(current, to, reason, ALLOWED_MODELS)


def test_a_good_request_passes() -> None:
    check_request("claude-haiku", "claude-sonnet", "Long contracts need it.", ALLOWED_MODELS)


def test_who_may_decide() -> None:
    assert decide_refusal("sam", by_person=True, by_id="maria") is None
    assert decide_refusal(None, by_person=True, by_id="maria") is None
    assert decide_refusal("sam", by_person=False, by_id="sam") is None
    assert decide_refusal("sam", by_person=False, by_id="ivy") is not None
    assert decide_refusal(None, by_person=False, by_id="cora") is not None
