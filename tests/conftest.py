import os
import tempfile
from datetime import datetime

import pytest

# Importing app.main makes a server with its own database: not the one of the developer.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/unused.db"

from app import dates


@pytest.fixture(autouse=True)
def monday_morning(monkeypatch):
    """Every test runs at 10:00 IST on Monday 21 December 2026."""
    monkeypatch.setattr(dates, "now", lambda: datetime(2026, 12, 21, 10, 0, tzinfo=dates.IST))
