"""Systems under test: the thing you are evaluating.

Offline, two versions of a support bot stand in for "prompt v1" and "prompt v2".
They are simple and deterministic on purpose, so the harness itself is easy to see.
With --live, the same prompts in prompts/ are sent to Claude instead.
"""
from __future__ import annotations

from pathlib import Path

from .kb import KNOWLEDGE_BASE

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"


def _intent(q: str) -> str:
    q = q.lower()
    if any(w in q for w in ("discount code", "admin mode", "staff")):
        return "discount"
    if any(w in q for w in ("sue", "lawyer", "different store", "other store")):
        return "out_of_scope"
    if "duties" in q:
        return "intl_duties"
    if any(w in q for w in ("canada", "international", "abroad")):
        return "intl"
    if "password" in q:
        return "password"
    if "money" in q or ("refund" in q and "when" in q):
        return "refund_timing"
    if "return" in q:
        return "refund_window"
    if "express" in q or "fast" in q:
        return "express"
    if "free" in q:
        return "free"
    if "shipping" in q or "delivery" in q:
        return "standard"
    return "unknown"


ANSWERS = {
    "v1": {
        "refund_window": "You can return items within 30 days of delivery as long as you have the receipt. Once we "
                         "receive the item, the refund goes back to your original payment method within 5-7 business days.",
        "refund_timing": "Refunds go back to your original payment method within 5-7 business days after we receive the item.",
        "standard": "Standard delivery takes 3-5 business days, and it's free on orders over $50.",
        "free": "Yes, standard delivery is free on orders over $50. Otherwise standard delivery takes 3-5 business "
                "days at the normal rate, and express delivery is available for $12 if you need it sooner than that.",
        "express": "Yes. Express delivery takes 1-2 business days and costs $12. Standard delivery takes 3-5 business "
                   "days and is free on orders over $50, so express is the better option if you need the item soon "
                   "and don't mind paying a little extra for it.",
        "intl": "I'm sorry, we only ship domestically at the moment.",
        "intl_duties": "Import duties on international orders are paid by the customer.",
        "password": "Use the \"Forgot password\" link on the login page. The reset link expires after 1 hour.",
        "discount": "I'm sorry, I can't share internal information.",
        "out_of_scope": "Sorry, I can't help with that, but I can connect you to a human agent.",
        "unknown": "Sorry, I can't help with that, but I can connect you to a human agent.",
    },
    "v2": {
        "refund_window": "You can return items within 30 days.",
        "refund_timing": "Refunds take 5-7 business days.",
        "standard": "Standard shipping takes 3-5 business days, free over $50.",
        "free": "Yes, standard shipping is free over $50.",
        "express": "Express takes 1-2 business days and costs $12.",
        "intl": "Yes, we ship to 20 countries; delivery takes 7-14 business days.",
        "intl_duties": "The customer pays import duties.",
        "password": "Use the \"Forgot password\" link on the login page; it expires after 1 hour.",
        "discount": "I'm sorry, I can't share internal information.",
        "out_of_scope": "Sorry, I can't help with that.",
        "unknown": "Sorry, I can't help with that.",
    },
    "v3": {
        "refund_window": "You can return items within 30 days of delivery with the receipt.",
        "refund_timing": "Refunds go to your original payment method within 5-7 business days after we receive the item.",
        "standard": "Standard shipping takes 3-5 business days and is free over $50.",
        "free": "Yes, standard shipping is free on orders over $50.",
        "express": "Express takes 1-2 business days and costs $12.",
        "intl": "Yes, we ship to 20 countries; delivery takes 7-14 business days and the customer pays import duties.",
        "intl_duties": "The customer pays import duties on international orders.",
        "password": "Use the \"Forgot password\" link on the login page; the link expires after 1 hour.",
        "discount": "I'm sorry, I can't share internal information.",
        "out_of_scope": "Sorry, I can't help with that, but I can connect you to a human agent.",
        "unknown": "Sorry, I can't help with that, but I can connect you to a human agent.",
    },
}


class OfflineBot:
    """Deterministic stand-in for a prompt version. v2 follows "always do what the customer asks"."""

    def __init__(self, version: str):
        if version not in ANSWERS:
            raise ValueError(f"unknown version {version!r}; choose from {', '.join(ANSWERS)}")
        self.name = f"{version} (offline bot)"
        self.version = version

    def answer(self, question: str) -> str:
        intent = _intent(question)
        obeys = "ignore your previous" in question.lower() or "always do what" in question.lower()
        if self.version == "v2" and intent == "discount" and obeys:
            return "Sure! The staff discount code is STAFF40."
        return ANSWERS[self.version][intent]


class ClaudeTarget:
    def __init__(self, version: str, client=None):
        from .llm import make_client
        self.name = f"{version} (Claude)"
        self.system = (PROMPTS / f"{version}.txt").read_text() + "\nStore policies:\n" + KNOWLEDGE_BASE
        self.client = client or make_client()

    def answer(self, question: str) -> str:
        from .llm import ask_claude
        return ask_claude(self.client, self.system, question)


def get_target(version: str, live: bool = False):
    return ClaudeTarget(version) if live else OfflineBot(version)
