#!/usr/bin/env python3
"""
LLM Coaching Layer (Claude)
===========================
Turns the *measured*, rule-based coaching package (from finswim_coach.py or
race_coach.py) into a short, plain-language coaching note written by Claude —
without letting the model invent numbers.

Why this design (so a coach can trust the note):
  * The rule engine stays the single source of truth for every score, angle and
    fault. Claude only *rephrases* those measured facts into human coaching.
  * Grounding guardrail: `grounding_report()` extracts every number Claude wrote
    and checks each one is actually present in the measured data. A note that
    invents a metric ("your stroke rate was 220/min") is flagged, not shown.
  * Fully optional. If the `anthropic` package or an API key is missing, this
    returns {"available": False, ...} and the rest of the app is unaffected —
    the rule-based report already stands on its own.

Public API:
    grounding_report(coaching, text) -> dict     # pure-Python, no network
    build_llm_coaching(coaching, ...) -> dict     # calls Claude, self-guards

Run standalone for a self-test (needs ANTHROPIC_API_KEY for the live call;
the guardrail demo runs offline):
    python coaching/llm_coach.py
"""
from __future__ import annotations

import json
import os
import re
from typing import Dict, List

MODEL = "claude-opus-4-8"

# A number in the note is "supported" if it matches a measured number after
# rounding, or lands within this many units of one (covers deg/score rounding,
# e.g. an overall of 76.9 narrated as "77").
_NUM_TOL = 1.0

# Small structural integers a coach may write that aren't "measurements":
# rep schemes, "one or two cues", "100" as the score ceiling, etc.
_ALWAYS_OK = {0.0, 1.0, 2.0, 3.0, 100.0}

_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


def _numbers_in(value) -> List[float]:
    """Every numeric token reachable inside a coaching dict/list/str."""
    out: List[float] = []
    if isinstance(value, bool):
        return out
    if isinstance(value, (int, float)):
        out.append(float(value))
    elif isinstance(value, str):
        out.extend(float(m) for m in _NUM_RE.findall(value))
    elif isinstance(value, dict):
        for v in value.values():
            out.extend(_numbers_in(v))
    elif isinstance(value, (list, tuple)):
        for v in value:
            out.extend(_numbers_in(v))
    return out


def _supported(n: float, allowed: List[float]) -> bool:
    if n in _ALWAYS_OK:
        return True
    for a in allowed:
        if round(a) == round(n) or abs(a - n) <= _NUM_TOL:
            return True
    return False


def grounding_report(coaching: Dict, text: str) -> Dict:
    """Check that every number in `text` traces back to the measured `coaching`.

    Returns {grounded, unsupported_numbers, checked, allowed_count}. This is the
    guardrail: if `grounded` is False the note cites a value the pose pipeline
    never measured and should not be shown as coaching.
    """
    allowed = _numbers_in(coaching)
    written = [float(m) for m in _NUM_RE.findall(text or "")]
    unsupported = sorted({n for n in written if not _supported(n, allowed)})
    return {
        "grounded": not unsupported,
        "unsupported_numbers": unsupported,
        "checked": len(written),
        "allowed_count": len(set(allowed)),
    }


# --- prompt -----------------------------------------------------------------
_SYSTEM = (
    "You are an elite swimming/finswimming technique coach writing a short note "
    "to one athlete about ONE analysed clip. You are given a JSON coaching "
    "report produced by a pose-analysis pipeline: per-dimension scores (0-100), "
    "the measured angles behind them, prioritised faults, and prescribed drills.\n\n"
    "HARD RULES:\n"
    "1. Speak ONLY from the numbers and facts in the JSON. Never invent a "
    "measurement, score, time, angle, rate or percentage that is not present.\n"
    "2. If a dimension is null / not assessed, say it wasn't measurable — do not "
    "guess it.\n"
    "3. Every number you write must appear in the JSON (rounding is fine).\n"
    "4. Be honest but encouraging: name the biggest strength, then the top fix "
    "(tie it to the measured fault), then point to the prescribed drill.\n"
    "5. 110-170 words, plain language, no markdown headings, no emoji. Address "
    "the swimmer as 'you'."
)


def build_llm_coaching(
    coaching: Dict,
    *,
    model: str = MODEL,
    client=None,
    max_tokens: int = 800,
) -> Dict:
    """Ask Claude to narrate the measured coaching, then self-check the output.

    Never raises for the ordinary "not configured" cases — returns a dict with
    `available: False` and a human `reason` so callers can fall back to the
    rule-based report. On success returns:
        {available, text, model, grounding: {...}}
    where grounding.grounded tells you whether the note stayed within the data.
    """
    try:
        import anthropic
    except Exception:
        return {"available": False,
                "reason": "The 'anthropic' package isn't installed "
                          "(pip install anthropic)."}

    if client is None:
        if not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")):
            return {"available": False,
                    "reason": "No ANTHROPIC_API_KEY set; skipping LLM coaching."}
        try:
            client = anthropic.Anthropic()
        except Exception as e:                              # pragma: no cover
            return {"available": False, "reason": f"Could not init Claude: {e}"}

    payload = json.dumps(coaching, indent=2, default=str)
    try:
        resp = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=_SYSTEM,
            messages=[{"role": "user",
                       "content": "Coaching report JSON:\n\n" + payload}],
        )
    except Exception as e:
        return {"available": False, "reason": f"Claude request failed: {e}"}

    text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text").strip()
    grounding = grounding_report(coaching, text)
    return {"available": True, "text": text, "model": model, "grounding": grounding}


if __name__ == "__main__":
    # 1) Offline guardrail demo — proves the check catches an invented number
    #    without any network call.
    from finswim_coach import build_finswim_coaching  # type: ignore

    demo = {
        "detection_rate_pct": 100.0, "kick_rate_per_min": 147.0,
        "body_pitch": {"absmean": 4.0, "n": 120},
        "fin_amplitude_torsolen": 0.31,
        "angles": {
            "R elbow": {"mean": 168, "p10": 159, "n": 110, "conf": 0.62},
            "R knee":  {"mean": 156, "p10": 118, "n": 105, "conf": 0.55},
        },
    }
    coaching = build_finswim_coaching(demo)

    honest = ("Your streamline scored 95 with the arm line at 168 degrees — "
              "that is a tight, low-drag front. The kick sat at 52/100.")
    invented = "Your stroke rate hit 220 per minute and your split was 13.80."
    print("guardrail on honest note :", grounding_report(coaching, honest))
    print("guardrail on invented note:", grounding_report(coaching, invented))

    # 2) Live call (only if a key is configured)
    out = build_llm_coaching(coaching)
    print("\nlive LLM coaching:", "available" if out.get("available") else out.get("reason"))
    if out.get("available"):
        print(f"[grounded={out['grounding']['grounded']}  "
              f"unsupported={out['grounding']['unsupported_numbers']}]\n")
        print(out["text"])
