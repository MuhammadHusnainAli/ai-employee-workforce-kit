"""Inputs and outputs of the WeeklyReview workflow and its activities (pydantic, through
Temporal). The workflow passes ids and people; the stored rows hold the facts and answers."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from core_python.collaboration.domain.review import Person


class ReviewInput(BaseModel):
    tenant_id: str
    review_id: str
    since: datetime
    until: datetime


class CaseInput(BaseModel):
    inp: ReviewInput
    person: Person


class LeadInput(BaseModel):
    inp: ReviewInput
    person: Person
    #: Everyone in the review, by id (to find the lead).
    people: dict[str, Person]


class StatusInput(BaseModel):
    inp: ReviewInput
    status: str
    people: int = -1


class FinishInput(BaseModel):
    inp: ReviewInput
    people: list[Person]


class FailInput(BaseModel):
    inp: ReviewInput
    error: str
