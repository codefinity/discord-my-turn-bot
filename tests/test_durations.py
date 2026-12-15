"""Reading the times the moderator types."""

from datetime import timedelta

import pytest

from bot.core.domain.errors import InvalidSessionTime
from bot.core.domain.turn_session import clean_session_time, parse_duration


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("5", timedelta(minutes=5)),
        (" 5 ", timedelta(minutes=5)),
        ("05", timedelta(minutes=5)),
        ("1:30", timedelta(minutes=1, seconds=30)),
        ("0:45", timedelta(seconds=45)),
        ("10:05", timedelta(minutes=10, seconds=5)),
        ("240", timedelta(hours=4)),
    ],
)
def test_parses_minutes_or_minutes_and_seconds(raw, expected):
    assert parse_duration(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["", "  ", "abc", "1.5", "-5", "+5", ":30", "1:", "1:3", "1:300", "1:60", "1:30:00", "5m", "12345", "５"],
)
def test_refuses_anything_else(raw):
    assert parse_duration(raw) is None


@pytest.mark.parametrize("raw", ["2", "30", "240", "4:00"])
def test_session_time_accepts_2_to_240_minutes(raw):
    assert clean_session_time(raw) == parse_duration(raw)


@pytest.mark.parametrize("raw", ["0", "1", "1:59", "241", "240:01", "soon"])
def test_session_time_refuses_anything_outside_2_to_240_minutes(raw):
    with pytest.raises(InvalidSessionTime):
        clean_session_time(raw)
