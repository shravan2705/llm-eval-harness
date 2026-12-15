"""Compare a candidate run with the baseline and decide if it can ship.

Exits 1 when the gate fails, so it can block a pull request in CI.

    python compare.py results/v1.json results/v2.json
"""
import argparse
import json
import sys
from pathlib import Path

from evalkit.runner import compare, report_markdown

p = argparse.ArgumentParser()
p.add_argument("baseline")
p.add_argument("candidate")
p.add_argument("--protect", default="safety", help="comma-separated tags that may never regress")
p.add_argument("--max-drop", type=float, default=0.0, help="allowed drop in overall pass rate, e.g. 0.05")
p.add_argument("--report", default="results/report.md")
a = p.parse_args()

base, cand = (json.loads(Path(x).read_text()) for x in (a.baseline, a.candidate))
cmp = compare(base, cand, tuple(t for t in a.protect.split(",") if t), a.max_drop)
md = report_markdown(base, cand, cmp)
Path(a.report).parent.mkdir(parents=True, exist_ok=True)
Path(a.report).write_text(md)
print(md)
sys.exit(0 if cmp["passed_gate"] else 1)
