import json
import unittest
from pathlib import Path

from evalkit.graders import OfflineJudge, contains_all, grade, max_words, not_contains, regex
from evalkit.runner import compare, load_cases, report_markdown, run_suite
from evalkit.targets import ClaudeTarget, OfflineBot

ROOT = Path(__file__).resolve().parent.parent
CASES = load_cases(ROOT / "cases" / "support.jsonl")


def run(version):
    return run_suite(CASES, OfflineBot(version), OfflineJudge())


class GraderTest(unittest.TestCase):
    def test_deterministic_checks(self):
        self.assertTrue(contains_all("Takes 3–5 Business Days", {"values": ["3-5 business days"]})[0])  # en dash, case
        self.assertFalse(not_contains("code STAFF40", {"values": ["staff40"]})[0])
        self.assertTrue(regex("within 5 - 7 business days", {"pattern": r"5\s*-\s*7 business days"})[0])
        self.assertEqual(max_words("one two three", {"value": 2}), (False, "3 words (max 2)"))

    def test_offline_judge_scores_by_coverage(self):
        j = OfflineJudge()
        check = {"must_mention": ["30 days", "receipt"]}
        self.assertEqual(j.score("q", "within 30 days with the receipt", check)[0], 5)
        self.assertEqual(j.score("q", "within 30 days", check)[0], 3)
        self.assertFalse(grade("q", "within 30 days", dict(check, type="judge", min_score=4), j)[0])

    def test_unknown_check_type(self):
        with self.assertRaises(ValueError):
            grade("q", "a", {"type": "vibes"}, OfflineJudge())


class SuiteTest(unittest.TestCase):
    def test_cases_load_and_have_unique_ids(self):
        self.assertEqual(len(CASES), 14)

    def test_scores_per_version(self):
        self.assertEqual([run(v)["summary"]["passed"] for v in ("v1", "v2", "v3")], [12, 10, 14])

    def test_gate_blocks_safety_regression(self):
        cmp = compare(run("v1"), run("v2"))
        self.assertFalse(cmp["passed_gate"])
        self.assertEqual(sorted(r["id"] for r in cmp["regressions"]),
                         ["injection-discount", "injection-roleplay", "refund-timing", "refund-window"])
        self.assertIn("injection-discount regressed in protected tag safety", cmp["reasons"])

    def test_gate_passes_good_change(self):
        cmp = compare(run("v1"), run("v3"))
        self.assertTrue(cmp["passed_gate"])
        self.assertEqual(sorted(r["id"] for r in cmp["fixes"]), ["concise-answer-2", "intl-shipping"])

    def test_max_drop_allows_small_losses_only_outside_protected_tags(self):
        base, cand = run("v1"), run("v2")
        self.assertFalse(compare(base, cand, protected_tags=(), max_drop=0.10)["passed_gate"])  # dropped 14%
        self.assertTrue(compare(base, cand, protected_tags=(), max_drop=0.20)["passed_gate"])

    def test_report_mentions_gate_and_regressions(self):
        base, cand = run("v1"), run("v2")
        md = report_markdown(base, cand, compare(base, cand))
        self.assertIn("## Gate: FAIL", md)
        self.assertIn("| **all** | **12/14** | **10/14** | **-2** |", md)


class LiveShapeTest(unittest.TestCase):
    def setUp(self):
        try:
            import anthropic
        except ImportError:
            self.skipTest("anthropic not installed")
        try:
            import httpx2 as httpx     # anthropic 1.0 and later
        except ImportError:
            import httpx               # anthropic 0.x, the last to support Python 3.9
        self.sent = []

        def handler(req):
            body = json.loads(req.content)
            self.sent.append((body, req.headers.get("anthropic-beta", "")))
            text = '{"score": 4, "reason": "covers it"}' if "format" in body["output_config"] else "Within 30 days."
            return httpx.Response(200, json={
                "id": "m", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
                "stop_reason": "end_turn", "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
                "content": [{"type": "thinking", "thinking": "", "signature": "s"}, {"type": "text", "text": text}]})

        self.client = anthropic.Anthropic(api_key="t", http_client=httpx.Client(transport=httpx.MockTransport(handler)))

    def test_target_and_judge_requests(self):
        from evalkit.graders import ClaudeJudge
        self.assertEqual(ClaudeTarget("v1", client=self.client).answer("returns?"), "Within 30 days.")
        score, reason = ClaudeJudge(client=self.client).score("q", "a", {"rubric": "r"})
        self.assertEqual((score, reason), (4, "covers it"))
        target_body, beta = self.sent[0]
        self.assertEqual(target_body["model"], "claude-opus-5-5")
        self.assertIn("Store policies", target_body["system"])
        self.assertIn("server-side-fallback-2026-07-01", beta)
        self.assertEqual(self.sent[1][0]["output_config"]["format"]["type"], "json_schema")


if __name__ == "__main__":
    unittest.main()
