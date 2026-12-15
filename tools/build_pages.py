"""Copy the map page into docs/ for GitHub Pages, with quakes.json taken from a real run.

Usage: python tools/build_pages.py [--endpoint http://localhost:4566] [--bucket terremoto-site]
It downloads quakes.json from the site bucket that the Lambda function wrote, so the
Pages copy is a recording of that run, not hand-made data.
"""
import argparse, os, shutil
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
NOTE = ("Grabación de una ejecución real de la función en LocalStack (no en AWS real). "
        "Datos: muestra grabada del USGS, 15 nov a 15 dic 2026. Mapa: Natural Earth (dominio público).")

ap = argparse.ArgumentParser()
ap.add_argument("--endpoint", default=os.environ.get("AWS_ENDPOINT_URL", "http://localhost:4566"))
ap.add_argument("--bucket", default="terremoto-site")
a = ap.parse_args()

docs = ROOT / "docs"
docs.mkdir(exist_ok=True)
for f in ["app.js", "style.css", "outline.json"]:
    shutil.copy(ROOT / "site" / f, docs / f)
html = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
html = html.replace('<script src="app.js"></script>',
                    f'<script>window.TERREMOTO_NOTE = {NOTE!r};</script>\n<script src="app.js"></script>')
(docs / "index.html").write_text(html, encoding="utf-8")
s3 = boto3.client("s3", endpoint_url=a.endpoint or None, region_name="us-east-1",
                  aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID", "test"),
                  aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY", "test"))
(docs / "quakes.json").write_bytes(s3.get_object(Bucket=a.bucket, Key="quakes.json")["Body"].read())
(docs / ".nojekyll").write_text("")
print("docs/ written from", a.endpoint, a.bucket)
