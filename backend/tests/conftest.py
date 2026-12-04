import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def _stub_company_story(monkeypatch):
    """Report tests must never hit Wikipedia or the shared cache database."""
    from app.services import report_service

    monkeypatch.setattr(
        report_service,
        "get_company_story",
        lambda ticker, name: {
            "source": "test",
            "url": None,
            "intro": f"{name} builds test products.",
            "paragraphs": [],
            "milestones": [{"year": 2000, "text": "Test milestone sentence for the year 2000."}],
        },
    )