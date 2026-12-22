# Terremoto

A serverless alerter for earthquakes in Chile. Every few minutes an EventBridge schedule
runs a Lambda function that reads the USGS earthquake feed, writes an alert with a short
Spanish summary for each new quake in Chile, remembers what it already sent, and publishes
the list for a map page served from S3. Built with Terraform.

**Stand-in:** every run here was against [LocalStack](https://github.com/localstack/localstack)
4.0.3 (community) in Docker, not against real AWS. The Terraform and the function code are
the code that would run on AWS; only the endpoint changes (`-var endpoint=...`, empty for AWS).

**Data:** the checks use a recorded public sample, so every run gives the same numbers: 30 days
of the USGS FDSN feed for the Chile region (2026-11-15 to 2026-12-15, magnitude 4.5 and up,
22 quakes, 12 of them in Chile), saved to `data/` and read by the function from an S3 bucket.
With no `feed_url` set, the function asks the live USGS feed for the last 24 hours instead;
that path was run once on the laptop (`tools/live_feed.py`, see Measured).

**Paid service not wired in:** the summary step sits behind one small interface
(`src/terremoto/summarizer.py`). It has three versions: a template (the default), a free
local model through Ollama (run, see below), and Amazon Bedrock. The Bedrock version is
written but not wired in and was never called; it needs `BEDROCK_MODEL_ID` and a real account.

**See it:** https://lukascs.github.io/terremoto/ (the map page with the data of a real run; the
same page is `docs/index.html`).

## How it works

```
EventBridge rate(5 minutes) -> Lambda terremoto-alerter (Python 3.12)
    reads feed (USGS FDSN text, https:// or s3://)
    new quake in Chile, magnitude >= 4.5?  -> summarizer -> s3://terremoto-state/alerts/<id>.json
    remembers sent ids                     -> s3://terremoto-state/state/seen.json
    writes the map data                    -> s3://terremoto-site/quakes.json
S3 website terremoto-site: index.html + app.js + outline.json (plain SVG map, no tile server)
```

The function's IAM role can read the feed bucket, read and write the state bucket and write
only `quakes.json` in the site bucket. A CloudFront distribution is in the Terraform behind
`enable_cloudfront` (off by default); it is for real AWS and was not applied here.

## Run it

Needs Docker, Terraform >= 1.5 and Python 3.10+.

```
pip install -r requirements.txt
python tools/see_it_run.py           # exit code 0 means every check passed
python tools/see_it_run.py --down    # the same, then destroy the stack and stop LocalStack
```

It starts LocalStack, uploads the recorded sample, runs `terraform apply`, invokes the
function twice, opens the map page from the S3 website, checks the EventBridge target, then
deletes `quakes.json` and waits for the schedule to run the function by itself.

Tests without Docker: `PYTHONPATH=src python -m pytest -q`.

### The summary step on a free local model

Put the model file at `models/model.gguf` first (it is not in the repository), then:

```
docker run -d --name terremoto-ollama -p 11434:11434 -v $PWD/models:/models ollama/ollama:0.12.6
docker exec terremoto-ollama ollama create qwen2.5:3b -f /models/Modelfile   # Qwen2.5 3B Q4_K_M GGUF
python tools/ollama_run.py
```

On Docker Desktop (Windows, macOS) with Ollama on the host, add
`--ollama-host http://host.docker.internal:11434`.

`tools/ollama_run.py` re-applies the stack with `summarizer=ollama` and a 900 s timeout,
invokes the deployed function once and saves the result to `data/ollama-run.json`. The model
file came from Docker Hub (`ai/qwen2.5:3B-Q4_K_M`, Apache 2.0), because the Ollama model
registry could not be reached from the workspace.

## Measured

From a clean start (no LocalStack container, no Terraform state), `python tools/prove.py`
on 2026-12-15, Linux container with 4 CPUs:

- 14 of 14 offline tests passed; 11 of 11 end-to-end checks passed.
- `terraform apply` of 15 resources: 14.0 s.
- First invocation: 22 quakes read, 12 in Chile, 12 alerts written, 732 ms including the cold start.
- Second invocation: 0 repeat alerts.
- The schedule (`rate(1 minute)` in the check) rewrote `quakes.json` 55 s after it was deleted.
- Whole check: 78.9 s.

From `python tools/ollama_run.py` on the same day:

- The deployed function wrote 12 summaries with Qwen2.5 3B in 529.3 s, 44.1 s per summary, on CPU only.
- Each of the 12 summaries added something the data does not say, such as "no damage
  reported" (12 of 12), "today" for an older quake (6 of 12) or "Richter scale" (5 of 12),
  and one placed Camiña in the wrong region. The prompt forbids inventing damage, so this is
  the model ignoring it. That is why the template stays the default.

Tested with Python 3.13.18 (function on the Python 3.12 Lambda image), boto3 1.45.0,
Terraform 1.9.8, AWS provider 5.80.0, LocalStack 4.0.3, Ollama 0.12.6.

### The same checks on a Windows laptop, 2026-12-15

Windows 11, Intel Core Ultra 9 275HX, NVIDIA RTX 5090 Laptop GPU, Docker Desktop 29.9.2,
Python 3.13.15, Terraform 1.17.3, LocalStack 4.0.3.

- `PYTHONPATH=src python -m pytest -q`: 14 passed. `python tools/see_it_run.py`: 11 of 11.
- `terraform apply` 26.1 s; first invocation 2,200 ms with the cold start; the schedule rewrote
  `quakes.json` 40 s after it was deleted.
- **Live USGS feed** (`python tools/live_feed.py`, 14:47 UTC): the deployed function asked the
  USGS FDSN service itself and read 1 quake in the region box for the last 24 hours, a magnitude
  4.6 at 97 km WSW of Abra Pampa, Argentina, so 0 were in Chile and 0 alerts were written
  (2,018 ms). A direct query to the USGS service for the same window returned the same single
  quake. The result is in `data/live-run.json`.
- **The local model on the GPU** (`python tools/ollama_run.py --ollama-host
  http://host.docker.internal:11434 --out data/ollama-run-gpu.json`, Ollama 0.40.18 on the host):
  12 summaries from the same Qwen2.5 3B file in 15.4 s, 1.3 s per summary, against 529.3 s and
  44.1 s per summary on the cloud CPU: 34 times faster. The quality problem stayed: 12 of 12
  summaries still say there was no damage and 12 of 12 mention a tsunami, neither of which is in
  the data, and one turns "WSW of Ovalle" into "oeste-sureste". The template stays the default.

## Not run yet

- Against real AWS: not run yet. Nothing was created in any AWS account.
- Amazon Bedrock: not wired in, never called.
- CloudFront: written, not applied (LocalStack community does not offer it).

## Data and sources

- Earthquakes: U.S. Geological Survey, FDSN event web service (public domain), recorded
  sample in `data/`.
- Map outline: Natural Earth 1:50m countries (public domain), through the `world-atlas`
  2.0.2 package, reduced to Chile, Argentina, Bolivia and Peru in `site/outline.json`.
- Alert levels (informativo, aviso, alerta at magnitude below 5, 5 and up, 6 and up) are this
  app's own rule, not an official scale.

## Screenshots

![Map served by localstack s3](shots/01-map-served-by-localstack-s3.png)

![Pages copy chile only](shots/02-pages-copy-chile-only.png)

![All quakes in the region](shots/03-all-quakes-in-the-region.png)

![Magnitude 5 and up](shots/04-magnitude-5-and-up.png)
