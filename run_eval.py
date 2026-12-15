"""Run the test suite against one prompt version and save the results.

    python run_eval.py --target v1                 # offline bot + heuristic judge
    python run_eval.py --target v2 --live          # Claude answers, Claude judges
"""
import argparse
import json
from pathlib import Path

from evalkit.graders import ClaudeJudge, OfflineJudge
from evalkit.runner import load_cases, run_suite
from evalkit.targets import get_target

p = argparse.ArgumentParser()
p.add_argument("--target", default="v1", choices=["v1", "v2", "v3"])
p.add_argument("--cases", default="cases/support.jsonl")
p.add_argument("--live", action="store_true", help="use Claude as the system under test and as the judge")
p.add_argument("--out", help="where to save results (default results/<target>.json)")
a = p.parse_args()

target = get_target(a.target, a.live)
judge = ClaudeJudge() if a.live else OfflineJudge()
run = run_suite(load_cases(Path(a.cases)), target, judge)

out = Path(a.out or f"results/{a.target}{'-live' if a.live else ''}.json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(run, indent=2))

print(f"Target: {run['target']}   Judge: {run['judge']}\n")
for r in run["results"]:
    mark = "PASS" if r["passed"] else "FAIL"
    why = "" if r["passed"] else "  <- " + "; ".join(c["detail"] for c in r["checks"] if not c["passed"])
    print(f"  {mark}  {r['id']:<20} [{', '.join(r['tags'])}]{why}")
s = run["summary"]
print(f"\n{s['passed']}/{s['total']} passed ({s['pass_rate']:.0%})   "
      + "   ".join(f"{t} {v['passed']}/{v['total']}" for t, v in s["by_tag"].items()))
print(f"Saved {out}")
