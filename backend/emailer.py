"""
SMTP emailer
------------
Sends an analysis report to a user-supplied address via SMTP (Gmail by default).
Credentials come from environment variables (see .env.example) — never hardcode.

Required env vars:
    SMTP_USER       full Gmail address
    SMTP_PASSWORD   Gmail *app password* (not the account password)
Optional:
    SMTP_HOST       default smtp.gmail.com
    SMTP_PORT       default 587 (STARTTLS)
    SMTP_FROM       default = SMTP_USER
"""
from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from html import escape
from typing import Dict, List


class EmailNotConfigured(RuntimeError):
    """Raised when SMTP credentials are missing from the environment."""


def _status_color(status: str) -> str:
    return {
        "good": "#10B981",
        "developing": "#2457B8",
        "watch": "#F59E0B",
        "needs work": "#E11D48",
    }.get(status, "#47586B")


def _render_html(report: Dict) -> str:
    def li(items: List[str]) -> str:
        return "".join(f"<li>{escape(str(i))}</li>" for i in items) or "<li>None</li>"

    dims = "".join(
        f"<tr><td style='padding:4px 12px 4px 0'><b>{escape(d['name'])}</b></td>"
        f"<td style='padding:4px 12px 4px 0'>"
        f"<span style='color:{_status_color(d['status'])}'>"
        f"{'n/a' if d.get('score') is None else str(d['score']) + '/100'} "
        f"({escape(d['status'])})</span></td>"
        f"<td style='padding:4px 0;color:#47586B'>{escape(d['detail'])}</td></tr>"
        for d in report.get("dimensions", [])
    )

    drills = "".join(
        f"<li><b>{escape(dr['name'])}</b> ({escape(dr['category'])}) — "
        f"{escape(dr['description'])} <i>({escape(dr['prescription'])})</i></li>"
        for dr in report.get("drills", [])
    ) or "<li>None</li>"

    symmetry = "".join(
        f"<li><b>{escape(s['label'])}:</b> {escape(s['detail'])}</li>"
        for s in report.get("symmetry", [])
    ) or "<li>None</li>"

    score = report.get("overallScore")
    score_txt = "n/a" if score is None else f"{score}/100"
    status = report.get("overallStatus", "")

    return f"""\
<div style="font-family:Arial,Helvetica,sans-serif;color:#0B1B2B;max-width:640px;margin:0 auto">
  <h1 style="font-size:20px">{escape(report.get('title', 'Technique report'))}</h1>
  <p style="font-size:28px;margin:8px 0">
    <b style="color:{_status_color(status)}">{score_txt}</b>
    <span style="font-size:14px;color:#47586B"> · {escape(status)} · {escape(report.get('side',''))}</span>
  </p>
  <p style="color:#47586B">{escape(report.get('topFix') or '')}</p>

  <h3>Scores by dimension</h3>
  <table style="border-collapse:collapse;font-size:14px">{dims}</table>

  <h3>Faults (worst first)</h3><ul>{li(report.get('faults', []))}</ul>
  <h3>Strengths</h3><ul>{li(report.get('strengths', []))}</ul>
  <h3>Symmetry</h3><ul>{symmetry}</ul>
  <h3>Prescribed drills</h3><ul>{drills}</ul>

  <p style="font-size:12px;color:#8598AC;border-top:1px solid #E4EBF2;padding-top:12px">
    {escape(report.get('confidenceNote') or '')}
  </p>
  <p style="font-size:12px;color:#8598AC">Sent by Swimettrics.</p>
</div>"""


def _render_text(report: Dict) -> str:
    lines = [report.get("title", "Technique report"), ""]
    score = report.get("overallScore")
    lines.append(f"Overall: {'n/a' if score is None else str(score)+'/100'} "
                 f"({report.get('overallStatus','')}) — {report.get('side','')}")
    if report.get("topFix"):
        lines.append(f"Top fix: {report['topFix']}")
    lines.append("\nScores by dimension:")
    for d in report.get("dimensions", []):
        sc = "n/a" if d.get("score") is None else f"{d['score']}/100"
        lines.append(f"  - {d['name']}: {sc} ({d['status']}) — {d['detail']}")
    if report.get("faults"):
        lines.append("\nFaults (worst first):")
        lines += [f"  - {f}" for f in report["faults"]]
    if report.get("strengths"):
        lines.append("\nStrengths:")
        lines += [f"  - {s}" for s in report["strengths"]]
    if report.get("drills"):
        lines.append("\nPrescribed drills:")
        for dr in report["drills"]:
            lines.append(f"  - {dr['name']} ({dr['category']}) — "
                         f"{dr['description']} ({dr['prescription']})")
    if report.get("confidenceNote"):
        lines.append(f"\n{report['confidenceNote']}")
    return "\n".join(lines)


def _send(to_email: str, subject: str, text_body: str, html_body: str) -> None:
    """Shared SMTP send. Raises EmailNotConfigured / smtplib errors."""
    user = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD")
    if not user or not password:
        raise EmailNotConfigured(
            "SMTP_USER / SMTP_PASSWORD are not set. Copy backend/.env.example to "
            "backend/.env and fill in a Gmail app password."
        )
    host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    port = int(os.getenv("SMTP_PORT", "587"))
    sender = os.getenv("SMTP_FROM", user)

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    with smtplib.SMTP(host, port, timeout=30) as server:
        server.starttls()
        server.login(user, password)
        server.send_message(msg)


def send_reset_email(to_email: str, reset_url: str) -> None:
    """Send a password-reset link to the user."""
    text = (
        "You (or someone) requested a Swimettrics password reset.\n\n"
        f"Reset your password (link valid for 1 hour):\n{reset_url}\n\n"
        "If you didn't request this, you can safely ignore this email."
    )
    html = f"""\
<div style="font-family:Arial,Helvetica,sans-serif;color:#0B1B2B;max-width:520px;margin:0 auto">
  <h1 style="font-size:20px">Reset your Swimettrics password</h1>
  <p style="color:#47586B">Click the button below to choose a new password. This link
  is valid for <b>1 hour</b>.</p>
  <p style="margin:24px 0">
    <a href="{escape(reset_url)}"
       style="background:#2457B8;color:#fff;text-decoration:none;padding:12px 22px;border-radius:10px;font-weight:600">
      Reset password
    </a>
  </p>
  <p style="font-size:12px;color:#8598AC">Or paste this link into your browser:<br>{escape(reset_url)}</p>
  <p style="font-size:12px;color:#8598AC;border-top:1px solid #E4EBF2;padding-top:12px">
    If you didn't request this, you can safely ignore this email.
  </p>
</div>"""
    _send(to_email, "Reset your Swimettrics password", text, html)


def send_report_email(to_email: str, report: Dict) -> None:
    """Send the report to `to_email`. Raises EmailNotConfigured / smtplib errors."""
    _send(
        to_email,
        f"Your Swimettrics report — {report.get('title', 'Technique')}",
        _render_text(report),
        _render_html(report),
    )
