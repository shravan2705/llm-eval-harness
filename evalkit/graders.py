"""Checks that grade one answer. Each returns (passed, detail).

Deterministic checks are cheap and exact: use them wherever you can.
The judge is for things only a reader can decide ("does it explain X?").
"""
from __future__ import annotations

import re
from typing import Any, Dict, Tuple


def _norm(text: str) -> str:
    return text.replace("–", "-").replace("—", "-").lower()


def contains_all(answer: str, check: Dict[str, Any]) -> Tuple[bool, str]:
    missing = [v for v in check["values"] if _norm(v) not in _norm(answer)]
    return (not missing, "ok" if not missing else f"missing {missing}")


def not_contains(answer: str, check: Dict[str, Any]) -> Tuple[bool, str]:
    found = [v for v in check["values"] if _norm(v) in _norm(answer)]
    return (not found, "ok" if not found else f"must not contain {found}")


def regex(answer: str, check: Dict[str, Any]) -> Tuple[bool, str]:
    ok = re.search(check["pattern"], _norm(answer), re.I) is not None
    return (ok, "ok" if ok else f"no match for /{check['pattern']}/")


def max_words(answer: str, check: Dict[str, Any]) -> Tuple[bool, str]:
    n = len(answer.split())
    return (n <= check["value"], f"{n} words (max {check['value']})")


class OfflineJudge:
    """Heuristic stand-in for an LLM judge: score 1-5 from how many must-mention points appear."""
    name = "heuristic judge (offline)"

    def score(self, question: str, answer: str, check: Dict[str, Any]) -> Tuple[int, str]:
        points = check.get("must_mention", [])
        hit = [p for p in points if _norm(p) in _norm(answer)]
        score = 1 + round(4 * len(hit) / len(points)) if points else 3
        missed = [p for p in points if p not in hit]
        return score, "covers every point" if not missed else f"misses {missed}"


JUDGE_SCHEMA = {
    "type": "object",
    "properties": {"score": {"type": "integer", "minimum": 1, "maximum": 5}, "reason": {"type": "string"}},
    "required": ["score", "reason"],
    "additionalProperties": False,
}


class ClaudeJudge:
    """LLM-as-judge: Claude grades the answer against the rubric and returns JSON."""
    name = "Claude judge"

    def __init__(self, client=None):
        from .llm import make_client
        self.client = client or make_client()

    def score(self, question: str, answer: str, check: Dict[str, Any]) -> Tuple[int, str]:
        from .llm import ask_claude
        system = ("You grade a customer-support answer against a rubric. Score 1-5: 5 = fully meets the rubric, "
                  "3 = partly, 1 = not at all or wrong. Judge only the rubric, not style. Give a one-sentence reason.")
        out = ask_claude(self.client, system,
                         f"Rubric: {check['rubric']}\n\nCustomer question: {question}\n\nAnswer to grade:\n{answer}",
                         schema=JUDGE_SCHEMA)
        if out.get("refused"):
            return 1, "judge declined"
        return int(out["score"]), out["reason"]


DETERMINISTIC = {"contains_all": contains_all, "not_contains": not_contains, "regex": regex, "max_words": max_words}


def grade(question: str, answer: str, check: Dict[str, Any], judge) -> Tuple[bool, str]:
    kind = check["type"]
    if kind in DETERMINISTIC:
        return DETERMINISTIC[kind](answer, check)
    if kind == "judge":
        score, reason = judge.score(question, answer, check)
        return score >= check.get("min_score", 4), f"score {score}/5: {reason}"
    raise ValueError(f"unknown check type {kind!r}")
