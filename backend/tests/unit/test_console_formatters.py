from app.console.formatters import kind_label, outcome_tone, run_label
from app.console.session import SessionRuns
from app.console.theme import NAV_GROUPS


def test_outcome_tones_match_known_outcomes() -> None:
    assert outcome_tone("confirmed") == "ok"
    assert outcome_tone("likely") == "info"
    assert outcome_tone("inconclusive") == "warn"
    assert outcome_tone("insufficient_data") == "crit"


def test_kind_label_distinguishes_fact_and_derived() -> None:
    assert kind_label("direct") == "Fact"
    assert kind_label("derived") == "Derived"


def test_session_runs_keep_newest_first() -> None:
    store = SessionRuns()
    store.add({"outcome": "likely", "request": {"incident_id": "IP-01-A"}})
    store.add({"outcome": "inconclusive", "request": {"incident_id": "IP-05"}})
    assert len(store) == 2
    assert store.get(0)["request"]["incident_id"] == "IP-05"
    assert run_label(0, store.get(0) or {}) == "1. IP-05 · inconclusive"
    assert store.get(9) is None


def test_nav_groups_cover_existing_pages() -> None:
    keys = [item[0] for _group, items in NAV_GROUPS for item in items]
    assert keys == [
        "overview",
        "new",
        "investigations",
        "evidence",
        "knowledge",
        "evaluation",
        "observability",
        "settings",
    ]
