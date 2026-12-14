import os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
SAMPLE = ROOT / "data" / "usgs-chile-2026-11-15_2026-12-15.txt"
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
