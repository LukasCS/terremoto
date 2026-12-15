"""One command that deploys Terremoto to LocalStack and checks that it really works.

    python tools/see_it_run.py            # start LocalStack in Docker, deploy, check, leave it running
    python tools/see_it_run.py --down     # also destroy the stack and stop LocalStack at the end

Needs: Docker, Terraform >= 1.5, Python 3.10+ with boto3. Exit code 0 means every check passed.
Each check prints PASS or FAIL. Nothing here talks to real AWS: every call goes to LocalStack.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "http://localhost:4566"
SAMPLE = ROOT / "data" / "usgs-chile-2026-11-15_2026-12-15.txt"
CONTAINER = "terremoto-localstack"
LOCALSTACK_IMAGE = "localstack/localstack:4.0"
# LocalStack pulls the Lambda runtime from public.ecr.aws by default. The same AWS image is
# published on Docker Hub; this mapping uses that copy (useful where ECR is not reachable).
RUNTIME_MAP = '{"python3.12":"amazon/aws-lambda-python:3.12"}'

os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="us-east-1")
failures = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global failures
    print(f"{'PASS' if ok else 'FAIL'}  {name}{('  ' + detail) if detail else ''}", flush=True)
    failures += 0 if ok else 1


def sh(*cmd: str, cwd: Path | None = None) -> str:
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout


def localstack_up() -> None:
    try:
        urllib.request.urlopen(ENDPOINT + "/_localstack/health", timeout=2)
        print("LocalStack already running on", ENDPOINT)
        return
    except Exception:
        pass
    subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)
    sh("docker", "run", "-d", "--name", CONTAINER, "-p", "4566:4566",
       "-v", "/var/run/docker.sock:/var/run/docker.sock",
       "-e", "SERVICES=lambda,s3,events,iam,sts,logs",
       "-e", f"LAMBDA_RUNTIME_IMAGE_MAPPING={RUNTIME_MAP}", LOCALSTACK_IMAGE)
    for _ in range(60):
        try:
            h = json.load(urllib.request.urlopen(ENDPOINT + "/_localstack/health", timeout=2))
            if h["services"].get("lambda") in ("available", "running"):
                return
        except Exception:
            pass
        time.sleep(2)
    raise SystemExit("LocalStack did not become healthy in 120 s")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--down", action="store_true", help="destroy the stack and stop LocalStack at the end")
    ap.add_argument("--skip-schedule", action="store_true", help="skip the wait for EventBridge to fire")
    args = ap.parse_args()

    for tool in ("docker", "terraform"):
        check(f"{tool} is installed", shutil.which(tool) is not None)
    if failures:
        return 1

    localstack_up()
    s3 = boto3.client("s3", endpoint_url=ENDPOINT)
    lam = boto3.client("lambda", endpoint_url=ENDPOINT)
    events = boto3.client("events", endpoint_url=ENDPOINT)

    # The recorded USGS sample goes into a bucket; the function reads it from there.
    if "terremoto-feed" not in [b["Name"] for b in s3.list_buckets()["Buckets"]]:
        s3.create_bucket(Bucket="terremoto-feed")
    s3.upload_file(str(SAMPLE), "terremoto-feed", "sample.txt")

    infra = ROOT / "infra"
    tfvars = ["-var", f"endpoint={ENDPOINT}", "-var", "feed_url=s3://terremoto-feed/sample.txt",
              "-var", "schedule=rate(1 minute)"]
    sh("terraform", "init", "-input=false", cwd=infra)
    t0 = time.time()
    sh("terraform", "apply", "-auto-approve", "-input=false", *tfvars, cwd=infra)
    check("terraform apply against LocalStack", True, f"{time.time() - t0:.1f} s")
    out = json.loads(sh("terraform", "output", "-json", cwd=infra))
    fn, site, state = out["function_name"]["value"], out["site_bucket"]["value"], out["state_bucket"]["value"]

    # Start from an empty state so the run is the same every time.
    for obj in s3.list_objects_v2(Bucket=state).get("Contents", []):
        s3.delete_object(Bucket=state, Key=obj["Key"])

    t0 = time.time()
    r1 = json.loads(lam.invoke(FunctionName=fn)["Payload"].read())
    first_ms = (time.time() - t0) * 1000
    check("first run reads all 22 quakes", r1.get("total") == 22, json.dumps({k: r1.get(k) for k in ("total", "in_chile")}))
    check("first run alerts on the 12 quakes in Chile", r1.get("new_alerts") == 12, f"{first_ms:.0f} ms")
    alert = json.loads(s3.get_object(Bucket=state, Key="alerts/us7000u609.json")["Body"].read())
    check("alert has a Spanish summary", alert["summary"].startswith("Sismo de magnitud 4,6"), alert["summary"][:70] + "...")

    r2 = json.loads(lam.invoke(FunctionName=fn)["Payload"].read())
    check("second run sends no repeat alerts", r2.get("new_alerts") == 0, f"new_alerts={r2.get('new_alerts')}")

    host = f"{site}.s3-website.localhost.localstack.cloud:4566"
    req = urllib.request.Request("http://127.0.0.1:4566/", headers={"Host": host})
    html = urllib.request.urlopen(req, timeout=5).read().decode()
    check("map page is served from the S3 website", "<svg id=\"map\"" in html)
    req = urllib.request.Request("http://127.0.0.1:4566/quakes.json", headers={"Host": host})
    page = json.loads(urllib.request.urlopen(req, timeout=5).read())
    check("quakes.json on the website lists 22 quakes, 12 with summaries",
          page["count"] == 22 and sum("summary" in q for q in page["quakes"]) == 12)

    targets = events.list_targets_by_rule(Rule=out["schedule_rule"]["value"])["Targets"]
    check("EventBridge rule targets the function", any(t["Arn"].endswith(":function:" + fn) for t in targets))

    if not args.skip_schedule:
        s3.delete_object(Bucket=site, Key="quakes.json")
        t0 = time.time()
        seen = False
        while time.time() - t0 < 150:
            try:
                s3.head_object(Bucket=site, Key="quakes.json")
                seen = True
                break
            except Exception:
                time.sleep(5)
        check("EventBridge schedule fires the function by itself", seen,
              f"quakes.json rewritten {time.time() - t0:.0f} s after it was deleted" if seen else "not within 150 s")

    if args.down:
        sh("terraform", "destroy", "-auto-approve", "-input=false", *tfvars, cwd=infra)
        subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)
        print("stack destroyed, LocalStack stopped")
    else:
        print(f"Map: http://{host}/  (LocalStack left running; use --down to remove)")

    print("ALL CHECKS PASSED" if failures == 0 else f"{failures} CHECK(S) FAILED")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
