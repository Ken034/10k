from datetime import date, datetime, timedelta

from app.services import failure_story_service, feed_service

NOW = datetime(2026, 12, 11, 12, 0, 0)


def _item(item_id, item_type, tags, age_days=0, is_today=False):
    return {
        "id": item_id,
        "type": item_type,
        "tags": tags,
        "published_at": (NOW - timedelta(days=age_days)).isoformat() + "Z",
        "meta": {"is_today": is_today},
    }


def test_interest_chips_map_to_expected_tags():
    assert feed_service.INTEREST_BY_ID["fraud"]["tags"] == ["category:fraud"]
    assert feed_service.INTEREST_BY_ID["retail"]["tags"] == ["category:retail"]
    assert feed_service.INTEREST_BY_ID["founder"]["tags"] == ["category:founder", "type:founder"]
    assert feed_service.INTEREST_BY_ID["deep-value"]["tags"] == ["type:screen"]
    assert feed_service.INTEREST_BY_ID["filings"]["tags"] == ["type:filing"]
    assert len(feed_service.INTEREST_CHIPS) == 5


def test_affinity_weights_chips_and_decays_clicks():
    events = [
        {"event_type": "click", "tags": ["category:retail"], "created_at": NOW - timedelta(days=14)},
        {"event_type": "bogus", "tags": ["category:fraud"], "created_at": NOW},
    ]
    affinity = feed_service.compute_affinity(events, ["fraud"], now=NOW)
    assert set(affinity) == {"category:retail", "category:fraud"}
    # Half-life of 14 days halves the 2.5 click weight; the unknown event is skipped.
    assert abs(affinity["category:retail"] - 1.25) < 1e-6
    assert affinity["category:fraud"] == 3.0
    assert affinity["category:fraud"] == feed_service.INTEREST_BY_ID["fraud"]["tags"].count("category:fraud") * 3.0


def test_rank_prefers_matching_tags_then_falls_back_to_exploration():
    items = [
        _item("story:fraud", "story", ["type:story", "category:fraud"]),
        _item("story:retail", "story", ["type:story", "category:retail"]),
        _item("story:energy", "story", ["type:story", "category:energy"]),
        _item("report:one", "report", ["type:report", "market:US"]),
    ]
    affinity = feed_service.compute_affinity([], ["fraud"], now=NOW)
    page, total = feed_service.rank_items(
        items, affinity, now=NOW, limit=4, exploration_ratio=0.0
    )
    assert total == 4
    assert page[0]["id"] == "story:fraud"

    explored, _ = feed_service.rank_items(
        items, affinity, now=NOW, limit=4, exploration_ratio=0.25
    )
    # Every fourth slot is reserved for an item whose tags are mostly unseen.
    assert explored[3]["id"] in {"story:energy", "report:one"}


def test_rank_dedupes_seen_and_keeps_offsets_stable():
    items = [
        _item(f"story:{index}", "story", ["type:story", "category:retail"]) for index in range(6)
    ]
    page1, total = feed_service.rank_items(
        items, {}, seen_ids=["story:0"], now=NOW, limit=3, offset=0
    )
    page2, total2 = feed_service.rank_items(
        items, {}, seen_ids=["story:0"], now=NOW, limit=3, offset=3
    )
    assert total == total2 == 5
    assert len(page1) == 3 and len(page2) == 2
    ids = [item["id"] for item in page1 + page2]
    assert len(ids) == len(set(ids)) == 5
    assert "story:0" not in ids


def test_cold_start_round_robins_every_content_type():
    items = [
        _item("story:0", "story", []),
        _item("story:1", "story", []),
        _item("article:0", "article", []),
        _item("founder:0", "founder", []),
        _item("screen:0", "screen", []),
        _item("filing:0", "filing", []),
        _item("report:0", "report", []),
    ]
    page, total = feed_service.rank_items(items, {}, now=NOW, limit=6, offset=0)
    assert total == 7
    assert [item["type"] for item in page[:6]] == [
        "story",
        "article",
        "founder",
        "screen",
        "filing",
        "report",
    ]


def test_cursor_round_trip_and_garbage():
    cursor = feed_service.encode_cursor(12, NOW)
    offset, snapshot = feed_service.decode_cursor(cursor)
    assert offset == 12 and snapshot == NOW
    assert feed_service.decode_cursor(";;;not-base64;;;") == (0, None)
    assert feed_service.decode_cursor(None) == (0, None)


def test_daily_story_is_deterministic_and_rotates():
    stories = failure_story_service.all_stories()
    assert len(stories) == 20
    first = failure_story_service.today_story(date(2026, 12, 11))
    assert first == failure_story_service.today_story(date(2026, 12, 11))
    assert first["story"]["slug"] in {story["slug"] for story in stories}
    slugs = {
        failure_story_service.today_story(date(2026, 12, 1) + timedelta(days=n))["story"]["slug"]
        for n in range(20)
    }
    assert len(slugs) == 20
