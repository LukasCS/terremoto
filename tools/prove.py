"""Measures again every number the README states.

    python tools/prove.py

1. Runs the offline tests and prints how many passed.
2. Runs tools/see_it_run.py (LocalStack, Terraform, two invocations, the website and
   the EventBridge schedule) and prints the timings it measured.
Exit code 0 means both passed.
"""
from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(cmd: list[str], env_path: bool = False) -> tuple[int, str]:
    env = None
    if env_path:
        import os
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env)
    out = proc.stdout + proc.stderr
    print(out)
    return proc.returncode, out


def main() -> int:
    code_t, out_t = run([sys.executable, "-m", "pytest", "-q"], env_path=True)
    tests = re.search(r"(\d+) passed", out_t)
    t0 = time.monotonic()
    code_s, out_s = run([sys.executable, str(ROOT / "tools" / "see_it_run.py")] + sys.argv[1:])
    total = time.monotonic() - t0

    def detail(name: str) -> str:
        m = re.search(r"PASS  " + re.escape(name) + r"  (.*)", out_s)
        return m.group(1) if m else "n/a"

    passes = len(re.findall(r"^PASS ", out_s, re.M))
    fails = len(re.findall(r"^FAIL ", out_s, re.M))
    print("offline tests passed:        ", tests.group(1) if tests else "n/a")
    print("end-to-end checks passed:    ", f"{passes} of {passes + fails}")
    print("terraform apply:             ", detail("terraform apply against LocalStack"))
    print("first run counts:            ", detail("first run reads all 22 quakes"))
    print("first run (12 alerts) took:  ", detail("first run alerts on the 12 quakes in Chile"))
    print("schedule fired by itself:    ", detail("EventBridge schedule fires the function by itself"))
    print(f"whole check:                  {total:.1f} s")
    return code_t or code_s


if __name__ == "__main__":
    sys.exit(main())
