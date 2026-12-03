from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from rca_agents.models import (
    Defect,
    Incident,
    IncidentGroup,
    LogEntry,
    LogEvidence,
    LogLevel,
    ProbableCause,
    RCAReport,
    Severity,
)

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def incident(**overrides) -> Incident:
    """A valid incident. Tests change ONE field to prove its rule."""
    data = {
        "number": "INC0010001",
        "service": "payments-api",
        "severity": "critical",
        "short_description": "Checkout failing with 500 errors",
        "opened_at": T0,
    }
    data.update(overrides)
    return Incident(**data)


def log(level: str = "ERROR", minutes: int = 0) -> LogEntry:
    return LogEntry(
        timestamp=T0 + timedelta(minutes=minutes),
        service="payments-api",
        host="pay-01",
        level=level,
        message="db pool exhausted",
    )


# --- Incident -------------------------------------------------------------------


def test_valid_incident():
    i = incident()
    assert i.severity == Severity.CRITICAL


@pytest.mark.parametrize("bad_number", ["INC12", "inc0010001", "INC00100011", "CHG0010001"])
def test_incident_number_must_match_servicenow_format(bad_number):
    with pytest.raises(ValidationError, match="number"):
        incident(number=bad_number)


def test_incident_rejects_unknown_severity():
    with pytest.raises(ValidationError, match="severity"):
        incident(severity="kinda bad")


def test_incident_rejects_time_without_timezone():
    with pytest.raises(ValidationError, match="timezone"):
        incident(opened_at=datetime(2026, 12, 1, 9, 0))


def test_incident_rejects_misspelled_field():
    with pytest.raises(ValidationError, match="severty"):
        incident(severty="high")


# --- IncidentGroup --------------------------------------------------------------


def test_group_lists_each_service_once_and_finds_first_seen():
    group = IncidentGroup(
        group_id="G1",
        incidents=[
            incident(number="INC0010002", opened_at=T0 + timedelta(minutes=5)),
            incident(number="INC0010001", opened_at=T0),
        ],
    )
    assert group.services == {"payments-api"}
    assert group.first_seen == T0


def test_group_cannot_be_empty():
    with pytest.raises(ValidationError):
        IncidentGroup(group_id="G1", incidents=[])


# --- LogEvidence ----------------------------------------------------------------


def test_evidence_counts_only_errors():
    ev = LogEvidence(
        query="service=payments-api",
        window_start=T0,
        window_end=T0 + timedelta(hours=1),
        entries=[log("ERROR"), log("WARN"), log("ERROR", minutes=1)],
    )
    assert ev.error_count == 2


def test_evidence_window_cannot_run_backwards():
    with pytest.raises(ValidationError, match="window_end"):
        LogEvidence(query="q", window_start=T0, window_end=T0 - timedelta(minutes=1))


# --- RCAReport ------------------------------------------------------------------


def cause(confidence: float) -> ProbableCause:
    return ProbableCause(
        summary="DB connection pool exhausted after deploy",
        confidence=confidence,
        evidence=["pay-01 ERROR db pool exhausted"],
    )


def test_report_top_cause_is_highest_confidence():
    report = RCAReport(group_id="G1", causes=[cause(0.8), cause(0.3)])
    assert report.top_cause.confidence == 0.8


def test_report_rejects_unranked_causes():
    with pytest.raises(ValidationError, match="highest first"):
        RCAReport(group_id="G1", causes=[cause(0.3), cause(0.8)])


@pytest.mark.parametrize("bad", [-0.1, 1.5])
def test_confidence_must_be_between_0_and_1(bad):
    with pytest.raises(ValidationError, match="confidence"):
        cause(bad)


def test_cause_must_cite_evidence():
    with pytest.raises(ValidationError, match="evidence"):
        ProbableCause(summary="It is probably the database", confidence=0.9, evidence=[])


# --- Defect ---------------------------------------------------------------------


def test_new_defect_has_no_id_until_rally_assigns_one():
    d = Defect(
        title="Checkout 500s: DB pool exhausted",
        description="See linked incidents.",
        severity=Severity.CRITICAL,
        linked_incidents=["INC0010001", "INC0010002"],
    )
    assert d.defect_id is None


def test_defect_id_must_match_rally_format():
    with pytest.raises(ValidationError, match="defect_id"):
        Defect(
            defect_id="BUG-1",
            title="Checkout 500s: DB pool exhausted",
            description="x",
            severity="high",
            linked_incidents=["INC0010001"],
        )


def test_log_level_values_match_splunk_style():
    assert [lvl.value for lvl in LogLevel] == ["DEBUG", "INFO", "WARN", "ERROR"]
