"""Calendar boundaries shared by the two date-filtered UC28 APIs."""
from datetime import date, datetime, timezone

import pytest

from bookstore_shared.errors import ApiError
from bookstore_shared.reporting import report_period


def test_dates_include_both_vietnamese_calendar_days():
    bounds = report_period(date(2026, 12, 1), date(2026, 12, 2))
    assert bounds["start"].astimezone(timezone.utc) == datetime(2026, 11, 30, 17, tzinfo=timezone.utc)
    assert bounds["end"].astimezone(timezone.utc) == datetime(2026, 12, 2, 17, tzinfo=timezone.utc)


def test_optional_bounds():
    assert report_period() == {"start": None, "end": None}
    assert report_period(date_from=date(2026, 12, 2))["end"] is None
    assert report_period(date_to=date(2026, 12, 2))["start"] is None


def test_reject_inverted_or_overflowing_dates():
    for start, end in ((date(2026, 12, 3), date(2026, 12, 2)), (None, date.max)):
        with pytest.raises(ApiError) as rejected:
            report_period(start, end)
        assert rejected.value.code == "INVALID_REPORT_PERIOD"
