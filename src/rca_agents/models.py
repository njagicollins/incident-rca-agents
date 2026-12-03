"""Data models: the standard "forms" for everything that flows through the workflow.

Incident -> IncidentGroup -> LogEvidence -> RCAReport -> Defect
"""

from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class RCAModel(BaseModel):
    """Base for all our models: reject unknown fields (catches typos early)."""

    model_config = ConfigDict(extra="forbid")


# --- Dropdown menus ----------------------------------------------------------


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MODERATE = "moderate"
    LOW = "low"


class LogLevel(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARN = "WARN"
    ERROR = "ERROR"


# --- 1. Intake: one ServiceNow incident ---------------------------------------


class Incident(RCAModel):
    number: str = Field(pattern=r"^INC\d{7}$", examples=["INC0010001"])
    service: str = Field(min_length=1)
    severity: Severity
    short_description: str = Field(min_length=5, max_length=160)
    description: str = ""
    opened_at: AwareDatetime


# --- 2. Grouping: incidents that share one root cause --------------------------


class IncidentGroup(RCAModel):
    group_id: str
    incidents: list[Incident] = Field(min_length=1)

    @property
    def services(self) -> set[str]:
        return {i.service for i in self.incidents}

    @property
    def first_seen(self) -> AwareDatetime:
        return min(i.opened_at for i in self.incidents)


# --- 3. Logs: what Splunk returns ----------------------------------------------


class LogEntry(RCAModel):
    timestamp: AwareDatetime
    service: str
    host: str
    level: LogLevel
    message: str
    trace_id: str | None = None


class LogEvidence(RCAModel):
    query: str
    window_start: AwareDatetime
    window_end: AwareDatetime
    entries: list[LogEntry] = []

    @model_validator(mode="after")
    def _window_must_move_forward(self) -> "LogEvidence":
        if self.window_end <= self.window_start:
            raise ValueError("window_end must be after window_start")
        return self

    @property
    def error_count(self) -> int:
        return sum(1 for e in self.entries if e.level == LogLevel.ERROR)


# --- 4. Diagnosis: the RCA agent's report --------------------------------------


class ProbableCause(RCAModel):
    summary: str = Field(min_length=10)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[str] = Field(min_length=1)


class RCAReport(RCAModel):
    group_id: str
    causes: list[ProbableCause] = Field(min_length=1)

    @model_validator(mode="after")
    def _causes_ranked_highest_first(self) -> "RCAReport":
        scores = [c.confidence for c in self.causes]
        if scores != sorted(scores, reverse=True):
            raise ValueError("causes must be ordered by confidence, highest first")
        return self

    @property
    def top_cause(self) -> ProbableCause:
        return self.causes[0]


# --- 6. Referral: the Rally defect ---------------------------------------------


class Defect(RCAModel):
    defect_id: str | None = Field(default=None, pattern=r"^DE\d+$")
    title: str = Field(min_length=10, max_length=120)
    description: str
    severity: Severity
    linked_incidents: list[str] = Field(min_length=1)
