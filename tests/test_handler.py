import json

import boto3
from conftest import SAMPLE
from moto import mock_aws
from terremoto.handler import run


def setup_buckets():
    s3 = boto3.client("s3", region_name="us-east-1")
    for b in ("site", "state", "feed"):
        s3.create_bucket(Bucket=b)
    s3.put_object(Bucket="feed", Key="sample.txt", Body=SAMPLE.read_bytes())
    return s3


@mock_aws
def test_first_run_alerts_on_chile_quakes_and_second_run_is_quiet():
    s3 = setup_buckets()
    r1 = run("s3://feed/sample.txt", "site", "state", 4.5)
    assert r1 == {**r1, "total": 22, "in_chile": 12, "new_alerts": 12}
    page = json.loads(s3.get_object(Bucket="site", Key="quakes.json")["Body"].read())
    assert page["count"] == 22 and sum("summary" in q for q in page["quakes"]) == 12
    r2 = run("s3://feed/sample.txt", "site", "state", 4.5)
    assert r2["new_alerts"] == 0
    page2 = json.loads(s3.get_object(Bucket="site", Key="quakes.json")["Body"].read())
    assert sum("summary" in q for q in page2["quakes"]) == 12  # summaries kept between runs


@mock_aws
def test_threshold():
    setup_buckets()
    assert run("s3://feed/sample.txt", "site", "state", 5.0)["alert_ids"] == ["us6000ug9m", "us6000uc1x"]
