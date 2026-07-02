"""
PDF Export
==========
Renders a RaceReport into a dark-themed, multi-section PDF that mirrors the
MyRaceData layout (Time & Splits, Incremental Splits & Velocity with a chart,
Stroke Data, Dive Start, Turns) and adds a Technique & AI Coaching section.

Branded "SWIM AI" (the coach's own tool) rather than cloning any third-party
logo. Depends only on reportlab.

    from race.pdf_export import export_pdf
    export_pdf(report_dict, "race.pdf", coaching=coaching_dict)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    BaseDocTemplate, PageTemplate, Frame, Table, TableStyle,
    Paragraph, Spacer, KeepTogether,
)
from reportlab.graphics.shapes import Drawing, Line, Circle, String, PolyLine

from .analysis import format_time

# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------

PAGE_BG     = HexColor("#0d1b2a")
CARD_BG     = HexColor("#16263b")
CARD_BORDER = HexColor("#22405f")
TITLE_CLR   = HexColor("#f2f6fb")
MUTED       = HexColor("#8aa0b8")
VALUE_CLR   = HexColor("#d4dfec")
ACCENT      = HexColor("#4aa8ff")
ROW_LINE    = HexColor("#1d3450")

_styles = {
    "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=20,
                          textColor=TITLE_CLR, leading=24),
    "sub": ParagraphStyle("sub", fontName="Helvetica", fontSize=9.5,
                           textColor=MUTED, leading=13),
    "section": ParagraphStyle("section", fontName="Helvetica-Bold", fontSize=13,
                              textColor=TITLE_CLR, leading=16, spaceBefore=6),
    "card_title": ParagraphStyle("card_title", fontName="Helvetica-Bold",
                                  fontSize=11, textColor=TITLE_CLR, leading=14),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=9.5,
                           textColor=VALUE_CLR, leading=12),
    "cell_r": ParagraphStyle("cell_r", fontName="Helvetica", fontSize=9.5,
                             textColor=VALUE_CLR, leading=12, alignment=TA_RIGHT),
    "head": ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=8.5,
                           textColor=MUTED, leading=11),
    "head_r": ParagraphStyle("head_r", fontName="Helvetica-Bold", fontSize=8.5,
                             textColor=MUTED, leading=11, alignment=TA_RIGHT),
    "note": ParagraphStyle("note", fontName="Helvetica", fontSize=8.5,
                           textColor=MUTED, leading=12),
}


def _p(text: str, style: str = "cell") -> Paragraph:
    return Paragraph(str(text), _styles[style])


def _fmt(v: Optional[float], suffix: str = "", dash: str = "—") -> str:
    return dash if v is None else f"{v}{suffix}"


# ---------------------------------------------------------------------------
# Card / table builders
# ---------------------------------------------------------------------------

def _card(title: str, inner) -> KeepTogether:
    """A titled panel with the card background + border."""
    body = inner if isinstance(inner, list) else [inner]
    outer = Table([[_p(title, "card_title")]] + [[f] for f in body],
                  colWidths=[170 * mm])
    outer.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CARD_BG),
        ("BOX", (0, 0), (-1, -1), 0.75, CARD_BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (0, 0), 10),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
        ("TOPPADDING", (0, 1), (-1, -1), 2),
    ]))
    return KeepTogether([outer, Spacer(1, 7 * mm)])


def _data_table(headers: List[str], rows: List[List[str]],
                aligns: Optional[List[str]] = None,
                widths: Optional[List[float]] = None) -> Table:
    aligns = aligns or (["L"] + ["R"] * (len(headers) - 1))
    head_cells = [_p(h, "head" if a == "L" else "head_r") for h, a in zip(headers, aligns)]
    body = [head_cells]
    for r in rows:
        body.append([_p(c, "cell" if a == "L" else "cell_r") for c, a in zip(r, aligns)])
    t = Table(body, colWidths=widths or _auto_widths(len(headers)))
    style = [
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, CARD_BORDER),
        ("LINEBELOW", (0, 1), (-1, -2), 0.25, ROW_LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]
    t.setStyle(TableStyle(style))
    return t


def _auto_widths(ncols: int) -> List[float]:
    total = 146 * mm
    first = total * 0.5
    rest = (total - first) / max(1, ncols - 1)
    return [first] + [rest] * (ncols - 1)


# ---------------------------------------------------------------------------
# Velocity chart
# ---------------------------------------------------------------------------

def _velocity_chart(series: List[Dict]) -> Optional[Drawing]:
    pts = [(s["distance_m"], s["velocity_ms"], s["label"]) for s in series
           if s["velocity_ms"] is not None]
    if len(pts) < 2:
        return None
    w, h = 146 * mm, 52 * mm
    pad_l, pad_b, pad_t = 6 * mm, 12 * mm, 6 * mm
    d = Drawing(w, h)

    vmin = min(p[1] for p in pts)
    vmax = max(p[1] for p in pts)
    span = (vmax - vmin) or 1.0
    vmin -= span * 0.25
    vmax += span * 0.20
    xmax = max(p[0] for p in pts)

    def X(dist):
        return pad_l + (dist / xmax) * (w - pad_l - 6 * mm)

    def Y(v):
        return pad_b + (v - vmin) / (vmax - vmin) * (h - pad_b - pad_t)

    coords = []
    for dist, v, _ in pts:
        coords.extend([X(dist), Y(v)])
    d.add(PolyLine(coords, strokeColor=ACCENT, strokeWidth=2))
    for dist, v, label in pts:
        d.add(Circle(X(dist), Y(v), 3.2, fillColor=ACCENT, strokeColor=ACCENT))
        d.add(String(X(dist), pad_b - 6 * mm, label, fontName="Helvetica",
                     fontSize=8, fillColor=MUTED, textAnchor="middle"))
        d.add(String(X(dist), Y(v) + 5, f"{v:.3f}", fontName="Helvetica",
                     fontSize=7.5, fillColor=VALUE_CLR, textAnchor="middle"))
    d.add(Line(pad_l, pad_b, w - 6 * mm, pad_b, strokeColor=CARD_BORDER, strokeWidth=0.5))
    return d


# ---------------------------------------------------------------------------
# Section builders
# ---------------------------------------------------------------------------

def _time_splits_section(rep: Dict) -> List:
    out = [_p("Time &amp; Splits", "section"), Spacer(1, 3 * mm)]

    rows = [[r["label"], _fmt(r["video_time_s"], "s"), format_time(r["race_time_s"])]
            for r in rep["markers"]]
    out.append(_card("Markers &amp; Race Time",
                     _data_table(["Marker", "Video Time", "Race Time"], rows,
                                 ["L", "R", "R"])))

    cum = rep["cumulative_25"]
    crows = [[f"{c['distance_m']:g}m", format_time(c["race_time_s"])] for c in cum]
    out.append(_card("Cumulative 25m splits",
                     _data_table(["Marker", "Race Time"], crows, ["L", "R"])))

    s25 = [[r["segment"], format_time(r["split_s"])] for r in rep["segments_25"]]
    out.append(_card("Segment splits per 25m",
                     _data_table(["Segment", "Split Time"], s25, ["L", "R"])))

    s50 = [[r["segment"], format_time(r["split_s"])] for r in rep["segments_50"]]
    out.append(_card("Segment splits per 50m",
                     _data_table(["Segment", "Split Time"], s50, ["L", "R"])))
    return out


def _velocity_section(rep: Dict) -> List:
    out = [_p("Incremental Splits &amp; Velocity", "section"), Spacer(1, 3 * mm)]
    rows = [[r["label"], format_time(r["split_s"]),
             _fmt(r["velocity_ms"], "")] for r in rep["incremental"]]
    inner = [_data_table(["Segment", "Split", "Avg Velocity (m/s)"], rows, ["L", "R", "R"])]
    chart = _velocity_chart(rep["velocity_series"])
    if chart is not None:
        inner += [Spacer(1, 4 * mm), chart]
    out.append(_card("Incremental Splits &amp; Velocity", inner))
    return out


def _stroke_section(rep: Dict) -> List:
    out = [_p("Stroke Data", "section"), Spacer(1, 3 * mm)]

    sc = rep["stroke_counts"]
    crows = [[f"Length {r['length_index']}", str(r["count"])] for r in sc["per_length"]]
    note = (f"Total strokes: {sc['total']} • Average per length "
            f"{_fmt(sc['average_per_length'])}")
    out.append(_card("Stroke Count",
                     [_data_table(["Length", "Count"], crows, ["L", "R"]),
                      Spacer(1, 2 * mm), _p(note, "note")]))

    sr = rep["stroke_rate"]
    rrows = [[r["segment"], _fmt(r["rate_per_min"])] for r in sr["per_segment"]]
    su = sr["summary"]
    rnote = (f"Average: {_fmt(su['average'])} /min • Range: "
             f"{_fmt(su['min'])}–{_fmt(su['max'])} /min • "
             f"Filled: {su['filled']}/{su['segments']}")
    out.append(_card("Stroke Rate",
                     [_data_table(["Segment", "per min"], rrows, ["L", "R"]),
                      Spacer(1, 2 * mm), _p(rnote, "note")]))

    sl = rep["stroke_length"]
    lrows = [[f"Length {r['length_index']}", _fmt(r["stroke_length_m"])]
             for r in sl["per_length"]]
    lnote = ("Record breakout distances and stroke counts per length to "
             "calculate stroke length.") if sl["average"] is None else \
            f"Average: {_fmt(sl['average'])} m/stroke"
    out.append(_card("Stroke Length (est.)",
                     [_data_table(["Segment", "m/stroke"], lrows, ["L", "R"]),
                      Spacer(1, 2 * mm), _p(lnote, "note")]))
    return out


def _dive_section(rep: Dict) -> List:
    out = [_p("Dive Start", "section"), Spacer(1, 3 * mm)]
    d = rep["dive"]
    if not d:
        out.append(_card("Dive Start", _p("No dive data recorded.", "note")))
        return out
    rows = [
        ["Reaction Time", format_time(d["reaction_time_s"])],
        ["Flight Time", format_time(d["flight_time_s"])],
        ["Breakout Time", format_time(d["breakout_time_s"])],
        ["Entry Time", format_time(d["entry_time_s"])],
        ["Entry Distance (m)", _fmt(d["entry_distance_m"], " m")],
        ["Breakout Distance (m)", _fmt(d["breakout_distance_m"], " m")],
        ["Underwater Kicks", _fmt(d["underwater_kicks"])],
    ]
    out.append(_card("Dive Start", _data_table(["Metric", "Value"], rows, ["L", "R"])))
    return out


def _turn_section(rep: Dict) -> List:
    out = [_p("Turns", "section"), Spacer(1, 3 * mm)]
    t = rep["turns"]
    if not t["available"]:
        msg = t.get("reason", "Turn analysis is unavailable for this event.")
        out.append(_card("Turns", _p(msg, "note")))
        return out
    rows = [[f"Length {r['length_index']}", format_time(r["turn_time_s"]),
             format_time(r["wall_contact_s"]), _fmt(r["breakout_distance_m"], " m"),
             _fmt(r["underwater_kicks"])] for r in t["turns"]]
    out.append(_card("Turns", _data_table(
        ["Turn", "Turn Time", "Wall Contact", "Breakout", "UW Kicks"], rows,
        ["L", "R", "R", "R", "R"])))
    return out


def _coaching_section(coaching: Dict) -> List:
    out = [_p("Technique &amp; AI Coaching", "section"), Spacer(1, 3 * mm)]
    scores = coaching.get("scores", {})
    srows = [[k.capitalize(), f"{v:.0f}/100"] for k, v in scores.items() if k != "overall"]
    if "overall" in scores:
        srows.append(["Overall", f"{scores['overall']:.0f}/100"])
    out.append(_card("Technique Scores",
                     _data_table(["Dimension", "Score"], srows, ["L", "R"])))

    issues = coaching.get("priority_issues", [])
    if issues:
        body = [_p(f"• {i}", "cell") for i in issues]
        out.append(_card("Priority Focus", body))

    drills = coaching.get("drills", [])
    if drills:
        drows = [[d["name"], d.get("rationale", "")] for d in drills]
        out.append(_card("Recommended Drills",
                         _data_table(["Drill", "Why"], drows, ["L", "L"],
                                     widths=[55 * mm, 91 * mm])))
    summary = coaching.get("summary")
    if summary:
        out.append(_card("Coach Summary", _p(summary, "cell")))
    return out


# ---------------------------------------------------------------------------
# Page background + header
# ---------------------------------------------------------------------------

def _make_bg(rep: Dict):
    cfg = rep["config"]
    summ = rep["summary"]
    subtitle = (f"{cfg['course']} • {cfg['distance_m']:g}m • "
                f"{cfg['stroke'].title()} | {summ['event']}")
    date = rep["config"].get("race_date", "")

    def draw(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(PAGE_BG)
        canvas.rect(0, 0, A4[0], A4[1], fill=1, stroke=0)
        # Header band
        canvas.setFillColor(TITLE_CLR)
        canvas.setFont("Helvetica-Bold", 20)
        canvas.drawString(20 * mm, A4[1] - 22 * mm, "SWIM AI — Analysis Report")
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 9.5)
        canvas.drawString(20 * mm, A4[1] - 27 * mm, subtitle[:120])
        if date:
            canvas.drawString(20 * mm, A4[1] - 31 * mm, f"Race date: {date}")
        # Footer
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(20 * mm, 12 * mm,
                          "Generated locally by SWIM AI • coach-reviewed race analysis")
        canvas.drawRightString(190 * mm, 12 * mm, f"Page {doc.page}")
        canvas.restoreState()
    return draw


# ---------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------

def export_pdf(report: Dict, out_path: str, coaching: Optional[Dict] = None) -> str:
    """Render the report dict to a PDF at out_path. Returns the path."""
    doc = BaseDocTemplate(
        out_path, pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=38 * mm, bottomMargin=18 * mm,
        title=f"{report['summary']['swimmer']} — {report['summary']['event']}",
        author="SWIM AI",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin,
                  doc.width, doc.height, id="main")
    bg = _make_bg(report)
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame],
                                       onPage=bg)])

    story: List = []
    story += _time_splits_section(report)
    story += _velocity_section(report)
    story += _stroke_section(report)
    story += _dive_section(report)
    story += _turn_section(report)
    if coaching:
        story += _coaching_section(coaching)

    doc.build(story)
    return out_path
