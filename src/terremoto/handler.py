"""AWS Lambda entry point. EventBridge calls it on a schedule.

Each run:
1. reads the seismic feed (the live USGS query, or FEED_URL if set),
2. finds quakes in Chile that it has not alerted on before (state kept in S3),
3. writes a plain-Spanish summary for each new one,
4. writes quakes.json to the website bucket, which the map page reads.

Nothing here knows about LocalStack: boto3 reads the endpoint from the standard
AWS_ENDPOINT_URL variable, which LocalStack sets and real AWS does not.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import boto3

from .feed import fetch, live_feed_url, parse_fdsn_text
from .summarizer import get_summarizer, level

SEEN_KEY = "state/seen.json"


def _s3():
    return boto3.client("s3")


def read_feed(url: str) -> str:
    if url.startswith("s3://"):
        bucket, key = url[5:].split("/", 1)
        return _s3().get_object(Bucket=bucket, Key=key)["Body"].read().decode("utf-8")
    return fetch(url)


def load_seen(bucket: str) -> set[str]:
    s3 = _s3()
    try:
        body = s3.get_object(Bucket=bucket, Key=SEEN_KEY)["Body"].read()
    except s3.exceptions.NoSuchKey:
        return set()
    return set(json.loads(body))


def run(feed_url: str, site_bucket: str, state_bucket: str, min_alert_mag: float, summarizer=None) -> dict:
    summarizer = summarizer or get_summarizer()
    quakes = parse_fdsn_text(read_feed(feed_url))
    seen = load_seen(state_bucket)
    s3 = _s3()

    new_alerts = []
    for q in quakes:
        if q.in_chile and q.mag >= min_alert_mag and q.id not in seen:
            alert = {**q.to_dict(), "level": level(q.mag), "summary": summarizer.summarize(q),
                     "summarizer": summarizer.name}
            s3.put_object(Bucket=state_bucket, Key=f"alerts/{q.id}.json",
                          Body=json.dumps(alert, ensure_ascii=False).encode(), ContentType="application/json")
            new_alerts.append(alert)
            seen.add(q.id)

    # Summaries already written in earlier runs are kept, so the map always has text.
    alerts_by_id = {}
    for q in quakes:
        if q.id in seen:
            try:
                obj = s3.get_object(Bucket=state_bucket, Key=f"alerts/{q.id}.json")
                alerts_by_id[q.id] = json.loads(obj["Body"].read())
            except s3.exceptions.NoSuchKey:
                pass

    page = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "feed": feed_url,
        "summarizer": summarizer.name,
        "count": len(quakes),
        "quakes": [
            {**q.to_dict(), **({k: alerts_by_id[q.id][k] for k in ("level", "summary")} if q.id in alerts_by_id else {})}
            for q in quakes
        ],
    }
    s3.put_object(Bucket=site_bucket, Key="quakes.json",
                  Body=json.dumps(page, ensure_ascii=False).encode(), ContentType="application/json")
    s3.put_object(Bucket=state_bucket, Key=SEEN_KEY, Body=json.dumps(sorted(seen)).encode(),
                  ContentType="application/json")
    return {"total": len(quakes), "in_chile": sum(q.in_chile for q in quakes), "new_alerts": len(new_alerts),
            "alert_ids": [a["id"] for a in new_alerts]}


def lambda_handler(event, context):
    result = run(
        feed_url=os.environ.get("FEED_URL") or live_feed_url(),
        site_bucket=os.environ["SITE_BUCKET"],
        state_bucket=os.environ["STATE_BUCKET"],
        min_alert_mag=float(os.environ.get("MIN_ALERT_MAG", "4.5")),
    )
    print(json.dumps(result))
    return result
