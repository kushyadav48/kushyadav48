#!/usr/bin/env python3
"""Generate the monochrome GitHub profile dashboard.

Fetches live public GitHub data for kushyadav48 and writes:
  - assets/*.svg, assets/repos/*.svg, assets/headings/*.svg
  - assets/icons/*.svg
  - assets/aeroplane-grid.gif (built from real contribution levels)
  - README.md
  - data/profile.json and data/contributions.json (cached source data)

No secrets are written to disk. GITHUB_TOKEN, if present, is only used as an
Authorization header for GitHub API requests.
"""
from __future__ import annotations

import base64
import html
import io
import json
import math
import os
import random
import re
import sys
import textwrap
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DATA = ROOT / "data"
ICONS = Path(__file__).resolve().parent / "icons"

# ---------------------------------------------------------------------------
# Confirmed profile configuration (from onboarding)
# ---------------------------------------------------------------------------
USER = "kushyadav48"
NAME = "Kush Yadav"
HEADLINE = "AI/ML Engineer | Generative AI | Agentic AI"
ABOUT = (
    "Building intelligent AI applications through machine learning, model fine-tuning, "
    "multi-agent workflows, and LLM-powered systems, with a focus on practical engineering "
    "and scalable solutions."
)
GITHUB_URL = "https://github.com/kushyadav48"
LINKEDIN_URL = "https://linkedin.com/in/kush-yadav-376772240"
AVATAR_URL = "https://avatars.githubusercontent.com/u/199627048?v=4&s=460"

# Pinned repositories on github.com/kushyadav48 (verified). The script also
# reads the live profile page and uses pinned repos when it can detect them.
FEATURED = ["Neural-Pilot", "Multi-agent-deep-researcher", "agentic_quant_lab"]

# Short summaries taken from each repository's own README (the GitHub
# description field is empty for these repos). Used only when the repo has no
# description set on GitHub.
README_SUMMARIES = {
    "Neural-Pilot": "Four LLM agents plan and reason while a deterministic engine runs scikit-learn, XGBoost and CatBoost workflows.",
    "Multi-agent-deep-researcher": "Cloud-first research system with CrewAI agents, MCP, Chroma RAG, semantic caching and deterministic routing.",
    "agentic_quant_lab": "Agentic quant research and trading lab with a typed FastAPI backend, backtests and Gemini strategy interpretation.",
}

# Monochrome palette
BLACK = "#000000"
DEEP = "#0A0A0A"
CHARCOAL = "#151515"
GRAPHITE = "#222222"
BORDER = "#333333"
SLATE = "#666666"
SILVER = "#A6A6A6"
LIGHT = "#D0D0D0"
WHITE = "#FFFFFF"

SANS = "'Segoe UI', 'Inter', 'Helvetica Neue', Arial, sans-serif"
MONO = "'Cascadia Mono', 'Consolas', 'SFMono-Regular', Menlo, 'DejaVu Sans Mono', monospace"

# Custom monochrome glyphs (24x24 viewBox, stroke style)
GLYPHS = {
    "star": '<path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.2 1 5.9L12 17l-5.2 2.8 1-5.9L3.5 9.7l5.9-.8L12 3.5Z"/>',
    "grid": '<rect x="3.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.5" fill="#D0D0D0" stroke="none"/>',
    "repo": '<path d="M5.5 4.5A2 2 0 0 1 7.5 2.5h11v16h-11a2 2 0 0 0-2 2v-16Z"/><path d="M5.5 18.5a2 2 0 0 1 2-2h11"/><path d="M9.5 6.5h5"/>',
    "users": '<circle cx="9" cy="8" r="3.2"/><path d="M2.8 20c0-3.4 2.8-5.6 6.2-5.6s6.2 2.2 6.2 5.6"/><circle cx="17.2" cy="9" r="2.6"/><path d="M16 14.6c2.9.2 5.2 2 5.2 5.4"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1.2 1.2"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3A4 4 0 0 0 11 18.7l1.2-1.2"/>',
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def svg_doc(w: int, h: int, body: str, defs: str = "", label: str = "") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img"'
        + (f' aria-label="{esc(label)}"' if label else "")
        + f">{'<defs>' + defs + '</defs>' if defs else ''}{body}</svg>\n"
    )


def text(x, y, s, size, fill=WHITE, weight=400, anchor=None, mono=False, spacing=None, opacity=None):
    attrs = [
        f'x="{x}"', f'y="{y}"', f'font-family="{MONO if mono else SANS}"',
        f'font-size="{size}"', f'fill="{fill}"', f'font-weight="{weight}"',
    ]
    if anchor:
        attrs.append(f'text-anchor="{anchor}"')
    if spacing is not None:
        attrs.append(f'letter-spacing="{spacing}"')
    if opacity is not None:
        attrs.append(f'opacity="{opacity}"')
    return f"<text {' '.join(attrs)}>{esc(s)}</text>"


def glyph_group(name: str, x: float, y: float, size: float = 24, color: str = LIGHT, stroke: float = 1.7) -> str:
    """Place a custom glyph or a simple-icons logo in a size x size box at (x, y)."""
    if name.startswith("g:"):
        key = name[2:]
        inner = GLYPHS[key]
        return (
            f'<g transform="translate({x} {y}) scale({size / 24})" fill="none" stroke="{color}" '
            f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{inner}</g>'
        )
    icon_file = ICONS / f"{name}.svg"
    if not icon_file.exists():
        return glyph_group("g:link", x, y, size, color, stroke)
    raw = icon_file.read_text(encoding="utf-8")
    m = re.search(r'<path[^>]*\bd="([^"]+)"', raw)
    if not m:
        return glyph_group("g:link", x, y, size, color, stroke)
    return (
        f'<g transform="translate({x} {y}) scale({size / 24})">'
        f'<path d="{m.group(1)}" fill="{color}"/></g>'
    )


def circuit_lines(seed: int, w: int, h: int, count: int = 7, color: str = GRAPHITE) -> str:
    rng = random.Random(seed)
    out = []
    for _ in range(count):
        x = rng.randint(20, w - 20)
        y = rng.randint(20, h - 20)
        segs = rng.randint(2, 4)
        pts = [(x, y)]
        for _ in range(segs):
            if rng.random() < 0.5:
                x += rng.choice([-1, 1]) * rng.randint(18, 70)
            else:
                y += rng.choice([-1, 1]) * rng.randint(12, 44)
            x = max(10, min(w - 10, x))
            y = max(10, min(h - 10, y))
            pts.append((x, y))
        d = " ".join(f"{px},{py}" for px, py in pts)
        out.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="1"/>')
        out.append(f'<circle cx="{pts[-1][0]}" cy="{pts[-1][1]}" r="2.2" fill="{DEEP}" stroke="{color}" stroke-width="1"/>')
    return "".join(out)


# ---------------------------------------------------------------------------
# Data fetching
# ---------------------------------------------------------------------------
def http_get(url: str, api: bool = False) -> tuple[str, dict]:
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "kushyadav48-profile-generator")
    if api:
        req.add_header("Accept", "application/vnd.github+json")
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=40) as resp:
        return resp.read().decode("utf-8", "replace"), dict(resp.headers)


def fetch_user() -> dict:
    body, _ = http_get(f"https://api.github.com/users/{USER}", api=True)
    return json.loads(body)


def fetch_repos() -> list[dict]:
    repos: list[dict] = []
    url = f"https://api.github.com/users/{USER}/repos?per_page=100&sort=updated&type=owner"
    while url:
        body, headers = http_get(url, api=True)
        repos.extend(json.loads(body))
        link = headers.get("Link", "")
        nxt = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = nxt.group(1) if nxt else ""
    return repos


def fetch_pinned(owned: list[dict]) -> list[str]:
    try:
        page, _ = http_get(f"https://github.com/{USER}")
    except Exception:
        return [n for n in FEATURED if any(r["name"] == n for r in owned)]
    found = set(re.findall(rf'/{USER}/([A-Za-z0-9_.-]+)', page))
    names = [r["name"] for r in owned if r["name"] in found]
    # If the page links every repo, treat the layout as unrecognised and use
    # the verified pinned list instead.
    if not names or len(names) > 6:
        names = [n for n in FEATURED if any(r["name"] == n for r in owned)]
    order = {n: i for i, n in enumerate(FEATURED)}
    names.sort(key=lambda n: (order.get(n, 99), n.lower()))
    return names


def fetch_contributions() -> dict:
    page, _ = http_get(f"https://github.com/users/{USER}/contributions")
    days = re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*?data-level="(\d)"', page)
    m = re.search(
        r'id="js-contribution-activity-description"[^>]*>\s*([\d,]+)\s*contributions', page, re.S
    )
    if not days:
        raise RuntimeError("No contribution calendar found on the public contributions page.")
    total = int(m.group(1).replace(",", "")) if m else sum(1 for _, lvl in days if lvl != "0")
    return {
        "total": total,
        "days": [[d, int(lvl)] for d, lvl in days],
        "source": f"https://github.com/users/{USER}/contributions",
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def fetch_avatar() -> Path:
    path = ASSETS / "avatar.png"
    try:
        req = urllib.request.Request(AVATAR_URL, headers={"User-Agent": "kushyadav48-profile-generator"})
        with urllib.request.urlopen(req, timeout=40) as resp:
            path.write_bytes(resp.read())
    except Exception as exc:
        if not path.exists():
            raise RuntimeError("Avatar download failed and no local avatar exists.") from exc
        print(f"warn: avatar refresh failed ({exc}); using cached avatar")
    return path


# ---------------------------------------------------------------------------
# Asset builders
# ---------------------------------------------------------------------------
def build_profile_card(avatar_path: Path) -> str:
    w, h = 1200, 348
    # Grayscale the avatar in memory so the card stays fully monochrome.
    av = Image.open(avatar_path).convert("RGB").convert("L").convert("RGB")
    buf = io.BytesIO()
    av.save(buf, format="PNG")
    avatar_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    defs = f"""
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{DEEP}"/><stop offset="0.5" stop-color="{BLACK}"/><stop offset="1" stop-color="{DEEP}"/>
    </linearGradient>
    <radialGradient id="halo" cx="0.18" cy="0.45" r="0.55">
      <stop offset="0" stop-color="#2A2A2A" stop-opacity="0.85"/><stop offset="1" stop-color="#000000" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="avEdge" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{SILVER}"/><stop offset="0.5" stop-color="{BORDER}"/><stop offset="1" stop-color="{SILVER}"/>
    </linearGradient>
    <clipPath id="avClip"><rect x="62" y="92" width="164" height="164" rx="20"/></clipPath>
    """
    body = []
    body.append(f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="18" fill="url(#bg)" stroke="{BORDER}" stroke-width="1.5"/>')
    body.append(f'<rect x="10" y="10" width="{w-20}" height="{h-20}" rx="12" fill="none" stroke="#1D1D1D" stroke-width="1"/>')
    body.append(f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="18" fill="url(#halo)"/>')
    body.append(circuit_lines(11, w, h, count=6, color="#1F1F1F"))
    # avatar frame
    body.append(f'<rect x="52" y="82" width="184" height="184" rx="26" fill="none" stroke="{GRAPHITE}" stroke-width="1"/>')
    body.append(f'<rect x="62" y="92" width="164" height="164" rx="20" fill="{CHARCOAL}"/>')
    body.append(
        f'<image x="62" y="92" width="164" height="164" preserveAspectRatio="xMidYMid slice" '
        f'clip-path="url(#avClip)" href="data:image/png;base64,{avatar_b64}"/>'
    )
    body.append(f'<rect x="62" y="92" width="164" height="164" rx="20" fill="none" stroke="url(#avEdge)" stroke-width="2"/>')
    # divider
    body.append(f'<line x1="276" y1="70" x2="276" y2="286" stroke="{GRAPHITE}" stroke-width="1"/>')
    # text block
    x = 304
    body.append(text(x, 84, "PROFILE IDENTITY", 13, SLATE, 500, mono=True, spacing=2.4))
    body.append(text(x, 150, NAME, 56, WHITE, 700, spacing=-0.5))
    body.append(text(x, 188, f"@{USER}", 21, SILVER, 500, mono=True, spacing=0.6))
    # small tag next to handle
    body.append(f'<rect x="{x + 172}" y="170" width="132" height="25" rx="12.5" fill="{CHARCOAL}" stroke="{BORDER}" stroke-width="1"/>')
    body.append(f'<circle cx="{x + 188}" cy="182.5" r="3.4" fill="{SILVER}"/>')
    body.append(text(x + 198, 187, "AI / ML ENGINEER", 10.5, LIGHT, 600, mono=True, spacing=1.2))
    body.append(text(x, 230, HEADLINE, 21.5, LIGHT, 600, spacing=0.2))
    # about
    wrap = textwrap.wrap(ABOUT, width=100)
    for i, line in enumerate(wrap[:2]):
        body.append(text(x, 266 + i * 25, line, 16, SILVER, 400))
    body.append(text(x, 324, "FUTURISTIC PROFILE DASHBOARD · MONOCHROME EDITION", 10.5, "#4A4A4A", 500, mono=True, spacing=1.8))
    # decorative social glyphs (visual only; banner itself links to GitHub)
    for i, icon in enumerate(["linkedin", "github"]):
        cx = 1112 - i * 44
        body.append(f'<circle cx="{cx}" cy="286" r="16" fill="{CHARCOAL}" stroke="{BORDER}" stroke-width="1"/>')
        body.append(glyph_group(icon, cx - 8.5, 277.5, 17, SILVER))
    return svg_doc(w, h, "".join(body), defs, f"{NAME} — {HEADLINE}")


def build_heading(index: str, title: str, subtitle: str) -> str:
    w, h = 1200, 92
    defs = f'<linearGradient id="hg" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{CHARCOAL}"/><stop offset="1" stop-color="{DEEP}"/></linearGradient>'
    body = [
        f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="12" fill="{BLACK}" stroke="{BORDER}" stroke-width="1.2"/>',
        f'<rect x="22" y="22" width="4" height="48" rx="2" fill="{SILVER}"/>',
        text(42, 37, index, 12, SLATE, 500, mono=True, spacing=2),
        text(42, 68, title, 27, WHITE, 700, mono=True, spacing=2.4),
        f'<line x1="42" y1="78" x2="600" y2="78" stroke="{GRAPHITE}" stroke-width="1"/>',
        f'<rect x="610" y="74" width="8" height="8" fill="{BLACK}" stroke="{SILVER}" stroke-width="1.2"/>',
        f'<line x1="626" y1="78" x2="{w-30}" y2="78" stroke="#1E1E1E" stroke-width="1"/>',
        text(w - 30, 52, subtitle, 14, SLATE, 400, anchor="end"),
    ]
    return svg_doc(w, h, "".join(body), defs, title)


def format_date(iso: str | None) -> str:
    if not iso:
        return "Unknown"
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return dt.strftime("%b %d, %Y").replace(" 0", " ")


def build_repo_card(repo: dict, index: int, summary: str) -> str:
    w, h = 570, 212
    defs = f"""
    <linearGradient id="rc" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#191919"/><stop offset="1" stop-color="{DEEP}"/>
    </linearGradient>
    <linearGradient id="top" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="{SILVER}"/><stop offset="0.6" stop-color="{BORDER}"/><stop offset="1" stop-color="{DEEP}"/>
    </linearGradient>
    """
    desc = repo.get("description")
    has_desc = bool(desc and str(desc).strip("_ "))
    if not has_desc:
        desc = summary or "No description set on GitHub."
    desc_lines = textwrap.wrap(desc, width=66)[:2]
    desc_text = desc_lines[0] + ("…" if len(desc_lines) == 1 and len(desc) > 66 else "")
    lines = desc_lines if len(desc_lines) == 2 else [desc_lines[0]] if desc_lines else [""]
    if len(lines) == 1 and desc_text != lines[0]:
        lines = [desc_text]
    lang = repo.get("language") or "Other"
    stars = repo.get("stargazers_count", 0)
    forks = repo.get("forks_count", 0)
    updated = format_date(repo.get("pushed_at") or repo.get("updated_at"))

    body = [
        f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="14" fill="url(#rc)" stroke="{BORDER}" stroke-width="1.2"/>',
        f'<line x1="24" y1="1.6" x2="{w-24}" y2="1.6" stroke="url(#top)" stroke-width="2"/>',
        f'<rect x="14" y="14" width="{w-28}" height="{h-28}" rx="9" fill="none" stroke="#1C1C1C" stroke-width="1"/>',
        glyph_group("g:repo", 26, 24, 21, SILVER, 1.6),
        text(56, 42, repo["name"], 22, WHITE, 700, spacing=-0.2),
        text(w - 26, 40, f"0{index + 1} · PINNED", 10.5, "#4A4A4A", 500, anchor="end", mono=True, spacing=1.6),
        text(26, 62, f"{USER} /", 11.5, SLATE, 400, mono=True),
    ]
    for i, line in enumerate(lines[:2]):
        body.append(text(26, 90 + i * 23, line, 15, SILVER, 400))
    body += [
        f'<line x1="26" y1="140" x2="{w-26}" y2="140" stroke="{GRAPHITE}" stroke-width="1"/>',
        f'<circle cx="32" cy="164" r="4.6" fill="{SILVER}"/>',
        text(43, 168.5, lang, 13.5, LIGHT, 600),
        text(152, 168.5, "★", 13, SILVER, 400),
        text(166, 168.5, str(stars), 13.5, LIGHT, 500),
        text(224, 168.5, "⑂", 13, SILVER, 400),
        text(240, 168.5, str(forks), 13.5, LIGHT, 500),
        text(300, 168.5, f"Updated {updated}", 12.5, SLATE, 400),
        text(w - 26, 168.5, "OPEN ↗", 11, SILVER, 600, anchor="end", mono=True, spacing=1.2),
        text(26, 196, "GITHUB DESCRIPTION" if has_desc else "README SUMMARY", 9, "#444444", 500, mono=True, spacing=1.6),
    ]
    return svg_doc(w, h, "".join(body), defs, f"{repo['name']} repository card")


def build_explore_card() -> str:
    w, h = 570, 212
    defs = f'<linearGradient id="ec" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#171717"/><stop offset="1" stop-color="{BLACK}"/></linearGradient>'
    body = [
        f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="14" fill="url(#ec)" stroke="{BORDER}" stroke-width="1.2" stroke-dasharray="5 5"/>',
        glyph_group("github", 26, 26, 26, SILVER),
        text(62, 44, "MORE ON GITHUB", 19, WHITE, 700, mono=True, spacing=1.6),
        text(26, 88, "Explore every public repository on my GitHub profile.", 15, SILVER, 400),
        text(26, 112, "Pinned projects are shown on this dashboard.", 14, SLATE, 400),
        f'<line x1="26" y1="140" x2="{w-26}" y2="140" stroke="{GRAPHITE}" stroke-width="1"/>',
        text(26, 168, f"github.com/{USER}?tab=repositories", 13, LIGHT, 500, mono=True),
        text(w - 26, 168, "VISIT ↗", 11, SILVER, 600, anchor="end", mono=True, spacing=1.4),
        text(26, 195, "EXTERNAL LINK · REPOSITORIES", 9, "#444444", 500, mono=True, spacing=1.6),
    ]
    return svg_doc(w, h, "".join(body), defs, "Explore more repositories on GitHub")


def build_stats_svg(user: dict, stars: int, contributions: int, repo_count: int, updated: str) -> str:
    w, h = 1200, 252
    defs = f'<linearGradient id="sp" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{DEEP}"/><stop offset="1" stop-color="{BLACK}"/></linearGradient>'
    body = [
        f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="16" fill="url(#sp)" stroke="{BORDER}" stroke-width="1.2"/>',
        text(34, 46, "Profile Signal", 26, WHITE, 700, spacing=-0.2),
        text(34, 68, "Live GitHub stats", 13.5, SLATE, 400, mono=True, spacing=0.8),
        text(w - 34, 44, f"UPDATED · {updated}", 11, "#555555", 500, anchor="end", mono=True, spacing=1.6),
    ]
    cards = [
        ("STARS", stars, "g:star", "across public repositories", min(1.0, stars / 10)),
        ("CONTRIBUTIONS", contributions, "g:grid", "in the last 12 months (public)", min(1.0, contributions / 365)),
        ("REPOSITORIES", repo_count, "g:repo", "public repositories", min(1.0, repo_count / 20)),
        ("FOLLOWERS", user.get("followers", 0), "g:users", "GitHub followers", min(1.0, user.get("followers", 0) / 10)),
    ]
    cw, ch, gap, x0, y0 = 268, 134, 16, 34, 88
    for i, (label, value, icon, sub, ratio) in enumerate(cards):
        x = x0 + i * (cw + gap)
        body += [
            f'<rect x="{x}" y="{y0}" width="{cw}" height="{ch}" rx="12" fill="{CHARCOAL}" stroke="{BORDER}" stroke-width="1.1"/>',
            f'<line x1="{x+18}" y1="{y0+1.4}" x2="{x+cw-18}" y2="{y0+1.4}" stroke="#2C2C2C" stroke-width="1.4"/>',
            text(x + 20, y0 + 27, label, 11, SLATE, 500, mono=True, spacing=1.8),
            f'<g opacity="0.95">{glyph_group(icon, x + cw - 42, y0 + 16, 20, SILVER, 1.5)}</g>',
            text(x + 20, y0 + 76, f"{value:,}", 42, WHITE, 700, spacing=-1),
            f'<rect x="{x+20}" y="{y0+96}" width="{cw-40}" height="3" rx="1.5" fill="{GRAPHITE}"/>',
            f'<rect x="{x+20}" y="{y0+96}" width="{max(3, round((cw-40) * ratio))}" height="3" rx="1.5" fill="{SILVER}"/>',
            text(x + 20, y0 + 118, sub, 11, "#5C5C5C", 400),
        ]
    body.append(text(34, h - 14, "SOURCE · GitHub REST API + public contribution calendar", 10, "#444444", 500, mono=True, spacing=1.2))
    body.append(text(w - 34, h - 14, "MONOCHROME TELEMETRY", 10, "#444444", 500, anchor="end", mono=True, spacing=1.6))
    return svg_doc(w, h, "".join(body), defs, "Profile Signal statistics")


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")





def build_pill(label: str, icon: str, url: str, alt: str) -> str:
    h = 42
    font = 14.5
    text_w = sum(1 if ch in "ilI.,:;'|" else 1.12 if ch in "mwMW" else 0.62 for ch in label) * font
    w = int(46 + text_w + 20)
    body = [
        f'<rect x="0.6" y="0.6" width="{w-1.2}" height="{h-1.2}" rx="21" fill="{CHARCOAL}" stroke="{SILVER}" stroke-width="1.1"/>',
        glyph_group(icon, 15, 11.5, 19, LIGHT),
        text(43, 26.5, label, font, "#EDEDED", 600),
        text(w - 14, 26.5, "↗", 13, SLATE, 500, anchor="end"),
    ]
    return svg_doc(w, h, "".join(body), "", alt)


def build_footer() -> str:
    w, h = 1200, 84
    defs = f'<linearGradient id="fg" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{DEEP}"/><stop offset="0.5" stop-color="{CHARCOAL}"/><stop offset="1" stop-color="{DEEP}"/></linearGradient>'
    body = [
        f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="14" fill="url(#fg)" stroke="{BORDER}" stroke-width="1.2"/>',
        glyph_group("github", 494, 20, 22, SILVER),
        text(526, 38, f"GitHub @{USER}", 18, WHITE, 600, spacing=0.2),
        text(w // 2, 62, f"github.com/{USER}", 12, SLATE, 500, anchor="middle", mono=True, spacing=1.4),
        text(34, 44, "PROFILE · END", 10, "#444444", 500, mono=True, spacing=1.6),
        text(w - 34, 44, "END · 007", 10, "#444444", 500, anchor="end", mono=True, spacing=1.6),
    ]
    return svg_doc(w, h, "".join(body), defs, f"GitHub @{USER}")


# ---------------------------------------------------------------------------
# Aeroplane contribution-grid GIF
# ---------------------------------------------------------------------------
WEEKDAY_ORDER = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
# Original GitHub contribution greens (dark theme)
LEVEL_COLORS = ["#161B22", "#0E4429", "#006D32", "#26A641", "#39D353"]


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = []
    win = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    candidates += [
        win / ("consolab.ttf" if bold else "consola.ttf"),
        win / "bahnschrift.ttf",
        win / "arial.ttf",
    ]
    candidates += [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"),
    ]
    for path in candidates:
        try:
            if path.exists():
                return ImageFont.truetype(str(path), size)
        except Exception:
            continue
    return ImageFont.load_default()


def _make_plane(size: int = 48) -> tuple[Image.Image, Image.Image]:
    """Return (plane RGBA, glow RGBA), both size x size, pointing right."""
    ss = 4
    S = size * ss
    cx = cy = S / 2
    u = S / 48.0  # one final pixel in supersampled units

    def pt(x, y):
        return (cx + x * u, cy + y * u)

    mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(mask)
    # main wings (swept back)
    md.polygon([pt(2, -2.5), pt(-8, -17), pt(-13, -17), pt(-7, -2.5)], fill=255)
    md.polygon([pt(2, 2.5), pt(-8, 17), pt(-13, 17), pt(-7, 2.5)], fill=255)
    # tail wings
    md.polygon([pt(-9, -2), pt(-15, -9), pt(-18.5, -9), pt(-14, -2)], fill=255)
    md.polygon([pt(-9, 2), pt(-15, 9), pt(-18.5, 9), pt(-14, 2)], fill=255)
    # fuselage
    md.polygon(
        [pt(20, 0), pt(14, -2.4), pt(5, -3.6), pt(-7, -3.2), pt(-15, -1.6), pt(-19, -1.2),
         pt(-19, 1.2), pt(-15, 1.6), pt(-7, 3.2), pt(5, 3.6), pt(14, 2.4)],
        fill=255,
    )

    # metallic vertical gradient
    grad = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / max(1, S - 1)
        # bright top, silver body, darker bottom
        if t < 0.45:
            v = int(238 - (238 - 196) * (t / 0.45))
        elif t < 0.6:
            v = int(210 - (210 - 120) * ((t - 0.45) / 0.15))
        else:
            v = int(120 - (120 - 150) * ((t - 0.6) / 0.4))
        gd.line([(0, y), (S, y)], fill=(v, v, v, 255))
    plane = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    plane.paste(grad, (0, 0), mask)

    pd = ImageDraw.Draw(plane)
    # wing edge lines
    edge = (60, 60, 60, 230)
    pd.line([pt(1, -3), pt(-8, -16.5), pt(-12, -16.5)], fill=edge, width=max(1, int(0.9 * u)))
    pd.line([pt(1, 3), pt(-8, 16.5), pt(-12, 16.5)], fill=edge, width=max(1, int(0.9 * u)))
    # cockpit
    pd.ellipse([pt(8, -2.2)[0], pt(8, -2.2)[1], pt(14.5, 2.2)[0], pt(14.5, 2.2)[1]], fill=(30, 30, 30, 255))
    pd.ellipse([pt(10, -1.4)[0], pt(10, -1.4)[1], pt(13.2, -0.2)[0], pt(13.2, -0.2)[1]], fill=(245, 245, 245, 255))
    # nose highlight
    pd.line([pt(18.6, 0), pt(11, -2.2)], fill=(255, 255, 255, 230), width=max(1, int(0.8 * u)))
    # wing highlight
    pd.line([pt(0, -3.2), pt(-8.6, -15.6)], fill=(240, 240, 240, 200), width=max(1, int(0.8 * u)))
    pd.line([pt(0, 3.2), pt(-8.6, 15.6)], fill=(200, 200, 200, 170), width=max(1, int(0.8 * u)))

    plane = plane.resize((size, size), Image.LANCZOS)
    alpha = plane.split()[3]
    glow_alpha = alpha.filter(ImageFilter.GaussianBlur(5)).point(lambda v: min(255, int(v * 0.85)))
    glow = Image.new("RGBA", (size, size), (190, 190, 190, 0))
    glow.putalpha(glow_alpha)
    return plane, glow


def build_contribution_grid(contrib: dict, profile: dict, updated: str) -> Path:
    """Render a looping GIF: an aeroplane flies over the real contribution grid
    and fires a shot at every day that has commits. Cells use GitHub green."""
    W, H = 1200, 392
    out_path = ASSETS / "aeroplane-grid.gif"

    # Layout contribution days onto a Sunday-first 53 x 7 grid
    day_map: dict[str, int] = {d: lvl for d, lvl in contrib["days"]}
    dates = sorted(day_map)
    start = datetime.fromisoformat(dates[0]).date()
    # align to Sunday
    start = start.fromordinal(start.toordinal() - ((start.weekday() + 1) % 7))
    cols, rows = 53, 7
    grid = [[0] * cols for _ in range(rows)]
    for ds, lvl in day_map.items():
        d = datetime.fromisoformat(ds).date()
        delta = (d - start).days
        c, r = delta // 7, (d.weekday() + 1) % 7
        if 0 <= c < cols and 0 <= r < rows:
            grid[r][c] = lvl

    active_days = sum(1 for r in grid for v in r if v > 0)
    total = contrib["total"]
    repo_count = profile.get("public_repo_count", 0)

    cell, pitch = 16, 20
    grid_w = cols * pitch - (pitch - cell)
    grid_h = rows * pitch - (pitch - cell)
    gx = (W - grid_w) // 2  # 68
    gy = 156

    f_title = _load_font(23, True)
    f_small = _load_font(12, False)
    f_small_b = _load_font(12, True)
    f_mid = _load_font(13, False)
    f_mid_b = _load_font(13, True)

    base = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    d = ImageDraw.Draw(base)
    # panel
    d.rounded_rectangle([1, 1, W - 2, H - 2], radius=16, fill=(0, 0, 0, 255), outline=(51, 51, 51, 255), width=2)
    d.rounded_rectangle([10, 10, W - 11, H - 11], radius=11, outline=(24, 24, 24, 255), width=1)

    # header
    d.text((56, 28), "CONTRIBUTION_GRID", font=f_title, fill=(255, 255, 255, 255))
    d.text((56, 64), "PUBLIC CONTRIBUTION CALENDAR · REAL DATA", font=f_small, fill=(102, 102, 102, 255))
    d.text((W - 56, 34), "LAST 12 MONTHS", font=f_small_b, fill=(166, 166, 166, 255), anchor="ra")
    d.text((W - 56, 60), f"{dates[0]}  →  {dates[-1]}", font=f_small, fill=(102, 102, 102, 255), anchor="ra")
    d.line([(56, 96), (W - 56, 96)], fill=(34, 34, 34, 255), width=1)

    # grid panel backdrop for contrast
    d.rounded_rectangle([gx - 18, gy - 16, gx + grid_w + 18, gy + grid_h + 16], radius=12, fill=(10, 10, 10, 255), outline=(28, 28, 28, 255), width=1)

    # cells
    for r in range(rows):
        for c in range(cols):
            lvl = grid[r][c]
            x = gx + c * pitch
            y = gy + r * pitch
            d.rounded_rectangle([x, y, x + cell - 1, y + cell - 1], radius=3, fill=LEVEL_COLORS[lvl])

    # subtle corner ticks of grid
    d.line([(gx - 18, gy - 8), (gx - 10, gy - 8), (gx - 10, gy - 16)], fill=(51, 51, 51, 255), width=1)
    d.line([(gx + grid_w + 18, gy + grid_h + 8), (gx + grid_w + 10, gy + grid_h + 8), (gx + grid_w + 10, gy + grid_h + 16)], fill=(51, 51, 51, 255), width=1)

    # legend + footer
    ly = 330
    d.text((56, ly), "LESS", font=f_small, fill=(102, 102, 102, 255))
    lx = 100
    for i, col in enumerate(LEVEL_COLORS):
        rgb = tuple(int(col[i2:i2 + 2], 16) for i2 in (1, 3, 5))
        d.rounded_rectangle([lx + i * 19, ly - 2, lx + i * 19 + 12, ly + 10], radius=2, fill=rgb + (255,))
    d.text((lx + 5 * 19 + 4, ly), "MORE", font=f_small, fill=(102, 102, 102, 255))
    d.text((W - 56, ly), f"{total} CONTRIBUTIONS  ·  {active_days} ACTIVE DAYS  ·  {repo_count} PUBLIC REPOS", font=f_small, fill=(102, 102, 102, 255), anchor="ra")
    d.line([(56, 354), (W - 56, 354)], fill=(34, 34, 34, 255), width=1)
    d.text((56, H - 18), "ACTIVITY MATRIX · REAL COMMIT DATA", font=_load_font(10, False), fill=(68, 68, 68, 255))
    d.text((W - 56, H - 18), f"UPDATED {updated}", font=_load_font(10, False), fill=(68, 68, 68, 255), anchor="ra")

    # pre-render plane
    P = 42
    plane_img, plane_glow = _make_plane(P)
    y_plane = 120.0

    # frames
    NF = 96
    period_s = 4.8
    span = W + 140

    def plane_pos(f: float) -> tuple[float, float]:
        u = (f / NF) % 1.0
        return -70 + span * u, y_plane

    # One shot per day that has commits. The plane fires when it passes the
    # column of that day.
    shots: list[tuple[float, float, float, int]] = []
    for r in range(rows):
        for c in range(cols):
            lvl = grid[r][c]
            if lvl <= 0:
                continue
            cx = gx + c * pitch + (cell - 1) / 2
            cy = gy + r * pitch + (cell - 1) / 2
            fire_frame = ((cx + 70) / span) * NF
            shots.append((fire_frame, cx, cy, lvl))

    T_BULLET = 5
    T_IMPACT = 7
    frames = []
    for f in range(NF):
        frame = base.copy()
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)

        # soft grey trail behind the plane (in the lane above the grid)
        px, py = plane_pos(f)
        for k in range(1, 18):
            bx, _by = plane_pos(f - k)
            if bx < -30:
                continue
            t = 1 - k / 18
            alpha = int(70 * (t ** 2.2))
            rad = 1.0 + 2.2 * t
            od.ellipse([bx - rad, py - rad, bx + rad, py + rad], fill=(200, 200, 200, alpha))

        # shots: tracer from the plane down to the commit day, then impact
        for fire_frame, cx, cy, lvl in shots:
            df = (f - fire_frame) % NF
            if df <= T_BULLET:
                ty = y_plane + (df / T_BULLET) * (cy - y_plane)
                od.line([(cx, y_plane + 2), (cx, ty)], fill=(120, 230, 150, 110), width=2)
                rad = 4.0 if lvl >= 3 else 3.2
                od.ellipse([cx - rad * 1.9, ty - rad * 1.9, cx + rad * 1.9, ty + rad * 1.9], fill=(57, 211, 83, 95))
                od.ellipse([cx - rad, ty - rad, cx + rad, ty + rad], fill=(236, 255, 242, 255))
            elif df <= T_BULLET + T_IMPACT:
                p = (df - T_BULLET) / T_IMPACT
                a = int(235 * (1 - p) ** 1.4)
                rad = 3 + 11 * p
                od.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=(130, 255, 160, a), width=2)
                if p < 0.35:
                    half = (cell - 1) / 2
                    od.rounded_rectangle(
                        [cx - half, cy - half, cx + half, cy + half], radius=3,
                        fill=(225, 255, 235, int(190 * (1 - p / 0.35))),
                    )

        frame = Image.alpha_composite(frame, overlay)

        # paste plane glow + plane
        ox, oy = int(round(px - P / 2)), int(round(py - P / 2))
        if -P < ox < W + P and -P < oy < H + P:
            frame.alpha_composite(plane_glow, (ox, oy))
            frame.alpha_composite(plane_img, (ox, oy))

        frames.append(frame.convert("RGB"))

    # adaptive palette keeps the GitHub greens and the grey panel clean
    pal_frames = [
        fr.quantize(colors=48, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        for fr in frames
    ]
    pal_frames[0].save(
        out_path,
        save_all=True,
        append_images=pal_frames[1:],
        duration=int(period_s * 1000 / NF),
        loop=0,
        optimize=True,
        disposal=1,
    )
    return out_path


# ---------------------------------------------------------------------------
# README
# ---------------------------------------------------------------------------
def build_readme(pinned: list[dict], summaries: dict[str, str]) -> str:
    L: list[str] = []
    a = L.append
    a("<!-- Generated by scripts/generate_assets.py. Assets refresh through GitHub Actions. -->")
    a("")
    a('<a href="https://github.com/kushyadav48">')
    a('  <img src="assets/profile-card.svg" width="100%" alt="Kush Yadav — AI/ML Engineer | Generative AI | Agentic AI">')
    a("</a>")
    a("")
    a("<p>")
    a('  <a href="https://linkedin.com/in/kush-yadav-376772240"><img src="assets/icons/linkedin-pill.svg" height="38" alt="LinkedIn — Kush Yadav"></a>')
    a("  &nbsp;")
    a('  <a href="https://github.com/kushyadav48"><img src="assets/icons/github-pill.svg" height="38" alt="GitHub — kushyadav48"></a>')
    a("</p>")
    a("")
    a('<img src="assets/headings/projects.svg" width="100%" alt="PROJECTS">')
    a("")
    # Two cards per row: each pinned project sits beside the next card, and the
    # "More on GitHub" card fills the last slot.
    cards = [
        f'<a href="{esc(r["html_url"])}"><img src="assets/repos/{slugify(r["name"])}.svg" width="48%" alt="{esc(r["name"])} — {esc(r.get("language") or "Repository")} repository"></a>'
        for r in pinned[:3]
    ]
    cards.append('<a href="https://github.com/kushyadav48?tab=repositories"><img src="assets/repos/explore.svg" width="48%" alt="More repositories on GitHub"></a>')
    for i in range(0, len(cards), 2):
        a('<p align="center">' + " ".join(cards[i:i + 2]) + "</p>")
        a("")
    a('<img src="assets/headings/activity.svg" width="100%" alt="ACTIVITY_MATRIX">')
    a("")
    a('<img src="assets/aeroplane-grid.gif" width="100%" alt="Animated aeroplane flying over the real green GitHub contribution grid and firing at days with commits">')
    a("")
    a('<img src="assets/stats.svg" width="100%" alt="Profile Signal — Stars, Contributions, Repositories and Followers">')
    a("")
    a('<p><a href="https://github.com/kushyadav48"><img src="assets/footer.svg" width="100%" alt="GitHub @kushyadav48"></a></p>')
    a("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> int:
    for folder in [ASSETS / "repos", ASSETS / "headings", ASSETS / "icons", DATA]:
        folder.mkdir(parents=True, exist_ok=True)

    print("Fetching GitHub data...")
    user = fetch_user()
    owned = fetch_repos()
    owned_by_name = {r["name"]: r for r in owned}
    pinned_names = fetch_pinned(owned)
    pinned_repos = [owned_by_name[n] for n in pinned_names if n in owned_by_name]
    contrib = fetch_contributions()
    avatar_path = fetch_avatar()

    stars = sum(r.get("stargazers_count", 0) for r in owned if not r.get("fork"))
    public_repo_count = user.get("public_repos", len(owned))
    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    profile_cache = {
        "login": user.get("login"),
        "name": NAME,
        "avatar_url": user.get("avatar_url"),
        "public_repos": public_repo_count,
        "followers": user.get("followers", 0),
        "total_stars": stars,
        "pinned": pinned_names,
        "contributions_total": contrib["total"],
        "fetched_at": contrib["fetched_at"],
        "repos": [
            {
                "name": r["name"],
                "html_url": r["html_url"],
                "description": r.get("description"),
                "language": r.get("language"),
                "stargazers_count": r.get("stargazers_count", 0),
                "forks_count": r.get("forks_count", 0),
                "pushed_at": r.get("pushed_at"),
                "fork": r.get("fork"),
            }
            for r in owned
        ],
    }
    (DATA / "profile.json").write_text(json.dumps(profile_cache, indent=2), encoding="utf-8")
    (DATA / "contributions.json").write_text(json.dumps(contrib, indent=2), encoding="utf-8")

    print("Building SVG panels...")
    (ASSETS / "profile-card.svg").write_text(build_profile_card(avatar_path), encoding="utf-8")
    (ASSETS / "stats.svg").write_text(
        build_stats_svg(user, stars, contrib["total"], public_repo_count, updated), encoding="utf-8"
    )
    (ASSETS / "footer.svg").write_text(build_footer(), encoding="utf-8")

    (ASSETS / "headings" / "projects.svg").write_text(
        build_heading("01", "PROJECTS", "Pinned repositories · GitHub data"), encoding="utf-8"
    )
    (ASSETS / "headings" / "activity.svg").write_text(
        build_heading("02", "ACTIVITY_MATRIX", "Real contribution calendar · aeroplane flyover"), encoding="utf-8"
    )

    (ASSETS / "icons" / "linkedin-pill.svg").write_text(
        build_pill("LinkedIn", "linkedin", LINKEDIN_URL, "LinkedIn — Kush Yadav"), encoding="utf-8"
    )
    (ASSETS / "icons" / "github-pill.svg").write_text(
        build_pill("GitHub", "github", GITHUB_URL, "GitHub — kushyadav48"), encoding="utf-8"
    )

    for i, repo in enumerate(pinned_repos):
        slug = slugify(repo["name"])
        summary = README_SUMMARIES.get(repo["name"], "")
        (ASSETS / "repos" / f"{slug}.svg").write_text(
            build_repo_card(repo, i, summary), encoding="utf-8"
        )
    (ASSETS / "repos" / "explore.svg").write_text(build_explore_card(), encoding="utf-8")

    print("Rendering aeroplane contribution grid GIF...")
    gif_path = build_contribution_grid(contrib, {"public_repo_count": public_repo_count}, updated)
    print(f"  {gif_path.relative_to(ROOT)}  ({gif_path.stat().st_size / 1024:.0f} KB)")

    print("Writing README.md...")
    (ROOT / "README.md").write_text(build_readme(pinned_repos, README_SUMMARIES), encoding="utf-8")

    print(
        f"Done. stars={stars} contributions={contrib['total']} repos={public_repo_count} "
        f"followers={user.get('followers', 0)} pinned={pinned_names}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
