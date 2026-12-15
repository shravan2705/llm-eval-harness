"""One small helper for calling Claude (live mode only)."""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

MODEL = "claude-opus-5-5"


def make_client():
    import anthropic
    return anthropic.Anthropic()   # reads ANTHROPIC_API_KEY or an `ant auth login` profile


def ask_claude(client, system: str, user: str, schema: Optional[Dict[str, Any]] = None,
               effort: str = "low") -> Any:
    """Return the reply text, or the parsed JSON object when a schema is given."""
    output_config: Dict[str, Any] = {"effort": effort}
    if schema:
        output_config["format"] = {"type": "json_schema", "schema": schema}
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": user}],
        thinking={"type": "adaptive"},
        output_config=output_config,
        betas=["server-side-fallback-2026-07-01"],   # retry on a fallback model if a classifier declines
        fallbacks="default",
    )
    if resp.stop_reason == "refusal":
        return {"refused": True} if schema else "[the model declined this request]"
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    return json.loads(text) if schema else text
