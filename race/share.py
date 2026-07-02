"""
Shareable Read-Only Reports
===========================
Publishes an analysed race as a standalone, read-only web page reachable by a
short unguessable id — the thing a coach sends to an athlete or a parent. No
login, no editing UI, no dependencies beyond the analysis core.

    from race.share import create_share, get_share, render_share_html
    entry = create_share(race_dict)          # -> {"id": "s_xx…", ...}
    html  = render_share_html(get_share(entry["id"]))

Storage: <project>/shares/<id>.json — the full race plus a cached report and
coaching payload so the page renders without recomputing. This mirrors
race/library.py; when the app moves to the cloud (see docs/CLOUD_ARCHITECTURE.md)
this same contract is backed by object storage + a share_id column instead.
"""

from __future__ import annotations

import html as _html
import json
import os
import secrets
import time
from typing import Dict, Optional

from .events import RaceData
from .report import analyze

SHARE_DIR = os.environ.get(
    "SWIMAI_SHARES",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "shares"),
)
os.makedirs(SHARE_DIR, exist_ok=True)


def _new_id() -> str:
    return "s_" + secrets.token_urlsafe(8)


def _path(share_id: str) -> str:
    # Only allow the ids we mint — never let a caller-supplied string escape SHARE_DIR.
    safe = "".join(c for c in (share_id or "") if c.isalnum() or c in "-_")[:32]
    return os.path.join(SHARE_DIR, safe + ".json")


def create_share(race_dict: Dict) -> Dict:
    """Snapshot a race + its report + coaching under a fresh share id."""
    from coaching.race_coach import build_coaching

    race = RaceData.from_dict(race_dict)
    report = analyze(race).to_dict()
    try:
        coaching = build_coaching(race)
    except Exception:
        coaching = None
    entry = {
        "id": _new_id(),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "report": report,
        "coaching": coaching,
        "race": race_dict,
    }
    with open(_path(entry["id"]), "w", encoding="utf-8") as fh:
        json.dump(entry, fh, indent=2)
    return entry


def get_share(share_id: str) -> Optional[Dict]:
    try:
        with open(_path(share_id), encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def delete_share(share_id: str) -> bool:
    p = _path(share_id)
    if os.path.exists(p):
        os.remove(p)
        return True
    return False


# ---------------------------------------------------------------------------
# Standalone HTML renderer (self-contained; safe to send as a link)
# ---------------------------------------------------------------------------

def _e(v) -> str:
    return _html.escape("" if v is None else str(v))


def _fmt_t(s) -> str:
    if s is None:
        return "—"
    m = int(abs(s) // 60)
    return f"{'-' if s < 0 else ''}{m}:{abs(s) - m * 60:05.2f}"


def _rows(headers, rows) -> str:
    head = "".join(f"<th>{_e(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{_e(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def render_share_html(entry: Optional[Dict]) -> str:
    if not entry:
        return "<!doctype html><meta charset=utf-8><title>Not found</title>" \
               "<body style='font:16px system-ui;padding:40px'>This shared report was not found or has expired.</body>"

    rep = entry.get("report", {}) or {}
    s = rep.get("summary", {}) or {}
    coaching = entry.get("coaching") or {}

    metrics = [
        ("Final time", s.get("final_time", "—")),
        ("Avg velocity", f'{s.get("average_velocity_ms", "—")} m/s'),
        ("Top velocity", f'{s.get("top_velocity_ms", "—")} m/s'),
    ]
    metric_cards = "".join(
        f'<div class="m"><b>{_e(v)}</b><span>{_e(k)}</span></div>' for k, v in metrics
    )

    # 25 m cumulative splits, if present
    splits_html = ""
    cum = rep.get("cumulative_25") or []
    if cum:
        rows = [(c.get("distance_m"), _fmt_t(c.get("race_time_s"))) for c in cum]
        splits_html = "<h2>Cumulative 25 m splits</h2>" + _rows(["Dist (m)", "Race time"], rows)

    # coaching
    coach_html = ""
    if coaching:
        scores = coaching.get("scores", {}) or {}
        sc_rows = [(k.capitalize(), f"{v:.0f}/100") for k, v in scores.items() if v is not None]
        issues = coaching.get("priority_issues") or []
        drills = coaching.get("drills") or []
        parts = []
        if coaching.get("summary"):
            parts.append(f'<p class="summary-text">{_e(coaching["summary"])}</p>')
        if sc_rows:
            parts.append("<h3>Technique scores</h3>" + _rows(["Dimension", "Score"], sc_rows))
        if issues:
            parts.append("<h3>Priority fixes</h3><ul>" +
                         "".join(f"<li>{_e(i)}</li>" for i in issues) + "</ul>")
        if drills:
            items = []
            for d in drills:
                nm = d.get("name", "drill") if isinstance(d, dict) else str(d)
                extra = f' — {_e(d.get("reps",""))}' if isinstance(d, dict) and d.get("reps") else ""
                items.append(f"<li><b>{_e(nm)}</b>{extra}</li>")
            parts.append("<h3>Prescribed drills</h3><ul>" + "".join(items) + "</ul>")
        if parts:
            coach_html = '<div class="card coach"><h2>🧠 AI coaching</h2>' + "".join(parts) + "</div>"

    title = f'{s.get("swimmer", "Swimmer")} — {s.get("event", "Race")}'
    created = entry.get("created_at", "")[:10]

    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(title)} · SWIM AI</title>
<style>
  :root{{--bg:#0e1420;--card:#151d2b;--border:#26324a;--text:#d4dfec;--muted:#8aa0b8;--accent:#4aa8ff;--title:#eaf2ff}}
  *{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,Segoe UI,Roboto,sans-serif}}
  .wrap{{max-width:860px;margin:0 auto;padding:24px 18px 60px}}
  header{{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin-bottom:6px}}
  h1{{font-size:22px;color:var(--title);margin:0}}
  .brand{{color:var(--accent);font-weight:700;letter-spacing:.04em}}
  .muted{{color:var(--muted);font-size:13px}}
  .card{{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:16px 18px;margin-top:16px}}
  h2{{font-size:15px;color:var(--title);margin:0 0 10px}} h3{{font-size:13px;color:var(--title);margin:14px 0 6px}}
  .summary{{display:flex;gap:14px;flex-wrap:wrap}}
  .m{{background:#0f1826;border:1px solid var(--border);border-radius:10px;padding:10px 14px;min-width:120px}}
  .m b{{display:block;font-size:22px;color:var(--title);font-variant-numeric:tabular-nums;letter-spacing:-.02em}}
  .m span{{color:var(--muted);font-size:12px}}
  table{{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}}
  th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid var(--border)}} th{{color:var(--muted);font-weight:600}}
  ul{{margin:6px 0;padding-left:20px}} li{{margin:3px 0}}
  .summary-text{{color:var(--text)}}
  footer{{margin-top:26px;color:var(--muted);font-size:12px;text-align:center}}
  a{{color:var(--accent)}}
</style></head>
<body><div class="wrap">
  <header><span class="brand">SWIM AI</span><span class="muted">shared report · {_e(created)}</span></header>
  <h1>{_e(title)}</h1>
  <div class="card"><h2>Summary</h2><div class="summary">{metric_cards}</div></div>
  {f'<div class="card">{splits_html}</div>' if splits_html else ''}
  {coach_html}
  <footer>Read-only report generated by SWIM AI. Numbers are directional — see the coach for context.</footer>
</div></body></html>"""
