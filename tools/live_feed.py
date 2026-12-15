"""Runs the deployed function once against the live USGS feed (the last 24 hours), not the recorded sample.

    python tools/see_it_run.py        # first, so LocalStack and the stack are in place
    python tools/live_feed.py

It re-applies the Terraform with an empty feed_url (the function then asks the USGS FDSN service itself),
clears the seen-state, invokes the function once, saves the result and the alerts to data/live-run.json,
and applies the recorded-sample settings again at the end.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import boto3

os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="us-east-1")
ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "http://localhost:4566"
INFRA = ROOT / "infra"
SAMPLE = ["-var", f"endpoint={ENDPOINT}", "-var", "feed_url=s3://terremoto-feed/sample.txt",
          "-var", "schedule=rate(1 minute)"]
LIVE = ["-var", f"endpoint={ENDPOINT}", "-var", "feed_url=", "-var", "schedule=rate(5 minutes)"]


def tf(*args: str) -> str:
    return subprocess.run(["terraform", *args], cwd=INFRA, check=True, capture_output=True, text=True).stdout


def main() -> int:
    t0 = time.time()
    tf("apply", "-auto-approve", "-input=false", *LIVE)
    apply_s = time.time() - t0
    out = json.loads(tf("output", "-json"))
    fn, state, rule = out["function_name"]["value"], out["state_bucket"]["value"], out["schedule_rule"]["value"]
    s3 = boto3.client("s3", endpoint_url=ENDPOINT)
    lam = boto3.client("lambda", endpoint_url=ENDPOINT)
    boto3.client("events", endpoint_url=ENDPOINT).disable_rule(Name=rule)
    for obj in s3.list_objects_v2(Bucket=state).get("Contents", []):
        s3.delete_object(Bucket=state, Key=obj["Key"])
    t1 = time.time()
    resp = lam.invoke(FunctionName=fn)
    result = json.loads(resp["Payload"].read())
    invoke_ms = (time.time() - t1) * 1000
    alerts = []
    for obj in s3.list_objects_v2(Bucket=state, Prefix="alerts/").get("Contents", []):
        alerts.append(json.loads(s3.get_object(Bucket=state, Key=obj["Key"])["Body"].read()))
    record = {"run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "feed": "live USGS FDSN, last 24 h",
              "function_error": resp.get("FunctionError"), "result": result, "invoke_ms": round(invoke_ms),
              "apply_s": round(apply_s, 1), "alerts": alerts}
    (ROOT / "data" / "live-run.json").write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: record[k] for k in ("run_at_utc", "function_error", "result", "invoke_ms", "apply_s")}, ensure_ascii=False))
    for a in alerts:
        print("-", a.get("summary", "")[:160])
    tf("apply", "-auto-approve", "-input=false", *SAMPLE)
    ok = not resp.get("FunctionError") and isinstance(result.get("total"), int)
    print("LIVE FEED RUN OK" if ok else "LIVE FEED RUN FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
