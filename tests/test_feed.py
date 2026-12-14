from datetime import datetime, timezone

import pytest
from conftest import SAMPLE
from terremoto.feed import live_feed_url, parse_fdsn_text


def test_parses_every_row_of_the_recorded_sample():
    quakes = parse_fdsn_text(SAMPLE.read_text(encoding="utf-8"))
    assert len(quakes) == 22
    assert sum(q.in_chile for q in quakes) == 12
    first = quakes[0]
    assert first.id == "us7000u63p" and first.mag == 4.6 and first.lat == -30.6321
    assert first.time == "2026-12-14T08:49:49.409Z"


def test_largest_quake_in_sample():
    quakes = parse_fdsn_text(SAMPLE.read_text(encoding="utf-8"))
    top = max(quakes, key=lambda q: q.mag)
    assert (top.id, top.mag, top.in_chile) == ("us6000ue1h", 5.2, False)


def test_rejects_short_rows():
    with pytest.raises(ValueError):
        parse_fdsn_text("a|b|c")


def test_live_url_asks_usgs_for_the_chile_box():
    url = live_feed_url(hours=24, now=datetime(2026, 12, 15, 12, tzinfo=timezone.utc))
    assert url.startswith("https://earthquake.usgs.gov/fdsnws/event/1/query?format=text")
    assert "starttime=2026-12-14T12%3A00%3A00" in url and "minlatitude=-56" in url
