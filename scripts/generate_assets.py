#!/usr/bin/env python3
"""Generate the monochrome GitHub profile dashboard.

Fetches live public GitHub data for kushyadav48 and writes:
  - assets/*.svg, assets/repos/*.svg, assets/tech/*.svg, assets/headings/*.svg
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

# ---------------------------------------------------------------------------
# Tech stack categories: (label, icon key, docs url)
# icon key = simple-icons file name in scripts/icons, or "g:<glyph>"
# ---------------------------------------------------------------------------
CATEGORIES = [
    ("LANGUAGES", [
        ("Python", "python", "https://docs.python.org/3/"),
        ("C", "c", "https://en.cppreference.com/w/c"),
        ("JavaScript", "javascript", "https://developer.mozilla.org/en-US/docs/Web/JavaScript"),
    ]),
    ("AI / MACHINE LEARNING", [
        ("Machine Learning", "g:ml", "https://scikit-learn.org/stable/"),
        ("Deep Learning", "g:dl", "https://pytorch.org/tutorials/"),
        ("NLP", "g:nlp", "https://huggingface.co/docs/transformers"),
        ("Model Fine-Tuning", "g:finetune", "https://huggingface.co/docs/peft"),
        ("Embeddings", "g:embeddings", "https://platform.openai.com/docs/guides/embeddings"),
        ("Model Evaluation", "g:eval", "https://huggingface.co/docs/evaluate"),
    ]),
    ("GENERATIVE AI", [
        ("LLMs", "g:llm", "https://huggingface.co/docs/transformers"),
        ("RAG", "g:rag", "https://docs.langchain.com/oss/python/langchain/rag"),
        ("Prompt Engineering", "g:prompt", "https://platform.openai.com/docs/guides/prompt-engineering"),
        ("LangChain", "langchain", "https://python.langchain.com/docs/introduction/"),
        ("LangGraph", "langgraph", "https://langchain-ai.github.io/langgraph/"),
    ]),
    ("AGENTIC AI", [
        ("CrewAI", "crewai", "https://docs.crewai.com/"),
        ("Multi-Agent Systems", "g:multiagent", "https://docs.crewai.com/concepts/agents"),
        ("Deterministic Routing", "g:routing", "https://langchain-ai.github.io/langgraph/concepts/why-langgraph/"),
        ("Tool Calling", "g:tool", "https://docs.langchain.com/oss/python/langchain/tools"),
        ("Agent Evaluation", "g:agenteval", "https://deepeval.com/docs/metrics-introduction"),
    ]),
    ("BACKEND & FRAMEWORKS", [
        ("FastAPI", "fastapi", "https://fastapi.tiangolo.com/"),
        ("REST APIs", "g:rest", "https://developer.mozilla.org/en-US/docs/Glossary/REST"),
        ("ChromaDB", "g:chroma", "https://docs.trychroma.com/"),
    ]),
    ("LLM PLATFORMS", [
        ("Google Gemini", "googlegemini", "https://ai.google.dev/gemini-api/docs"),
        ("Ollama", "ollama", "https://ollama.com/"),
        ("Groq", "g:groq", "https://console.groq.com/docs"),
        ("OpenRouter", "openrouter", "https://openrouter.ai/docs"),
    ]),
    ("EVALUATION & MLOPS", [
        ("DeepEval", "g:deepeval", "https://deepeval.com/docs/metrics-introduction"),
        ("MLflow", "mlflow", "https://mlflow.org/docs/latest/"),
    ]),
    ("DEVELOPER TOOLS", [
        ("Git", "git", "https://git-scm.com/docs"),
        ("GitHub", "github", "https://docs.github.com/"),
        ("pytest", "pytest", "https://docs.pytest.org/"),
        ("uv", "uv", "https://docs.astral.sh/uv/"),
    ]),
]

# Custom monochrome glyphs (24x24 viewBox, stroke style)
GLYPHS = {
    "ml": '<circle cx="5" cy="17" r="2.2"/><circle cx="12" cy="6.5" r="2.2"/><circle cx="19" cy="15" r="2.2"/><path d="M6.8 15.6 10.4 8.4M13.6 8.2l4 5M7 17.4l9.6-1.8"/>',
    "dl": '<path d="M12 3 21 8l-9 5-9-5 9-5Z"/><path d="M3 12l9 5 9-5"/><path d="M3 16l9 5 9-5"/>',
    "nlp": '<rect x="4" y="4" width="16" height="12" rx="2"/><path d="M8 17v3l4-3M7.5 8.5h9M7.5 12h6"/>',
    "finetune": '<path d="M3 7h18M3 12h18M3 17h18"/><circle cx="9" cy="7" r="2"/><circle cx="16" cy="12" r="2"/><circle cx="7" cy="17" r="2"/>',
    "embeddings": '<circle cx="4" cy="7" r="1.6"/><circle cx="19" cy="14.5" r="1.6"/><circle cx="15" cy="5" r="1.6"/><circle cx="8" cy="17.5" r="1.6"/><path d="M5.3 7.6l12.4 6.1M9.2 16.2l5-9.9"/>',
    "eval": '<path d="M4 17a8 8 0 1 1 16 0"/><path d="M12 17l4-7"/><circle cx="12" cy="17" r="1.4"/>',
    "llm": '<rect x="6" y="6" width="12" height="12" rx="2.5"/><path d="M9.5 10.5h5M9.5 14h3.5M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3"/>',
    "rag": '<ellipse cx="10.5" cy="6" rx="6" ry="2.4"/><path d="M4.5 6v9c0 1.3 2.7 2.4 6 2.4M16.5 6v4"/><circle cx="17" cy="16" r="3"/><path d="M19.2 18.2 21 20"/>',
    "prompt": '<path d="M5 7l5 5-5 5M12.5 17h6.5"/>',
    "multiagent": '<circle cx="12" cy="12" r="2.4"/><circle cx="5" cy="5" r="1.8"/><circle cx="19" cy="5" r="1.8"/><circle cx="12" cy="20" r="1.8"/><path d="M6.2 6.2l4 4M17.8 6.2l-4 4M12 14.4V18.2"/>',
    "routing": '<path d="M3 12h6l5-5h5M9 12l5 5h5"/><path d="M16.5 4.5 19 7l-2.5 2.5M16.5 14.5 19 17l-2.5 2.5"/>',
    "tool": '<path d="M14.5 3.5a5 5 0 0 0-4.7 6.8L3.8 16.3V20h3.7l6-6a5 5 0 0 0 6.8-4.7l-3 3-2.6-2.6Z"/>',
    "agenteval": '<path d="M12 3l7 3v5c0 4.2-2.9 7.2-7 9-4.1-1.8-7-4.8-7-9V6l7-3Z"/><path d="M9 12l2.2 2.2L15.2 10"/>',
    "rest": '<path d="M9 4c-2 0-2.2 2-2.2 4s-.5 3-2.3 4c1.8 1 2.3 2 2.3 4s.2 4 2.2 4M15 4c2 0 2.2 2 2.2 4s.5 3 2.3 4c-1.8 1-2.3 2-2.3 4s-.2 4-2.2 4"/><circle cx="12" cy="12" r="1" fill="#D0D0D0"/>',
    "chroma": '<circle cx="7" cy="7" r="2.6" fill="#D0D0D0" stroke="none"/><circle cx="15.5" cy="6" r="2" fill="#D0D0D0" stroke="none"/><circle cx="18" cy="14.5" r="2.6" fill="#D0D0D0" stroke="none"/><circle cx="9.5" cy="17.5" r="2.1" fill="#D0D0D0" stroke="none"/><circle cx="5.5" cy="14" r="1.5" fill="#D0D0D0" stroke="none"/>',
    "groq": '<circle cx="12" cy="12" r="9"/><path d="M13 6.5 7.8 13.4h4.1L11 18.5l5.2-6.9h-4.1l.9-5.1Z" fill="#D0D0D0" stroke="none"/>',
    "deepeval": '<path d="M12 3l7.5 4.5v9L12 21l-7.5-4.5v-9L12 3Z"/><path d="M9 12l2.2 2.2L15.3 10"/>',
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
    # corner brackets
    for bx, by, sx, sy in [(22, 22, 1, 1), (w - 22, 22, -1, 1), (22, h - 22, 1, -1), (w - 22, h - 22, -1, -1)]:
        body.append(
            f'<path d="M{bx} {by + sy * 26} V{by} H{bx + sx * 26}" fill="none" stroke="{SILVER}" stroke-width="1.6" opacity="0.8"/>'
        )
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
    body.append(text(x, 84, "// PROFILE_IDENTITY", 13, SLATE, 500, mono=True, spacing=2.4))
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
    body.append(text(x, 324, "FUTURISTIC PROFILE DASHBOARD // MONOCHROME EDITION", 10.5, "#4A4A4A", 500, mono=True, spacing=1.8))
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
        text(w - 26, 40, f"0{index + 1} / PINNED", 10.5, "#4A4A4A", 500, anchor="end", mono=True, spacing=1.6),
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
        text(26, 195, "EXTERNAL_LINK // REPOSITORIES", 9, "#444444", 500, mono=True, spacing=1.6),
    ]
    return svg_doc(w, h, "".join(body), defs, "Explore more repositories on GitHub")


def build_stats_svg(user: dict, stars: int, contributions: int, repo_count: int, updated: str) -> str:
    w, h = 1200, 252
    defs = f'<linearGradient id="sp" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{DEEP}"/><stop offset="1" stop-color="{BLACK}"/></linearGradient>'
    body = [
        f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="16" fill="url(#sp)" stroke="{BORDER}" stroke-width="1.2"/>',
        text(34, 46, "Profile Signal", 26, WHITE, 700, spacing=-0.2),
        text(34, 68, "Live GitHub stats", 13.5, SLATE, 400, mono=True, spacing=0.8),
        text(w - 34, 44, f"UPDATED // {updated}", 11, "#555555", 500, anchor="end", mono=True, spacing=1.6),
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
    body.append(text(34, h - 14, "SOURCE // GitHub REST API + public contribution calendar", 10, "#444444", 500, mono=True, spacing=1.2))
    body.append(text(w - 34, h - 14, "MONOCHROME TELEMETRY", 10, "#444444", 500, anchor="end", mono=True, spacing=1.6))
    return svg_doc(w, h, "".join(body), defs, "Profile Signal statistics")


def build_category_strip(index: int, title: str, count: int) -> str:
    w, h = 1200, 46
    body = [
        f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="10" fill="{CHARCOAL}" stroke="#2A2A2A" stroke-width="1"/>',
        text(18, 28, f"0{index}", 11, SLATE, 500, mono=True, spacing=1.6),
        f'<line x1="44" y1="13" x2="44" y2="33" stroke="{BORDER}" stroke-width="1"/>',
        text(58, 29, title, 16, WHITE, 700, mono=True, spacing=1.8),
        text(w - 20, 28, f"{count:02d} ITEMS", 10.5, SLATE, 500, anchor="end", mono=True, spacing=1.6),
        f'<circle cx="58" cy="36" r="1.6" fill="{SILVER}"/>',
    ]
    return svg_doc(w, h, "".join(body), "", title)


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def build_tech_badge(label: str, icon: str) -> tuple[str, int]:
    h = 46
    font = 14.5
    text_w = sum(1 if ch in "ilI.,:;'|" else 1.12 if ch in "mwMW" else 0.62 for ch in label) * font
    w = int(44 + text_w + 18 + 0.999)
    defs = f'<linearGradient id="tb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#191919"/><stop offset="1" stop-color="{CHARCOAL}"/></linearGradient>'
    body = [
        f'<rect x="0.6" y="0.6" width="{w-1.2}" height="{h-1.2}" rx="9" fill="url(#tb)" stroke="{BORDER}" stroke-width="1.1"/>',
        glyph_group(icon, 14, 12.5, 21, LIGHT, 1.6),
        text(44, 28.5, label, font, "#EDEDED", 600),
        f'<rect x="6" y="6" width="4" height="4" fill="{SILVER}" opacity="0.55"/>',
    ]
    return svg_doc(w, h, "".join(body), defs, label), w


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
        text(34, 44, "PROFILE // END", 10, "#444444", 500, mono=True, spacing=1.6),
        text(w - 34, 44, "END // 007", 10, "#444444", 500, anchor="end", mono=True, spacing=1.6),
    ]
    return svg_doc(w, h, "".join(body), defs, f"GitHub @{USER}")


# ---------------------------------------------------------------------------
# Aeroplane contribution-grid GIF
# ---------------------------------------------------------------------------
WEEKDAY_ORDER = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
LEVEL_COLORS = ["#131313", "#3D3D3D", "#6B6B6B", "#A2A2A2", "#EEEEEE"]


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
    """Render a looping monochrome aeroplane GIF over the real contribution grid."""
    W, H = 1200, 344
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
    gy = 122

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
    d.text((56, 30), "CONTRIBUTION_GRID", font=f_title, fill=(255, 255, 255, 255))
    d.text((56, 66), "PUBLIC CONTRIBUTION CALENDAR  //  REAL DATA", font=f_small, fill=(102, 102, 102, 255))
    d.text((W - 56, 36), "LAST 12 MONTHS", font=f_small_b, fill=(166, 166, 166, 255), anchor="ra")
    d.text((W - 56, 62), f"{dates[0]}  →  {dates[-1]}", font=f_small, fill=(102, 102, 102, 255), anchor="ra")
    d.line([(56, 100), (W - 56, 100)], fill=(34, 34, 34, 255), width=1)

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
    ly = 288
    d.text((56, ly), "LESS", font=f_small, fill=(102, 102, 102, 255))
    lx = 100
    for i, col in enumerate(LEVEL_COLORS):
        rgb = tuple(int(col[i2:i2 + 2], 16) for i2 in (1, 3, 5))
        d.rounded_rectangle([lx + i * 19, ly - 2, lx + i * 19 + 12, ly + 10], radius=2, fill=rgb + (255,))
    d.text((lx + 5 * 19 + 4, ly), "MORE", font=f_small, fill=(102, 102, 102, 255))
    d.text((W - 56, ly), f"{total} CONTRIBUTIONS  ·  {active_days} ACTIVE DAYS  ·  {repo_count} PUBLIC REPOS", font=f_small, fill=(102, 102, 102, 255), anchor="ra")
    d.line([(56, 318), (W - 56, 318)], fill=(34, 34, 34, 255), width=1)
    d.text((56, H - 20), "ACTIVITY MATRIX // MONOCHROME ARCADE", font=_load_font(10, False), fill=(68, 68, 68, 255))
    d.text((W - 56, H - 20), f"UPDATED {updated}", font=_load_font(10, False), fill=(68, 68, 68, 255), anchor="ra")

    # pre-render plane
    P = 48
    plane_img, plane_glow = _make_plane(P)

    # deterministic particle field inside the grid region
    rng = random.Random(48)
    particles = [
        (rng.uniform(gx - 10, gx + grid_w + 10), rng.uniform(gy - 6, gy + grid_h + 6),
         rng.uniform(0.15, 0.5), rng.uniform(0, math.tau), rng.uniform(1.0, 2.0))
        for _ in range(22)
    ]

    # frames
    NF = 72
    period_s = 4.32

    def plane_pos(f: float) -> tuple[float, float, float]:
        u = (f / NF) % 1.0
        x = -70 + (W + 140) * u
        y = gy + grid_h / 2 + 38 * math.sin(math.tau * 2 * u + 0.6)
        # velocity in px per frame for heading
        du = 1.0 / NF
        dx = (W + 140) * du
        dy = 38 * (math.sin(math.tau * 2 * (u + du) + 0.6) - math.sin(math.tau * 2 * u + 0.6))
        return x, y, math.degrees(math.atan2(dy, dx))

    def plane_pos_unwrapped(f: float) -> tuple[float, float]:
        u = f / NF
        x = -70 + (W + 140) * u
        y = gy + grid_h / 2 + 38 * math.sin(math.tau * 2 * u + 0.6)
        return x, y

    frames = []
    for f in range(NF):
        frame = base.copy()
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)

        # twinkle the brightest active cells
        for r in range(rows):
            for c in range(cols):
                lvl = grid[r][c]
                if lvl >= 3:
                    phase = (r * 7 + c * 13) * 0.7
                    a = int(38 + 38 * math.sin(math.tau * f / NF * 3 + phase))
                    if a > 4:
                        x = gx + c * pitch
                        y = gy + r * pitch
                        od.rounded_rectangle([x, y, x + cell - 1, y + cell - 1], radius=3, fill=(255, 255, 255, a))
        # drifting dust particles
        for (px, py, spd, phase, psize) in particles:
            yy = gy + ((py - gy - spd * f) % (grid_h + 12)) - 6
            xx = px + 4 * math.sin(phase + f * 0.12)
            alpha = int(28 + 40 * (0.5 + 0.5 * math.sin(phase * 2 + f * 0.35)))
            rr = psize
            od.ellipse([xx - rr, yy - rr, xx + rr, yy + rr], fill=(230, 230, 230, alpha))

        # plane trail (previous frames, only while the plane has not wrapped)
        px, py, ang = plane_pos(f)
        for k in range(1, 15):
            bx, by = plane_pos_unwrapped(f - k)
            if bx < -20:
                continue
            t = 1 - k / 15
            alpha = int(85 * (t ** 2.2))
            rad = 1.0 + 2.0 * t
            # slight offset for wing-tip style twin trail
            od.ellipse([bx - rad, by - rad, bx + rad, by + rad], fill=(205, 205, 205, alpha))
            if k <= 6:
                od.ellipse([bx - rad * 0.6, by - 5 - rad * 0.6, bx + rad * 0.6, by - 5 + rad * 0.6], fill=(190, 190, 190, alpha // 2))
                od.ellipse([bx - rad * 0.6, by + 5 - rad * 0.6, bx + rad * 0.6, by + 5 + rad * 0.6], fill=(190, 190, 190, alpha // 2))
        # faint light pool under the plane
        od.ellipse([px - 54, py - 20, px + 54, py + 20], fill=(160, 160, 160, 14))

        frame = Image.alpha_composite(frame, overlay)

        # paste glow + rotated plane
        rot_plane = plane_img.rotate(-ang, resample=Image.BICUBIC, center=(P / 2, P / 2))
        rot_glow = plane_glow.rotate(-ang, resample=Image.BICUBIC, center=(P / 2, P / 2))
        # skip drawing when fully outside
        ox, oy = int(round(px - P / 2)), int(round(py - P / 2))
        if -P < ox < W + P and -P < oy < H + P:
            frame.alpha_composite(rot_glow, (ox, oy))
            frame.alpha_composite(rot_plane, (ox, oy))

        frames.append(frame.convert("RGB"))

    # quantize to grayscale palette for small, clean GIF
    pal_frames = []
    for fr in frames:
        gray = fr.convert("L")
        pal_frames.append(gray.quantize(colors=16, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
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
    a('<img src="assets/headings/projects.svg" width="100%" alt="PROJECTS_LIVE">')
    a("")
    cards = [r for r in pinned[:3]]
    for r in cards:
        slug = slugify(r["name"])
        a(f'<p><a href="{esc(r["html_url"])}"><img src="assets/repos/{slug}.svg" width="100%" alt="{esc(r["name"])} — {esc(r.get("language") or "Repository")} repository"></a></p>')
        a("")
    a('<p><a href="https://github.com/kushyadav48?tab=repositories"><img src="assets/repos/explore.svg" width="100%" alt="More repositories on GitHub"></a></p>')
    a("")
    a('<img src="assets/headings/activity.svg" width="100%" alt="ACTIVITY_MATRIX">')
    a("")
    a('<img src="assets/aeroplane-grid.gif" width="100%" alt="Animated silver aeroplane flying over a real monochrome GitHub contribution grid">')
    a("")
    a('<img src="assets/stats.svg" width="100%" alt="Profile Signal — Stars, Contributions, Repositories and Followers">')
    a("")
    a('<img src="assets/headings/tech.svg" width="100%" alt="TECH_STACK">')
    a("")
    for i, (title, items) in enumerate(CATEGORIES):
        cat_slug = slugify(title)
        a(f'<img src="assets/tech/cat-{cat_slug}.svg" width="100%" alt="{esc(title)}">')
        a("")
        a("<p>")
        for label, icon, url in items:
            a(f'<a href="{esc(url)}"><img src="assets/tech/{slugify(label)}.svg" height="40" alt="{esc(label)} — official documentation"></a>')
        a("</p>")
        a("")
    a('<p><a href="https://github.com/kushyadav48"><img src="assets/footer.svg" width="100%" alt="GitHub @kushyadav48"></a></p>')
    a("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> int:
    for folder in [ASSETS / "repos", ASSETS / "tech", ASSETS / "headings", ASSETS / "icons", DATA]:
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
        build_heading("01 /", "PROJECTS_LIVE", "Pinned repositories · live GitHub data"), encoding="utf-8"
    )
    (ASSETS / "headings" / "activity.svg").write_text(
        build_heading("02 /", "ACTIVITY_MATRIX", "Real contribution calendar · aeroplane sweep"), encoding="utf-8"
    )
    (ASSETS / "headings" / "tech.svg").write_text(
        build_heading("03 /", "TECH_STACK", "Confirmed technologies · click a badge for docs"), encoding="utf-8"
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

    for i, (title, items) in enumerate(CATEGORIES):
        cat_slug = slugify(title)
        (ASSETS / "tech" / f"cat-{cat_slug}.svg").write_text(
            build_category_strip(i + 1, title, len(items)), encoding="utf-8"
        )
        for label, icon, _url in items:
            badge, _w = build_tech_badge(label, icon)
            (ASSETS / "tech" / f"{slugify(label)}.svg").write_text(badge, encoding="utf-8")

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
