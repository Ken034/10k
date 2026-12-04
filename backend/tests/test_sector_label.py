"""Report headers must show a real sector, not the bank/industrial template split."""
import pytest

from app.services.peer_universe import sector_label


@pytest.mark.parametrize(
    "sic,bucket,expected",
    [
        ("3571", "regular", "Technology"),      # Apple: electronic computers
        ("6020", "regular", "Financials"),      # JPMorgan: commercial bank
        ("6311", "regular", "Financials"),      # life insurance
        ("8011", "regular", "Healthcare"),
        ("2834", "regular", "Healthcare"),      # pharmaceuticals, inside the 2800s
        ("1311", "regular", "Energy"),
        ("5734", "regular", "Consumer"),
        (None, "banking", "Financials"),
        (None, "insurance", "Financials"),
        (None, "regular", "Industrials"),
        ("9999", "regular", "Industrials"),
    ],
)
def test_sic_and_bucket_mapping(sic, bucket, expected):
    assert sector_label(sic=sic, sector_bucket=bucket) == expected


def test_known_industry_text_maps_to_group():
    assert sector_label(industry="半导体") == "Technology"


def test_unmapped_industry_text_passes_through():
    assert sector_label(industry="Communication Services") == "Communication Services"


def test_template_bucket_tokens_are_never_shown_verbatim():
    assert sector_label(industry="industrial") == "Industrials"
    assert sector_label(industry="bank") == "Financials"
    assert sector_label(industry="regular") == "Industrials"


def test_long_industry_text_is_truncated():
    assert len(sector_label(industry="x" * 120)) == 40


def test_us_report_meta_carries_label():
    from app.services.report_service import build_us_report

    report = build_us_report(
        ticker="AAPL",
        name="Apple Inc.",
        exchange="US",
        sector_bucket="regular",
        metrics_map={},
        quote={},
        trading_currency="USD",
        reporting_currency="USD",
        fx_to_trading=None,
        sic="3571",
    )

    assert report["meta"]["sector_label"] == "Technology"
    assert report["meta"]["sector"] == "industrial"
