from datetime import UTC, datetime

from apps.evaluation.procurement import deadline_state

NOW = datetime(2026, 12, 22, 16, tzinfo=UTC)


def test_deadline_precision():
    assert deadline_state("2026-12-21", NOW, "Africa/Accra") == "expired"
    assert deadline_state("22-Dec-2026", NOW, "Africa/Accra") == "today_unknown_time"
    assert deadline_state("2026-12-22T16:00:00Z", NOW, "Africa/Accra") == "expired"
    assert deadline_state("2026-12-22T17:00:00Z", NOW, "Africa/Accra") == "future"
    assert deadline_state("2026-12-22T17:00:00", NOW, "Africa/Accra") == "unknown"
    assert deadline_state("2026-12-23", NOW, "Africa/Accra") == "date_only"
