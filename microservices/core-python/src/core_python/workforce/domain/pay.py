"""Salaries: what an employee is paid, and what that comes to in a week. No I/O.

The salary is the bar an employee's work has to clear each week, not a budget: the real model
cost of its runs is reported beside it and never stops it working.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Period = Literal["hour", "year"]
HOURS_PER_WEEK = 40
WEEKS_PER_YEAR = 52
CENT = Decimal("0.01")


class Salary(BaseModel):
    amount_usd: Decimal = Field(gt=0, le=Decimal("10000000"), decimal_places=2)
    period: Period

    @field_validator("amount_usd")
    @classmethod
    def _cents(cls, v: Decimal) -> Decimal:
        return v.quantize(CENT)

    def weekly_usd(self) -> Decimal:
        return weekly_usd(self.amount_usd, self.period)


def weekly_usd(amount_usd: Decimal, period: Period) -> Decimal:
    """40 hours a week, or a year's pay over 52 weeks, rounded to cents."""
    week = amount_usd * HOURS_PER_WEEK if period == "hour" else amount_usd / WEEKS_PER_YEAR
    return week.quantize(CENT, rounding=ROUND_HALF_UP)
