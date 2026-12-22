import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from apps.opportunities.models import Opportunity
from database.session import make_engine, make_session_factory
from routes.console import main


def test_migrate_and_unique_source_records(tmp_path, monkeypatch) -> None:
    url = f"sqlite:///{tmp_path / 'toda.sqlite3'}"
    monkeypatch.setenv("TODA_DATABASE_URL", url)
    main(["migrate"])
    main(["migrate"])
    engine = make_engine(url)
    try:
        assert "opportunities" in inspect(engine).get_table_names()
        with make_session_factory(engine)() as session:
            record = {
                "source": "fixture",
                "external_id": "one",
                "title": "Test opportunity",
                "source_url": "https://example.org/opportunity",
            }
            session.add(Opportunity(**record))
            session.commit()
            session.add(Opportunity(**record))
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
    finally:
        engine.dispose()
