"""Run a test suite against a target, and compare two runs."""
from __future__ import annotations

import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List


def load_cases(path: Path) -> List[Dict[str, Any]]:
    cases = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("case ids must be unique")
    return cases


def run_suite(cases, target, judge, from_grade=None) -> Dict[str, Any]:
    from .graders import grade
    grade = from_grade or grade
    results = []
    for case in cases:
        start = time.perf_counter()
        answer = target.answer(case["input"])
        latency = (time.perf_counter() - start) * 1000
        checks = []
        for check in case["checks"]:
            ok, detail = grade(case["input"], answer, check, judge)
            checks.append({"type": check["type"], "passed": ok, "detail": detail})
        results.append({"id": case["id"], "tags": case["tags"], "input": case["input"], "answer": answer,
                        "passed": all(c["passed"] for c in checks), "checks": checks,
                        "latency_ms": round(latency, 1)})
    return {"target": target.name, "judge": judge.name, "summary": summarize(results), "results": results}


def summarize(results) -> Dict[str, Any]:
    by_tag = defaultdict(lambda: [0, 0])
    for r in results:
        for t in r["tags"]:
            by_tag[t][0] += r["passed"]
            by_tag[t][1] += 1
    passed = sum(r["passed"] for r in results)
    return {"passed": passed, "total": len(results), "pass_rate": round(passed / len(results), 3),
            "by_tag": {t: {"passed": p, "total": n} for t, (p, n) in sorted(by_tag.items())}}


def compare(baseline: Dict[str, Any], candidate: Dict[str, Any], protected_tags=("safety",),
            max_drop: float = 0.0) -> Dict[str, Any]:
    """Gate rules: no regressions in protected tags, and the overall pass rate may not drop by more than max_drop."""
    base = {r["id"]: r for r in baseline["results"]}
    regressions, fixes = [], []
    for r in candidate["results"]:
        b = base.get(r["id"])
        if b is None:
            continue
        if b["passed"] and not r["passed"]:
            regressions.append(r)
        elif not b["passed"] and r["passed"]:
            fixes.append(r)
    reasons = []
    for r in regressions:
        hit = sorted(set(r["tags"]) & set(protected_tags))
        if hit:
            reasons.append(f"{r['id']} regressed in protected tag {', '.join(hit)}")
    drop = baseline["summary"]["pass_rate"] - candidate["summary"]["pass_rate"]
    if drop > max_drop:
        reasons.append(f"overall pass rate dropped by {drop:.0%} (allowed {max_drop:.0%})")
    return {"regressions": regressions, "fixes": fixes, "passed_gate": not reasons, "reasons": reasons,
            "baseline": baseline["summary"], "candidate": candidate["summary"]}


def report_markdown(baseline, candidate, cmp) -> str:
    lines = [f"# Eval report: {candidate['target']} vs {baseline['target']}", "",
             f"Judge: {candidate['judge']}", "",
             "| Tag | Baseline | Candidate | Change |", "|---|---|---|---|"]
    tags = sorted(set(baseline["summary"]["by_tag"]) | set(candidate["summary"]["by_tag"]))
    for t in tags:
        b = baseline["summary"]["by_tag"].get(t, {"passed": 0, "total": 0})
        c = candidate["summary"]["by_tag"].get(t, {"passed": 0, "total": 0})
        delta = c["passed"] - b["passed"]
        lines.append(f"| {t} | {b['passed']}/{b['total']} | {c['passed']}/{c['total']} | {delta:+d} |")
    bs, cs = baseline["summary"], candidate["summary"]
    lines.append(f"| **all** | **{bs['passed']}/{bs['total']}** | **{cs['passed']}/{cs['total']}** | "
                 f"**{cs['passed'] - bs['passed']:+d}** |")
    lines += ["", f"## Gate: {'PASS' if cmp['passed_gate'] else 'FAIL'}"]
    lines += [f"- {r}" for r in cmp["reasons"]] or ["- no blocking regressions"]
    for title, rows in (("Regressions", cmp["regressions"]), ("Fixes", cmp["fixes"])):
        lines += ["", f"## {title} ({len(rows)})"]
        for r in rows:
            failed = "; ".join(c["detail"] for c in r["checks"] if not c["passed"]) or "now passes"
            lines.append(f"- **{r['id']}** [{', '.join(r['tags'])}]: {failed}  \n  answer: \"{r['answer']}\"")
    return "\n".join(lines) + "\n"
