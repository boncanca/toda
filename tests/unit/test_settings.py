from config.settings import Settings


def test_settings_read_environment(monkeypatch) -> None:
    monkeypatch.setenv("TODA_APP_NAME", "Local test")
    assert Settings().app_name == "Local test"
