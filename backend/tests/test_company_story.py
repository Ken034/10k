import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from app.services import company_story_service as cs

_REAL_DB_READ = cs._db_read
_REAL_DB_WRITE = cs._db_write


@pytest.fixture(autouse=True)
def _isolated_cache(monkeypatch):
    monkeypatch.setattr(cs, "_memory", {})
    monkeypatch.setattr(cs, "_db_read", lambda ticker: None)
    monkeypatch.setattr(cs, "_db_write", lambda ticker, payload: None)


def test_milestones_one_per_year_sorted_and_capped():
    text = (
        "In 1998 the company was founded in a Shenzhen office by five engineers. "
        "In 1998 it also shipped its first messenger product to desktop users. "
        "By 2004 the firm completed its listing on the Hong Kong Stock Exchange. "
        "Short 2007 note. "
        "In 2011 the super-app launched and changed how China messages and pays. "
        "A sentence without any year at all should never become a milestone here."
    )
    items = cs.milestones_from_text(text, cap=2)
    assert [item["year"] for item in items] == [1998, 2004]
    assert items[0]["text"].startswith("In 1998 the company was founded")
    assert all(40 <= len(item["text"]) <= 260 for item in items)


def test_milestones_ignore_out_of_range_sentences():
    long_sentence = "In 2001 " + "word " * 80 + "ended."
    assert cs.milestones_from_text(long_sentence) == []
    assert cs.milestones_from_text("") == []


def test_milestones_skip_year_buried_in_comparison():
    text = (
        "The company sold 4.6 million shares at $22 each, raising more than $100 million, "
        "the largest IPO since Ford Motor Company's 1956 offering. "
        "In 1980 the company went public on the Nasdaq exchange at $22 per share."
    )
    items = cs.milestones_from_text(text)
    assert [item["year"] for item in items] == [1980]


def test_curated_fallback_when_wikipedia_unreachable(monkeypatch):
    monkeypatch.setattr(cs, "_fetch_wikipedia", lambda name: {})
    story = cs.get_company_story("AAPL", "Apple Inc.")
    assert story["source"] == "COMLB research notes"
    assert story["url"] is None
    assert story["intro"]
    years = [item["year"] for item in story["milestones"]]
    assert years == sorted(years)
    assert 1976 in years and 2007 in years


def test_wikipedia_payload_wins_over_curated(monkeypatch):
    wiki = {
        "source": "Wikipedia",
        "url": "https://en.wikipedia.org/wiki/IBM",
        "intro": "IBM is an American multinational technology company.",
        "paragraphs": ["Founded in 1911 in Endicott, New York."],
        "milestones": [{"year": 1911, "text": "Founded in 1911 as the Computing-Tabulating-Recording Company."}],
    }
    monkeypatch.setattr(cs, "_fetch_wikipedia", lambda name: wiki)
    story = cs.get_company_story("IBM", "IBM")
    assert story["source"] == "Wikipedia"
    assert story["milestones"] == wiki["milestones"]
    assert story["paragraphs"] == wiki["paragraphs"]


def test_curated_backbone_enriched_with_wikipedia_years(monkeypatch):
    wiki = {
        "source": "Wikipedia",
        "url": "https://en.wikipedia.org/wiki/Kweichow_Moutai",
        "intro": None,
        "paragraphs": [],
        "milestones": [
            {"year": 1951, "text": "The company was established 1951, and is a recognized brand of baijiu."},
            {"year": 1998, "text": "In 1998 the firm reorganised into a joint-stock limited company."},
            {"year": 2004, "text": "By 2004 production capacity had doubled across the Maotai town plants."},
        ],
    }
    monkeypatch.setattr(cs, "_fetch_wikipedia", lambda name: wiki)
    story = cs.get_company_story("600519.SS", "Kweichow Moutai")
    years = [item["year"] for item in story["milestones"]]
    assert years == sorted(years)
    assert 1951 in years and 1998 in years and 2004 in years and 2001 in years
    founding = next(item for item in story["milestones"] if item["year"] == 1951)
    assert founding["text"].startswith("State distillery established")


def test_curated_spine_keeps_slots_over_dense_wikipedia_years(monkeypatch):
    wiki = {
        "source": "Wikipedia",
        "url": "https://en.wikipedia.org/wiki/Apple_Inc.",
        "intro": None,
        "paragraphs": [],
        "milestones": [
            {"year": y, "text": f"In {y} the company shipped another product line across its growing range."}
            for y in range(1977, 1985)
        ],
    }
    monkeypatch.setattr(cs, "_fetch_wikipedia", lambda name: wiki)
    story = cs.get_company_story("AAPL", "Apple Inc.")
    years = [item["year"] for item in story["milestones"]]
    assert years == [1976, 1984, 1997, 2001, 2007, 2015, 2020, 2024]


def test_unknown_ticker_without_wikipedia_returns_empty(monkeypatch):
    monkeypatch.setattr(cs, "_fetch_wikipedia", lambda name: {})
    story = cs.get_company_story("ZZZZ", "Unknown Co.")
    assert story["milestones"] == []
    assert story["intro"] is None
    assert story["source"] is None


def test_memory_cache_serves_second_call(monkeypatch):
    monkeypatch.setattr(cs, "_fetch_wikipedia", lambda name: {})
    first = cs.get_company_story("JPM", "JPMorgan Chase")

    def _boom(name):
        raise AssertionError("network must not be touched on cache hit")

    monkeypatch.setattr(cs, "_fetch_wikipedia", _boom)
    assert cs.get_company_story("JPM", "JPMorgan Chase") is first


def test_sqlite_cache_roundtrip_and_ttl(tmp_path, monkeypatch):
    db = tmp_path / "story.db"
    monkeypatch.setattr(cs, "_get_db_url", lambda: f"sqlite:///{db}")
    monkeypatch.setattr(cs, "_is_postgres", lambda: False)
    payload = {"source": "test", "url": None, "intro": "x", "paragraphs": [], "milestones": []}
    _REAL_DB_WRITE("TEST", payload)
    assert _REAL_DB_READ("TEST") == payload

    stale = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=cs.STORY_TTL_DAYS + 1)
    conn = sqlite3.connect(str(db))
    conn.execute(
        "UPDATE company_story SET fetched_at = ? WHERE ticker = ?",
        (stale.isoformat(sep=" "), "TEST"),
    )
    conn.commit()
    conn.close()
    assert _REAL_DB_READ("TEST") is None


def test_db_read_survives_missing_database(monkeypatch):
    monkeypatch.setattr(cs, "_get_db_url", lambda: None)
    assert _REAL_DB_READ("AAPL") is None
    _REAL_DB_WRITE("AAPL", {})


def test_payload_json_serialisable(monkeypatch):
    monkeypatch.setattr(cs, "_fetch_wikipedia", lambda name: {})
    story = cs.get_company_story("0700.HK", "Tencent")
    assert json.loads(json.dumps(story))["milestones"][0]["year"] == 1998