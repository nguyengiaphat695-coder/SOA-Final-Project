"""Date filters for the Order and Payment admin summaries."""
from datetime import date, datetime, time, timedelta, timezone

from .errors import ApiError

VIETNAM = timezone(timedelta(hours=7))


def report_period(date_from: date | None = None, date_to: date | None = None) -> dict:
    if (date_from and date_to and date_from > date_to) or date_to == date.max:
        raise ApiError(422, "INVALID_REPORT_PERIOD", "Khoảng ngày báo cáo không hợp lệ")
    return {
        "start": datetime.combine(date_from, time.min, VIETNAM) if date_from else None,
        "end": datetime.combine(date_to + timedelta(days=1), time.min, VIETNAM) if date_to else None,
    }
