#!/usr/bin/env python3
"""
SWIM AI — Coaching Self-Check / Verification
============================================
Answers the question "how do I know the coaching is TRUE?" the same way
verify.py answers it for the race engine: by asserting the coaching engines
produce exactly the numbers their rules say they should, and — crucially — that
they stay HONEST at the edges (an unmeasurable dimension must read "n/a", never a
flattering guess).

    python verify_coaching.py

Sections:
  1. Finswim coach on known metrics — exact per-dimension scores, band, top fix,
     strengths, drills.
  2. Conservative scoring — occluded far side and empty input must NOT invent
     scores (they must be None / "n/a").
  3. Race coach — only measured dimensions are assessed; the rest are declared
     "not assessed" rather than scored at 100.
  4. LLM grounding guardrail — a note that cites an unmeasured number is caught
     (deterministic, no network).
  5. Live LLM coaching — one real Claude call, only if ANTHROPIC_API_KEY and the
     anthropic SDK are present; otherwise SKIPPED (not failed).

Prints a PASS/FAIL summary and exits non-zero if anything fails.
"""
from __future__ import annotations

import sys

from coaching.finswim_coach import build_finswim_coaching
from coaching.race_coach import build_coaching
from coaching.llm_coach import grounding_report, build_llm_coaching
from tests.fixtures import synthetic_50_monofin

_TTY = sys.stdout.isatty()
GREEN = "\033[92m" if _TTY else ""
RED = "\033[91m" if _TTY else ""
YELLOW = "\033[93m" if _TTY else ""
DIM = "\033[2m" if _TTY else ""
BOLD = "\033[1m" if _TTY else ""
RST = "\033[0m" if _TTY else ""
_passed = 0
_failed = 0
_skipped = 0


def check(name, got, expected, tol=None):
    """Equality (or within-tolerance) check — same contract as verify.py."""
    if tol is not None and got is not None and expected is not None:
        ok = abs(float(got) - float(expected)) <= tol
        detail = f"got {got}  expected {expected}  (+/-{tol})"
    else:
        ok = got == expected
        detail = f"got {got!r}  expected {expected!r}"
    _record(ok, name, detail)


def check_true(name, cond, detail=""):
    _record(bool(cond), name, detail or f"got {cond!r}")


def check_is_none(name, got):
    _record(got is None, name, f"got {got!r}  expected None")


def check_contains(name, haystack, needle):
    ok = needle.lower() in (haystack or "").lower()
    _record(ok, name, f"expected {needle!r} in {haystack!r}")


def _record(ok, name, detail):
    global _passed, _failed
    if ok:
        _passed += 1
        print(f"  {GREEN}OK{RST} {name:<38} {DIM}{detail}{RST}")
    else:
        _failed += 1
        print(f"  {RED}XX {name:<38} {detail}{RST}")


def skip(name, why):
    global _skipped
    _skipped += 1
    print(f"  {YELLOW}--{RST} {name:<38} {DIM}SKIP: {why}{RST}")


def header(title):
    print(f"\n{BOLD}{title}{RST}")
    print("-" * 72)


def _dim(rep, name):
    for d in rep["dimensions"]:
        if d["name"] == name:
            return d
    return None


# Known side-on monofin metrics (mirrors coaching/finswim_coach.py's self-test).
# The far side (L knee/hip) is deliberately low-confidence so we can prove it is
# excluded rather than scored.
KNOWN_METRICS = {
    "detection_rate_pct": 100.0, "kick_count": 21, "kick_rate_per_min": 147.0,
    "body_pitch": {"mean": 2.0, "absmean": 4.0, "std": 9.0, "n": 120},
    "fin_amplitude_torsolen": 0.31,
    "angles": {
        "R elbow":    {"mean": 168, "std": 6,  "p10": 159, "p90": 176, "n": 110, "conf": 0.62},
        "R shoulder": {"mean": 171, "std": 8,  "p10": 150, "p90": 179, "n": 108, "conf": 0.60},
        "R hip":      {"mean": 171, "std": 7,  "p10": 160, "p90": 179, "n": 105, "conf": 0.55},
        "R knee":     {"mean": 156, "std": 12, "p10": 118, "p90": 175, "n": 105, "conf": 0.55},
        "R ankle":    {"mean": 165, "std": 10, "p10": 150, "p90": 178, "n": 100, "conf": 0.50},
        "L knee":     {"mean": 60,  "std": 20, "p10": 35,  "p90": 95,  "n": 40,  "conf": 0.18},
        "L hip":      {"mean": 70,  "std": 18, "p10": 45,  "p90": 100, "n": 38,  "conf": 0.16},
    },
}


def verify_finswim_known():
    header("1. Finswim coach on known metrics (exact rule-derived values)")
    rep = build_finswim_coaching(KNOWN_METRICS)

    # Per-dimension scores follow directly from the piecewise-linear scorers:
    #   streamline = mean(arm 90, pitch 100) = 95
    #   kick       = lin(p10=118 in [105,120] -> [35,55]) = 52.33
    #   undulation = lin(amp=0.31 in [0.15,0.35] -> [55,100]) = 91
    print(f"{DIM}  Per-dimension scores:{RST}")
    check("streamline score = 95", _dim(rep, "streamline")["score"], 95.0, tol=0.05)
    check("kick score = 52.33", _dim(rep, "kick")["score"], 52.33, tol=0.1)
    check("undulation score = 91", _dim(rep, "undulation")["score"], 91.0, tol=0.05)

    print(f"{DIM}  Ratings (>=75 good, >=55 watch, else needs work):{RST}")
    check("streamline rating", _dim(rep, "streamline")["rating"], "good")
    check("kick rating", _dim(rep, "kick")["rating"], "needs work")
    check("undulation rating", _dim(rep, "undulation")["rating"], "good")

    print(f"{DIM}  Overall (weights streamline .35 / kick .40 / undulation .25):{RST}")
    check("overall score = 76.9", rep["overall_score"], 76.9, tol=0.05)
    check("band = strong", rep["band"], "strong")

    print(f"{DIM}  Top fix + strengths track the weakest/strongest dims:{RST}")
    check_true("has at least one fault", len(rep["faults"]) >= 1)
    check_contains("top fix is the knee-cycling fault", rep["faults"][0], "cycling")
    check("exactly two strengths (streamline+undulation)", len(rep["strengths"]), 2)
    check_contains("first strength names streamline", rep["strengths"][0], "streamline")

    print(f"{DIM}  Prescribed drill targets the weak dimension:{RST}")
    check_true("at least one drill", len(rep["drills"]) >= 1)
    check("top drill is for kick", rep["drills"][0]["for"], "kick")


def verify_conservative():
    header("2. Conservative scoring — unmeasurable must be n/a, never inflated")

    # Only a far-side, low-confidence knee is visible: below the conf>=0.30 gate,
    # so the kick dimension must decline to score it.
    occluded = {"angles": {"L knee": {"mean": 127, "p10": 100, "n": 50, "conf": 0.18}}}
    rep = build_finswim_coaching(occluded)
    print(f"{DIM}  Occluded far side (only low-confidence L knee):{RST}")
    check_is_none("kick score is None", _dim(rep, "kick")["score"])
    check("kick rating = n/a", _dim(rep, "kick")["rating"], "n/a")
    check_is_none("streamline score is None", _dim(rep, "streamline")["score"])
    check_is_none("overall is None (nothing scorable)", rep["overall_score"])

    # No measurements at all -> honest refusal, not a zero or a guess.
    empty = build_finswim_coaching({})
    print(f"{DIM}  Empty metrics:{RST}")
    check_is_none("overall is None", empty["overall_score"])
    check_is_none("band is None", empty["band"])
    check_contains("summary says not enough keypoints", empty["summary"],
                   "Not enough confident keypoints")


def verify_race_coach():
    header("3. Race coach — only measured dimensions are assessed")
    # No pose features supplied, so only race-derived dimensions can be scored;
    # the pose dimensions must be declared not-assessed, not scored at ~100.
    rep = build_coaching(synthetic_50_monofin())

    print(f"{DIM}  Assessed vs not-assessed:{RST}")
    check_true("'race' dimension assessed", "race" in rep["scores"])
    for dim in ("streamline", "kick", "undulation"):
        check_true(f"'{dim}' is not assessed (no pose)", dim in rep["not_assessed"])

    print(f"{DIM}  Package completeness:{RST}")
    check_true("overall score present", "overall" in rep["scores"])
    check_true("at least one drill", len(rep["drills"]) >= 1)
    check_contains("summary prompts for pose video", rep["summary"],
                   "Add video pose analysis")


def verify_grounding_guardrail():
    header("4. LLM grounding guardrail (the trust check — no network)")
    coaching = build_finswim_coaching(KNOWN_METRICS)

    honest = ("Your streamline scored 95 with the arm line at 168 degrees. "
              "The kick sat at 52/100 with the knee dropping to 118 degrees, "
              "and undulation was 91.")
    g_ok = grounding_report(coaching, honest)
    print(f"{DIM}  Honest note (every number is measured):{RST}")
    check_true("honest note is grounded", g_ok["grounded"], str(g_ok))
    check("no unsupported numbers", len(g_ok["unsupported_numbers"]), 0)

    invented = "Your stroke rate hit 220 per minute and your split was 13.80 seconds."
    g_bad = grounding_report(coaching, invented)
    print(f"{DIM}  Invented note (fabricated numbers):{RST}")
    check_true("invented note is flagged (not grounded)", g_bad["grounded"] is False)
    check_true("220 is listed as unsupported", 220.0 in g_bad["unsupported_numbers"],
               str(g_bad["unsupported_numbers"]))


def verify_live_llm():
    header("5. Live LLM coaching (optional — needs ANTHROPIC_API_KEY)")
    coaching = build_finswim_coaching(KNOWN_METRICS)
    out = build_llm_coaching(coaching)
    if not out.get("available"):
        skip("live Claude coaching", out.get("reason", "not configured"))
        return
    print(f"{DIM}  Real Claude call returned a note; checking it stayed grounded:{RST}")
    check_true("note is non-empty", bool(out.get("text")))
    check_true("Claude note is grounded in the numbers",
               out["grounding"]["grounded"],
               f"unsupported={out['grounding']['unsupported_numbers']}")


def main():
    print(f"{BOLD}SWIM AI - Coaching Self-Check{RST}")
    verify_finswim_known()
    verify_conservative()
    verify_race_coach()
    verify_grounding_guardrail()
    verify_live_llm()

    print("\n" + "=" * 72)
    total = _passed + _failed
    tail = f" ({_skipped} skipped)" if _skipped else ""
    if _failed == 0:
        print(f"{GREEN}{BOLD}ALL {total} CHECKS PASSED{RST}{tail} - coaching is honest and grounded.")
    else:
        print(f"{RED}{BOLD}{_failed}/{total} CHECKS FAILED{RST}{tail}")
    print("=" * 72)
    return 1 if _failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
