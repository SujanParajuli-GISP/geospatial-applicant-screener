"""Small dependency-free SVG/HTML visual components (score ring, donut, radar, histogram, avatars, pills).

Every function returns an HTML string for st.html / st.markdown(unsafe_allow_html=True). Only tool-generated numbers and
escaped labels are placed in the markup, never raw applicant text.
"""
from __future__ import annotations

import base64
import functools
import html
import math

from .theme import AVATARS, DECISION, INK, LINE, MINT, MUTED, VIOLET


FONT = "Lato, Segoe UI, Arial, sans-serif"


def svg_to_img(svg: str, style: str = "") -> str:
    """st.html strips inline <svg>; a data-URI <img> renders reliably and cannot run script."""
    if not svg:
        return ""
    svg = svg.replace("<svg", f'<svg xmlns="http://www.w3.org/2000/svg" font-family="{FONT}"', 1)
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f'<img alt="" src="data:image/svg+xml;base64,{b64}" style="{style}">'


def as_img(style: str = ""):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*a, **k):
            return svg_to_img(fn(*a, **k), style)
        return wrapper
    return deco


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def initials(name: str) -> str:
    parts = [p for p in name.replace("-", " ").split() if p]
    if not parts:
        return "?"
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


def avatar(name: str, size: int = 40) -> str:
    color = AVATARS[sum(map(ord, name)) % len(AVATARS)]
    return (f'<div class="gs-avatar" style="width:{size}px;height:{size}px;background:{color};font-size:{size * .38:.0f}px">'
            f'{esc(initials(name))}</div>')


def pill(text: str, kind: str) -> str:
    return f'<span class="pill pill-{kind}">{esc(text)}</span>'


def tag(text: str, cls: str = "") -> str:
    return f'<span class="tag {cls}">{esc(text)}</span>'


def decision_color(key: str) -> str:
    return DECISION[key][0]


@as_img("flex:none;display:block")
def ring(score: float, color: str, size: int = 120, stroke: int = 12, label: str = "/100", font: float | None = None) -> str:
    r = (size - stroke) / 2
    c = 2 * math.pi * r
    off = c * (1 - max(0.0, min(100.0, score)) / 100)
    f = font or size * 0.27
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" style="flex:none">'
            f'<circle cx="{size / 2}" cy="{size / 2}" r="{r}" fill="none" stroke="#e3ecf6" stroke-width="{stroke}"/>'
            f'<circle cx="{size / 2}" cy="{size / 2}" r="{r}" fill="none" stroke="{color}" stroke-width="{stroke}" stroke-linecap="round" '
            f'stroke-dasharray="{c:.1f}" stroke-dashoffset="{off:.1f}" transform="rotate(-90 {size / 2} {size / 2})"/>'
            f'<text x="50%" y="{size * .53 if label else size * .58}" text-anchor="middle" font-size="{f:.0f}" font-weight="900" fill="{INK}">{score:.0f}</text>'
            + (f'<text x="50%" y="{size * .53 + f * .8}" text-anchor="middle" font-size="{max(9, size * .1):.0f}" font-weight="700" fill="{MUTED}">{esc(label)}</text>' if label else "")
            + "</svg>")


@as_img("display:block")
def donut(parts: list[tuple[str, float, str]], size: int = 170, center_label: str = "applicants") -> str:
    total = sum(v for _, v, _ in parts)
    r, stroke = size / 2 - 14, 22
    c = 2 * math.pi * r
    segs, acc = [], 0.0
    for _, v, col in parts:
        if total and v:
            frac = v / total
            segs.append(f'<circle cx="{size / 2}" cy="{size / 2}" r="{r}" fill="none" stroke="{col}" stroke-width="{stroke}" '
                        f'stroke-dasharray="{max(0, frac * c - 3):.1f} {c:.1f}" stroke-dashoffset="{-acc * c:.1f}" transform="rotate(-90 {size / 2} {size / 2})"/>')
            acc += frac
    base = f'<circle cx="{size / 2}" cy="{size / 2}" r="{r}" fill="none" stroke="#e3ecf6" stroke-width="{stroke}"/>'
    mid = (f'<text x="50%" y="{size * .5}" text-anchor="middle" font-size="{size * .2:.0f}" font-weight="900" fill="{INK}">{int(total)}</text>'
           f'<text x="50%" y="{size * .5 + 18}" text-anchor="middle" font-size="11" font-weight="700" fill="{MUTED}">{esc(center_label)}</text>')
    return f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}">{base}{"".join(segs)}{mid}</svg>'


def legend(parts: list[tuple[str, float, str]]) -> str:
    rows = "".join(f'<div style="display:flex;align-items:center;gap:.5rem;margin:.28rem 0;font-size:.88rem"><i style="width:11px;height:11px;border-radius:50%;'
                   f'background:{c};display:inline-block"></i><span style="flex:1;font-weight:700">{esc(l)}</span><b>{int(v)}</b></div>' for l, v, c in parts)
    return f'<div style="min-width:170px">{rows}</div>'


@as_img("width:100%;max-width:520px;display:block;margin:0 auto")
def radar(labels: list[str], values: list[float], color: str = VIOLET, size: int = 330, vmax: float = 10) -> str:
    n = len(labels)
    if n < 3:
        return ""
    cx = cy = size / 2
    rad = size / 2 - 62
    def pt(i, frac):
        a = -math.pi / 2 + 2 * math.pi * i / n
        return cx + rad * frac * math.cos(a), cy + rad * frac * math.sin(a)
    grid = ""
    for lv in (0.2, 0.4, 0.6, 0.8, 1.0):
        grid += '<polygon points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in (pt(i, lv) for i in range(n))) + f'" fill="none" stroke="{LINE}" stroke-width="1.2"/>'
    axes = "".join(f'<line x1="{cx}" y1="{cy}" x2="{pt(i, 1)[0]:.1f}" y2="{pt(i, 1)[1]:.1f}" stroke="{LINE}" stroke-width="1"/>' for i in range(n))
    poly = " ".join(f"{pt(i, max(0, v - 1) / (vmax - 1))[0]:.1f},{pt(i, max(0, v - 1) / (vmax - 1))[1]:.1f}" for i, v in enumerate(values))
    dots = "".join(f'<circle cx="{pt(i, max(0, v - 1) / (vmax - 1))[0]:.1f}" cy="{pt(i, max(0, v - 1) / (vmax - 1))[1]:.1f}" r="4.5" fill="{color}" stroke="#fff" stroke-width="2"/>'
                   for i, v in enumerate(values))
    txt = ""
    for i, lab in enumerate(labels):
        x, y = pt(i, 1.2)
        anchor = "middle" if abs(x - cx) < 12 else ("start" if x > cx else "end")
        short = lab if len(lab) <= 20 else lab[:19] + "…"
        words = short.split(" ")
        mid = len(words) // 2 if len(short) > 13 else len(words)
        l1, l2 = " ".join(words[:mid]), " ".join(words[mid:])
        txt += (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="14" font-weight="700" fill="{INK}">'
                f'<tspan x="{x:.1f}" dy="0">{esc(l1)}</tspan>' + (f'<tspan x="{x:.1f}" dy="16">{esc(l2)}</tspan>' if l2 else "") + "</text>")
    pad = 95
    return (f'<svg viewBox="{-pad} 0 {size + 2 * pad} {size}">{grid}{axes}'
            f'<polygon points="{poly}" fill="{color}" fill-opacity=".22" stroke="{color}" stroke-width="2.5" stroke-linejoin="round"/>{dots}{txt}</svg>')


def histogram(scores: list[float], hold: float, recommend: float, bins: int = 10, height: int = 150) -> str:
    counts = [0] * bins
    for s in scores:
        counts[min(bins - 1, int(s / (100 / bins)))] += 1
    mx = max(counts) or 1
    w = 100 / bins
    bars = ""
    for i, c in enumerate(counts):
        mid = (i + 0.5) * w
        col = DECISION["decline"][0] if mid < hold else DECISION["review"][0] if mid < recommend else DECISION["advance"][0]
        h = max(3, c / mx * (height - 34)) if c else 2
        bars += (f'<div style="flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:3px">'
                 f'<span style="font-size:.72rem;font-weight:900;color:{INK}">{c or ""}</span>'
                 f'<div style="width:78%;height:{h:.0f}px;background:{col};border-radius:7px 7px 3px 3px;opacity:{1 if c else .25}"></div></div>')
    axis = "".join(f'<span style="flex:1;text-align:left;font-size:.68rem;color:{MUTED}">{int(i * w)}</span>' for i in range(bins))
    return (f'<div style="position:relative;height:{height}px;display:flex;gap:6px;align-items:flex-end">{bars}'
            f'<i style="position:absolute;left:{hold}%;top:0;bottom:0;border-left:2px dashed {DECISION["review"][0]}88"></i>'
            f'<i style="position:absolute;left:{recommend}%;top:0;bottom:0;border-left:2px dashed {MINT}aa"></i></div>'
            f'<div style="display:flex;gap:6px;margin-top:4px">{axis}</div>')


def stacked_bar(parts: list[tuple[str, float]], height: int = 16) -> str:
    cols = AVATARS
    segs = "".join(f'<div title="{esc(l)} {w:g}%" style="width:{w}%;background:{cols[i % len(cols)]};height:100%"></div>' for i, (l, w) in enumerate(parts))
    key = "".join(f'<span style="display:inline-flex;align-items:center;gap:.35rem;margin:.2rem .9rem .2rem 0;font-size:.8rem;font-weight:700">'
                  f'<i style="width:10px;height:10px;border-radius:50%;background:{cols[i % len(cols)]};display:inline-block"></i>{esc(l)} <b>{w:g}%</b></span>'
                  for i, (l, w) in enumerate(parts))
    return (f'<div style="display:flex;height:{height}px;border-radius:999px;overflow:hidden;gap:2px;background:#e6f4ef">{segs}</div>'
            f'<div style="margin-top:.5rem">{key}</div>')


def scale(score: float, hold: float, recommend: float, highly: float) -> str:
    sc = max(0, min(100, score))
    return (f'<div style="position:relative;height:14px;border-radius:999px;overflow:hidden;background:#e3ecf6;margin-top:.9rem">'
            f'<div style="position:absolute;left:0;width:{hold}%;height:100%;background:#fbc9c9"></div>'
            f'<div style="position:absolute;left:{hold}%;width:{recommend - hold}%;height:100%;background:#fde3ae"></div>'
            f'<div style="position:absolute;left:{recommend}%;width:{100 - recommend}%;height:100%;background:#b6ecd9"></div></div>'
            f'<div style="position:relative;height:0"><i style="position:absolute;left:{sc}%;top:-24px;width:6px;height:34px;background:{INK};border-radius:4px;'
            f'transform:translateX(-3px);box-shadow:0 0 0 3px #fff"></i></div>'
            f'<div style="display:flex;font-size:.7rem;font-weight:700;color:{MUTED};margin-top:.5rem">'
            f'<span style="width:{hold}%">Does not move &lt; {hold:g}</span><span style="width:{recommend - hold}%">Review {hold:g}–{recommend:g}</span>'
            f'<span style="width:{100 - recommend}%">Moves forward ≥ {recommend:g} · Highly ≥ {highly:g}</span></div>')


def kpi(icon: str, value, label: str, bg: str, fg: str) -> str:
    return (f'<div class="gs-kpi"><div class="ic" style="background:{bg};color:{fg}">{icon}</div>'
            f'<div><div class="v">{esc(value)}</div><div class="l">{esc(label)}</div></div></div>')


def dim_bar_row(label: str, weight: float, raw: float, weighted: str = "", excluded: bool = False) -> str:
    col = MINT if raw >= 7 else "#f5a524" if raw >= 4 else "#ef5b5b"
    pct = max(0, (raw - 1) / 9 * 100)
    op = ".45" if excluded else "1"
    return (f'<div class="gs-dimrow" style="opacity:{op}"><div class="n">{esc(label)}</div>'
            f'<div class="w">{weight:g}%</div><div class="b"><i style="width:{pct:.0f}%;background:{col}"></i></div>'
            f'<div class="v">{raw:g}<span style="color:{MUTED};font-weight:700">/10</span></div></div>')


@as_img("width:100%;max-width:640px;display:block")
def trend(values: list[float], color: str = VIOLET, width: int = 560, height: int = 150) -> str:
    """Score history as a line with dots (0-100). One point draws a single dot."""
    if not values:
        return ""
    pad_l, pad_r, pad_t, pad_b = 34, 14, 14, 24
    w, h = width - pad_l - pad_r, height - pad_t - pad_b
    xs = [pad_l + (w * i / (len(values) - 1) if len(values) > 1 else w / 2) for i in range(len(values))]
    ys = [pad_t + h * (1 - max(0, min(100, v)) / 100) for v in values]
    grid = "".join(f'<line x1="{pad_l}" x2="{width - pad_r}" y1="{pad_t + h * (1 - g / 100):.1f}" y2="{pad_t + h * (1 - g / 100):.1f}" stroke="{LINE}"/>'
                   f'<text x="{pad_l - 6}" y="{pad_t + h * (1 - g / 100) + 4:.1f}" text-anchor="end" font-size="10" fill="{MUTED}">{g}</text>' for g in (0, 50, 100))
    line = "" if len(values) < 2 else f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))}" fill="none" stroke="{color}" stroke-width="3" stroke-linejoin="round"/>'
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="#fff" stroke="{color}" stroke-width="3"/>'
                   f'<text x="{x:.1f}" y="{y - 10:.1f}" text-anchor="middle" font-size="11" font-weight="900" fill="{INK}">{v:.0f}</text>' for x, y, v in zip(xs, ys, values))
    return f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}">{grid}{line}{dots}</svg>'


def table(headers: list[str], rows: list[list]) -> str:
    """CRM-style table: navy header. Cells are escaped; pass pre-built HTML via the Raw wrapper."""
    def cell(c):
        return c.html if isinstance(c, Raw) else esc(c)
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="gs-table"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


class Raw:
    """Marks a string as already-safe HTML for table()."""
    def __init__(self, html_: str):
        self.html = html_
