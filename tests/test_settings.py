"""Reading the settings from .env."""

from pathlib import Path

import pytest

import main


@pytest.fixture(autouse=True)
def no_env_file(monkeypatch):
    # Keep a real .env in the project folder out of the tests.
    monkeypatch.setattr(main, "load_dotenv", lambda: None)


def test_reads_the_token_and_defaults_the_database_path(monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", " secret-token ")
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    assert main.load_settings() == main.Settings(token="secret-token", database_path=Path("bot.db"))


def test_reads_the_database_path(monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "secret-token")
    monkeypatch.setenv("DATABASE_PATH", "/opt/myturnbot/bot.db")
    assert main.load_settings().database_path == Path("/opt/myturnbot/bot.db")


@pytest.mark.parametrize("token", ["", "   "])
def test_stops_without_a_token(monkeypatch, token):
    monkeypatch.setenv("DISCORD_TOKEN", token)
    with pytest.raises(SystemExit, match="DISCORD_TOKEN is not set"):
        main.load_settings()
