"""Salaries: the weekly figure and what a salary may be."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from core_python.workforce.domain.pay import Salary, weekly_usd


@pytest.mark.parametrize(
    ("amount", "period", "week"),
    [
        ("12.50", "hour", "500.00"),
        ("26000", "year", "500.00"),
        ("100000", "year", "1923.08"),  # rounded half up to cents
        ("0.01", "year", "0.00"),
    ],
)
def test_weekly_salary(amount: str, period: str, week: str) -> None:
    assert weekly_usd(Decimal(amount), period) == Decimal(week)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "bad",
    [
        {"amount_usd": "0", "period": "hour"},
        {"amount_usd": "-5", "period": "year"},
        {"amount_usd": "10.001", "period": "hour"},
        {"amount_usd": "10", "period": "month"},
        {"amount_usd": "20000000", "period": "year"},
    ],
)
def test_bad_salaries_are_refused(bad: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        Salary.model_validate(bad)
