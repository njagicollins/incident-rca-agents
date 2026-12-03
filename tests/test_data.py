from collections import Counter
from datetime import timedelta

import pytest

from rca_agents.data_loader import load_ground_truth, load_incidents, load_logs
from rca_agents.models import LogLevel
from rca_agents.synthetic import generate, write


@pytest.fixture
def data_dir(tmp_path):
    """Generate a fresh copy of the synthetic data into a temporary folder."""
    write(out_dir=tmp_path)
    return tmp_path


def test_files_load_back_through_the_models(data_dir):
    assert len(load_incidents(data_dir)) == 21
    assert len(load_logs(data_dir)) == 700


def test_same_seed_gives_identical_data():
    assert generate(seed=42) == generate(seed=42)


def test_different_seed_gives_different_data():
    assert generate(seed=1) != generate(seed=2)


def test_answer_key_covers_every_incident(data_dir):
    numbers = {i.number for i in load_incidents(data_dir)}
    assert set(load_ground_truth(data_dir)) == numbers


def test_planted_storylines_have_expected_sizes(data_dir):
    counts = Counter(load_ground_truth(data_dir).values())
    assert counts == {"db-pool-exhausted": 12, "auth-cert-expired": 5, "one-off": 4}


def test_incident_numbers_follow_time_order(data_dir):
    incidents = load_incidents(data_dir)
    assert incidents == sorted(incidents, key=lambda i: i.opened_at)


def test_root_cause_clue_is_in_the_logs(data_dir):
    messages = [e.message for e in load_logs(data_dir)]
    assert any("pool_size 50 -> 5" in m for m in messages)


def test_every_storyline_incident_has_errors_shortly_before_it(data_dir):
    """The detective must always have evidence: errors from the same service in the 15 min before."""
    logs = load_logs(data_dir)
    truth = load_ground_truth(data_dir)
    for inc in load_incidents(data_dir):
        if truth[inc.number] == "one-off":
            continue
        window_start = inc.opened_at - timedelta(minutes=15)
        assert any(
            e.level == LogLevel.ERROR
            and e.service == inc.service
            and window_start <= e.timestamp <= inc.opened_at
            for e in logs
        ), f"no evidence for {inc.number}"


def test_missing_file_explains_how_to_fix_it(tmp_path):
    with pytest.raises(FileNotFoundError, match="python -m rca_agents.synthetic"):
        load_incidents(tmp_path)
