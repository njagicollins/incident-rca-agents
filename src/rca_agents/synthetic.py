"""Synthetic data: made-up incidents and Splunk logs with hidden root causes planted inside.

Run:  python -m rca_agents.synthetic
Writes data/incidents.json, data/logs.json and data/ground_truth.json (the answer key).
"""

import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

from rca_agents.data_loader import DATA_DIR
from rca_agents.models import Incident, LogEntry, LogLevel, Severity

DAY_START = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)

# Each storyline = ONE hidden root cause behind MANY incidents.
STORYLINES = {
    "db-pool-exhausted": {
        "start": DAY_START + timedelta(hours=1),  # 09:00 UTC: a bad deploy
        "incident_count": 12,
        "services": ["payments-api", "checkout-web"],
        "severities": [Severity.CRITICAL, Severity.HIGH],
        "titles": [
            "Checkout failing with 500 errors",
            "Customers cannot complete payment",
            "Payment requests timing out",
            "Orders stuck at payment step",
            "Checkout page shows 'something went wrong'",
        ],
        "clue": (
            "payments-api",
            LogLevel.INFO,
            "Deployed payments-api v2.4.0 (db.pool_size 50 -> 5)",
        ),
        "errors": [
            ("payments-api", "Timeout waiting for DB connection from pool (pool_size=5)"),
            ("payments-api", "Connection is not available, request timed out after 30000ms"),
            ("checkout-web", "Upstream payments-api returned 503 Service Unavailable"),
        ],
    },
    "auth-cert-expired": {
        "start": DAY_START + timedelta(hours=6),  # 14:00 UTC: a certificate expires
        "incident_count": 5,
        "services": ["auth-service", "mobile-app"],
        "severities": [Severity.HIGH, Severity.CRITICAL],
        "titles": [
            "Users unable to log in",
            "Login fails with SSL handshake error",
            "Mobile app login spinner never finishes",
        ],
        "clue": (
            "auth-service",
            LogLevel.WARN,
            "TLS certificate for auth.internal.example expires today",
        ),
        "errors": [
            ("auth-service", "SSLHandshakeException: certificate has expired"),
            ("mobile-app", "Login request failed: upstream auth-service TLS error"),
        ],
    },
}

# Unrelated one-off incidents: noise that grouping must NOT merge with anything.
ONE_OFFS = [
    ("search-service", Severity.MODERATE, "Search results slow for some users", 2),
    ("reporting", Severity.LOW, "Monthly sales report export fails for one user", 4),
    ("notifications", Severity.MODERATE, "Order confirmation emails delayed", 7),
    ("inventory-api", Severity.LOW, "Stock count wrong for one product", 8),
]

HEALTHY_MESSAGES = [
    "GET /health 200 OK",
    "Request completed in 120ms",
    "Cache refreshed",
    "Scheduled job finished",
]


def _log(rng: random.Random, when, service, level, message) -> LogEntry:
    return LogEntry(
        timestamp=when,
        service=service,
        host=f"{service}-{rng.randint(1, 3):02d}",
        level=level,
        message=message,
        trace_id=f"{rng.getrandbits(64):016x}",
    )


def generate(seed: int = 42) -> tuple[list[Incident], list[LogEntry], dict[str, str]]:
    """Build incidents, logs and the answer key. Same seed -> exactly the same data."""
    rng = random.Random(seed)
    drafts = []  # (opened_at, service, severity, title, storyline), numbered later
    logs = []

    for story, s in STORYLINES.items():
        service, level, message = s["clue"]
        logs.append(_log(rng, s["start"], service, level, message))  # the clue

        for minute in range(5, 120):  # errors keep firing for ~2 hours
            for _ in range(rng.randint(1, 3)):
                service, message = rng.choice(s["errors"])
                when = s["start"] + timedelta(minutes=minute, seconds=rng.randint(0, 59))
                logs.append(_log(rng, when, service, LogLevel.ERROR, message))

        for _ in range(s["incident_count"]):  # users notice and raise tickets
            opened = s["start"] + timedelta(minutes=rng.randint(7, 90))
            service = rng.choice(s["services"])
            severity = rng.choice(s["severities"])
            title = rng.choice(s["titles"])
            drafts.append((opened, service, severity, title, story))

    for service, severity, title, hour in ONE_OFFS:
        opened = DAY_START + timedelta(hours=hour, minutes=rng.randint(0, 59))
        drafts.append((opened, service, severity, title, "one-off"))

    all_services = sorted({d[1] for d in drafts})
    for minute in range(0, 12 * 60, 3):  # healthy background traffic all day
        when = DAY_START + timedelta(minutes=minute)
        service = rng.choice(all_services)
        logs.append(_log(rng, when, service, LogLevel.INFO, rng.choice(HEALTHY_MESSAGES)))

    # Number incidents in the order they were opened, like ServiceNow does.
    incidents, truth = [], {}
    for n, (opened, service, severity, title, story) in enumerate(sorted(drafts), start=10001):
        incident = Incident(
            number=f"INC{n:07d}",
            service=service,
            severity=severity,
            short_description=title,
            opened_at=opened,
        )
        incidents.append(incident)
        truth[incident.number] = story

    logs.sort(key=lambda e: e.timestamp)
    return incidents, logs, truth


def _write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def write(out_dir: Path = DATA_DIR, seed: int = 42) -> None:
    incidents, logs, truth = generate(seed)
    out_dir.mkdir(exist_ok=True)
    _write_json(out_dir / "incidents.json", [i.model_dump(mode="json") for i in incidents])
    _write_json(out_dir / "logs.json", [e.model_dump(mode="json") for e in logs])
    _write_json(out_dir / "ground_truth.json", truth)
    print(f"Wrote {len(incidents)} incidents and {len(logs)} log lines to {out_dir}/")


if __name__ == "__main__":
    write()
