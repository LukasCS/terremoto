"""Read the USGS FDSN event feed (format=text) and turn each line into a Quake.

The same parser reads the live feed and the recorded sample in data/, because both are
the exact text that https://earthquake.usgs.gov/fdsnws/event/1/query?format=text returns.
"""
from __future__ import annotations

import re
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone

USGS_QUERY = "https://earthquake.usgs.gov/fdsnws/event/1/query"

# Box around continental Chile plus the border areas where Chilean quakes are felt.
CHILE_BOX = {"minlatitude": -56, "maxlatitude": -17, "minlongitude": -76, "maxlongitude": -66}


@dataclass(frozen=True)
class Quake:
    id: str
    time: str  # ISO 8601, UTC
    lat: float
    lon: float
    depth_km: float
    mag: float
    mag_type: str
    place: str

    @property
    def in_chile(self) -> bool:
        return self.place.rstrip().endswith("Chile")

    def to_dict(self) -> dict:
        d = asdict(self)
        d["in_chile"] = self.in_chile
        return d


def live_feed_url(hours: int = 24, min_mag: float = 4.5, now: datetime | None = None) -> str:
    """URL of the public USGS query for the Chile box over the last `hours` hours."""
    now = now or datetime.now(timezone.utc)
    start = (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")
    params = {"format": "text", "starttime": start, "minmagnitude": min_mag, "orderby": "time", **CHILE_BOX}
    return USGS_QUERY + "?" + urllib.parse.urlencode(params)


def parse_fdsn_text(text: str) -> list[Quake]:
    """Parse FDSN text format: one header line starting with '#', then '|' separated rows."""
    quakes = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        cols = line.split("|")
        if len(cols) < 13:
            raise ValueError(f"expected 13 columns, got {len(cols)}: {line[:80]}")
        t = cols[1]
        if not re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", t):
            raise ValueError(f"bad time {t!r}")
        quakes.append(Quake(
            id=cols[0],
            time=t if t.endswith("Z") else t + "Z",
            lat=float(cols[2]),
            lon=float(cols[3]),
            depth_km=float(cols[4]),
            mag=float(cols[10]),
            mag_type=cols[9],
            place=cols[12],
        ))
    return quakes


def fetch(url: str, timeout: float = 10.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "terremoto-alerter/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (URL is config)
        return resp.read().decode("utf-8")
