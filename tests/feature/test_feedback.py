import json

from sqlalchemy import func, select

from apps.evaluation.models import FeedbackEvent
from database.session import make_engine, make_session_factory
from routes.console import main


def test_feedback_and_unknown_outcomes(tmp_path, monkeypatch, capsys):
    url = f"sqlite:///{tmp_path / 'toda.sqlite3'}"
    monkeypatch.setenv("TODA_DATABASE_URL", url)
    monkeypatch.setenv("TODA_SOURCES_FILE", str(tmp_path / "sources.json"))
    main(["migrate"])
    main(
        [
            "sources",
            "add",
            "procurement",
            "--name",
            "world-bank-ghana",
            "--location",
            "https://example.org/procurement",
        ]
    )
    main(
        [
            "sources",
            "collect",
            "world-bank-ghana",
            "--fixture",
            "tests/fixtures/procurement_sample.json",
        ]
    )
    capsys.readouterr()
    main(["evaluate", "--goal", "tests/fixtures/procurement_goal.json", "--fixture"])
    run = json.loads(capsys.readouterr().out)
    run_id = str(run["run_id"])
    decision_id = str(run["review"][0]["decision_id"])
    excluded_id = str(run["excluded"][0]["decision_id"])
    main(["feedback", "metrics", run_id])
    unknown = json.loads(capsys.readouterr().out)
    assert unknown["precision_among_judged"] is None
    assert unknown["top_unjudged"] == 1
    main(["feedback", "record", decision_id, "--judgment", "accepted"])
    main(["feedback", "record", decision_id, "--outcome", "pending"])
    main(["feedback", "record", excluded_id, "--judgment", "accepted"])
    capsys.readouterr()
    main(["feedback", "metrics", run_id])
    measured = json.loads(capsys.readouterr().out)
    assert measured["precision_among_judged"] == 1
    assert measured["judgment_coverage"] == 1
    assert measured["outcomes"]["success"] == 0
    assert measured["outcomes"]["pending"] == 1
    assert measured["known_accepted_outside_top"] == [int(excluded_id)]
    main(["feedback", "record", decision_id, "--judgment", "rejected"])
    capsys.readouterr()
    main(["feedback", "metrics", run_id])
    assert json.loads(capsys.readouterr().out)["precision_among_judged"] == 0
    engine = make_engine(url)
    try:
        with make_session_factory(engine)() as session:
            assert session.scalar(select(func.count()).select_from(FeedbackEvent)) == 4
    finally:
        engine.dispose()
