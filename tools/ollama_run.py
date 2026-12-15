"""Runs the deployed function on LocalStack with the summary step on a free local model.

    docker run -d --name terremoto-ollama -p 11434:11434 ollama/ollama:0.12.6
    # load a model named qwen2.5:3b into it (see README), then:
    python tools/ollama_run.py

It re-applies the Terraform with SUMMARIZER=ollama, OLLAMA_HOST pointing from the Lambda
container to the host, and a longer function timeout, clears the seen-state, invokes the
function once, prints every summary and the time taken, and writes data/ollama-run.json (or --out).
At the end it applies the default (template) settings again.
Run tools/see_it_run.py first so LocalStack and the sample feed are in place.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import boto3
from botocore.config import Config

os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="us-east-1")
ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "http://localhost:4566"
INFRA = ROOT / "infra"
BASE = ["-var", f"endpoint={ENDPOINT}", "-var", "feed_url=s3://terremoto-feed/sample.txt",
        "-var", "schedule=rate(1 minute)"]


def apply(*extra: str) -> float:
    t0 = time.time()
    subprocess.run(["terraform", "apply", "-auto-approve", "-input=false", *BASE, *extra],
                   cwd=INFRA, check=True, capture_output=True, text=True)
    return time.time() - t0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ollama-host", default="http://172.17.0.1:11434",
                    help="address of Ollama as seen from the Lambda container (Docker bridge gateway)")
    ap.add_argument("--model", default="qwen2.5:3b")
    ap.add_argument("--out", default="data/ollama-run.json", help="where to save the summaries, relative to the repo")
    args = ap.parse_args()

    apply("-var", "summarizer=ollama", "-var", f"ollama_host={args.ollama_host}",
          "-var", f"ollama_model={args.model}", "-var", "lambda_timeout=900")
    out = json.loads(subprocess.run(["terraform", "output", "-json"], cwd=INFRA, check=True,
                                    capture_output=True, text=True).stdout)
    fn, state = out["function_name"]["value"], out["state_bucket"]["value"]
    s3 = boto3.client("s3", endpoint_url=ENDPOINT)
    lam = boto3.client("lambda", endpoint_url=ENDPOINT, config=Config(read_timeout=960, retries={"max_attempts": 0}))
    for obj in s3.list_objects_v2(Bucket=state).get("Contents", []):
        s3.delete_object(Bucket=state, Key=obj["Key"])
    events = boto3.client("events", endpoint_url=ENDPOINT)
    rule = out["schedule_rule"]["value"]
    events.disable_rule(Name=rule)  # keep the schedule from running a second copy meanwhile

    t0 = time.time()
    resp = lam.invoke(FunctionName=fn)
    took = time.time() - t0
    result = json.loads(resp["Payload"].read())
    alerts = []
    for obj in sorted(s3.list_objects_v2(Bucket=state, Prefix="alerts/").get("Contents", []), key=lambda o: o["Key"]):
        alerts.append(json.loads(s3.get_object(Bucket=state, Key=obj["Key"])["Body"].read()))
    for a in alerts:
        print(f"{a.get('id')}  M{a.get('mag')}  {a.get('place')}\n  {a.get('summary')}\n")
    ok = resp.get("FunctionError") is None and result.get("new_alerts") == 12 and all(
        a.get("summarizer") == "ollama" for a in alerts)
    print(json.dumps(result))
    print(f"one invocation, {len(alerts)} summaries from {args.model}: {took:.1f} s "
          f"({took / max(len(alerts), 1):.1f} s per summary)")
    (ROOT / args.out).write_text(json.dumps(
        {"model": args.model, "seconds": round(took, 1), "result": result, "alerts": alerts},
        indent=1, ensure_ascii=False), encoding="utf-8")
    apply()
    print("PASS" if ok else "FAIL", " function ran with the local model and wrote 12 alerts")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
