"""Data model for a Promise Graph and the Continuity Mirror's input and output."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

ThreadKind = Literal["support", "commitment", "liability", "final", "dream"]
AnchorKind = Literal["group_cover", "personal_cover", "savings", "credit_life"]
Period = Literal["month", "year"]


class Thread(BaseModel):
    """One promise: someone or something that relies on the user."""

    id: str = Field(min_length=1, max_length=64)
    kind: ThreadKind
    label: str = Field(min_length=1, max_length=80)
    who: Optional[str] = Field(default=None, max_length=60)
    # support / commitment: a recurring amount
    amount: float = Field(default=0, ge=0, le=1e9)
    period: Period = "year"
    years: float = Field(default=0, ge=0, le=60)
    # liability: the balance still owed, and who else is liable for it
    outstanding: float = Field(default=0, ge=0, le=1e10)
    co_borrower: Optional[str] = Field(default=None, max_length=60)
    # the user's own words this thread came from (shown when a story fact is tapped)
    source: Optional[str] = Field(default=None, max_length=600)


class Anchor(BaseModel):
    """Existing protection the user chooses to count."""

    id: str = Field(min_length=1, max_length=64)
    kind: AnchorKind
    label: str = Field(min_length=1, max_length=80)
    amount: float = Field(default=0, ge=0, le=1e10)
    linked_thread_id: Optional[str] = None  # credit_life: the loan it repays
    ends_on_job_change: bool = False  # group_cover: usually True


class Assumptions(BaseModel):
    inflation_pct: float = Field(default=6.0, ge=0, le=20)
    return_pct: float = Field(default=7.0, ge=0, le=20)


class Scenario(BaseModel):
    job_switch: bool = False


class Graph(BaseModel):
    owner: str = Field(default="You", max_length=60)
    threads: list[Thread] = Field(default_factory=list, max_length=40)
    anchors: list[Anchor] = Field(default_factory=list, max_length=20)


class MirrorRequest(BaseModel):
    graph: Graph
    assumptions: Assumptions = Assumptions()
    scenario: Scenario = Scenario()


class ThreadResult(BaseModel):
    id: str
    label: str
    kind: ThreadKind
    need: float
    held: float
    gap: float
    held_fraction: float
    explain: str


class MirrorResult(BaseModel):
    engine_version: str
    status: Literal["held", "gap", "empty"]
    total_need: float
    total_held: float
    gap: float
    gap_low: float
    gap_high: float
    anchors_counted: float
    anchors_unused: float
    threads: list[ThreadResult]
    excluded: list[str]
    notes: list[str]
