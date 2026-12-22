from datetime import datetime

import pytest

from app import dates


@pytest.fixture(autouse=True)
def monday_morning(monkeypatch):
    """Every test runs at 10:00 IST on Monday 21 December 2026."""
    monkeypatch.setattr(dates, "now", lambda: datetime(2026, 12, 21, 10, 0, tzinfo=dates.IST))
