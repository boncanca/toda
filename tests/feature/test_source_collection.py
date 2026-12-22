import json
from pathlib import Path

import pytest
from sqlalchemy import func, select

from apps.sources import collection
from apps.sources.models import CollectionRun, SourceRecord, SourceVersion
from apps.sources.registry import Source
from database.session import make_engine, make_session_factory
from routes.console import main


@pytest.fixture
def store(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'db.sqlite3'}"
    monkeypatch.setenv("TODA_DATABASE_URL", url)
    monkeypatch.setenv("TODA_SOURCES_FILE", str(tmp_path / "sources.json"))
    main(["migrate"])
    main(["migrate"])
    engine = make_engine(url)
    try:
        yield make_session_factory(engine)
    finally:
        engine.dispose()


def test_replay_amendment_failure_and_fixture_scope(store, tmp_path, capsys):
    main(["sources", "add", "procurement", "--location", "https://example.org/records"])
    data = json.loads(Path("tests/fixtures/procurement_sample.json").read_text())
    fixture = tmp_path / "sample.json"
    fixture.write_text(json.dumps(data))
    args = ["sources", "collect", "procurement", "--fixture", str(fixture)]
    capsys.readouterr()
    main(args)
    assert json.loads(capsys.readouterr().out)["created"] == 3
    main(args)
    assert json.loads(capsys.readouterr().out)["unchanged"] == 3
    data["data"][0]["deadline_date"] = "2099-02-01"
    fixture.write_text(json.dumps(data))
    main(args)
    assert json.loads(capsys.readouterr().out)["changed"] == 1
    with store() as session:
        assert session.scalar(select(func.count()).select_from(SourceRecord)) == 3
        assert session.scalar(select(func.count()).select_from(SourceVersion)) == 4

    fixture.write_text("bad json")
    with pytest.raises(SystemExit):
        main(args)
    assert json.loads(capsys.readouterr().out)["status"] == "failed"
    main(["sources", "records", "procurement", "--fixture"])
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 3 and all(row["stale"] for row in rows)
    main(["sources", "records", "procurement"])
    assert json.loads(capsys.readouterr().out) == []
    main(["sources", "history", "procurement", "sample-cms", "--fixture"])
    history = json.loads(capsys.readouterr().out)
    assert [x["version"] for x in history] == [1, 2]
    assert history[0]["payload"]["deadline_date"] == "2099-01-31"
    assert history[1]["payload"]["deadline_date"] == "2099-02-01"


def test_live_collection_does_not_delete_unseen_records(store, monkeypatch):
    source = Source(name="web", kind="http", location="https://example.org/api")
    monkeypatch.setattr(
        collection,
        "preview",
        lambda *_: [{"id": 1, "title": "First"}, {"id": 2, "title": "Second"}],
    )
    collection.collect(store, source)
    monkeypatch.setattr(collection, "preview", lambda *_: [{"id": 2, "title": "Second"}])
    collection.collect(store, source)
    with store() as session:
        records = collection.list_records(session, source, "live")
        assert [(r["external_id"], r["stale"]) for r in records] == [("1", True), ("2", False)]


def test_conflicting_duplicate_batch_preserves_previous_records(store, monkeypatch):
    source = Source(name="web", kind="http", location="https://example.org/api")
    monkeypatch.setattr(
        collection,
        "preview",
        lambda *_: [{"id": 1, "title": "First"}, {"id": 1, "title": "Different"}],
    )
    run = collection.collect(store, source)
    assert run.status == "failed"
    with store() as session:
        assert session.scalar(select(func.count()).select_from(SourceRecord)) == 0
        assert session.scalar(select(func.count()).select_from(CollectionRun)) == 1


def test_source_change_isolated(store, monkeypatch):
    monkeypatch.setattr(collection, "preview", lambda *_: [{"id": 1, "title": "Same ID"}])
    first = Source(name="web", kind="http", location="https://example.org/one")
    second = Source(name="web", kind="http", location="https://example.org/two")
    collection.collect(store, first)
    collection.collect(store, second)
    with store() as session:
        assert session.scalar(select(func.count()).select_from(SourceRecord)) == 2
