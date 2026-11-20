"""Who hears that someone is leaving. No I/O."""

from core_python.workforce.domain.offboarding import to_inform
from core_python.workforce.domain.org import Member


def company(**over: dict[str, object]) -> dict[str, Member]:
    base: dict[str, dict[str, object]] = {
        "cora": {"is_co_ceo": True},
        "sam": {"manager_id": "cora", "department_id": "sales"},  # head of sales
        "lee": {"manager_id": "sam", "department_id": "sales"},  # team lead
        "ivy": {"manager_id": "lee", "department_id": "sales"},
        "max": {"manager_id": "lee", "department_id": "sales"},
        "zoe": {"manager_id": "ivy", "department_id": "sales"},
        "mo": {"manager_id": "cora"},  # no department
        "ana": {"manager_id": "cora"},
    }
    for k, v in over.items():
        base[k] = {**base[k], **v}
    return {
        k: Member.model_validate({"employee_id": k, "name": k.title(), **v})
        for k, v in base.items()
    }


HEADS: dict[str, str | None] = {"sales": "sam"}


def test_reports_peers_then_leads_up_to_the_department_head() -> None:
    assert to_inform(company(), HEADS, "ivy") == ["zoe", "max", "lee", "sam"]


def test_without_a_department_the_leads_go_up_to_the_co_ceo() -> None:
    assert to_inform(company(), HEADS, "mo") == ["ana", "sam", "cora"]


def test_a_head_tells_its_team_and_the_co_ceo() -> None:
    assert to_inform(company(), HEADS, "sam") == ["lee", "ana", "mo", "cora"]


def test_the_co_ceo_tells_its_reports() -> None:
    assert to_inform(company(), HEADS, "cora") == ["ana", "mo", "sam"]


def test_paused_or_gone_people_are_not_told() -> None:
    people = company(max={"status": "paused"}, lee={"status": "offboarded"})
    assert to_inform(people, HEADS, "ivy") == ["zoe", "sam"]
