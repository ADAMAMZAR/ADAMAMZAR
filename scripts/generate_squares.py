"""Generate the squares-style README cards: everything built out of contribution squares.

Cards (dark + light): assets/squares-log.svg, squares-stats.svg, squares-projects.svg.
Usage: python scripts/generate_squares.py
Fetches real numbers from the GitHub API (set GITHUB_TOKEN to raise rate limits).
No third-party packages needed; Pillow is used for the avatar when available.
"""

import base64
import io
import json
import math
import os
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

USERNAME = "ADAMAMZAR"
FIRST, LAST = "Adam", "Amzar"
ROLE = "AI Engineer · CS Undergraduate"
TAGLINE = "I build scalable AI products, reliable APIs, and automated workflows"
LOCATION = "Kuala Lumpur, Malaysia"
ASSETS = Path(__file__).resolve().parent.parent / "assets"

# curated project cards (title, description, tags) -- headline work + real repos
PROJECTS = [
    ("TenderVise AI", "Automated tendering and bid-management, powered by RAG pipelines and vector databases.", "python · fastapi · rag · mongodb"),
    ("Abang Mystery", "An autonomous AI testing architecture that hunts bugs on its own.", "python · llm · agents"),
    ("AI-Feedback-Analyzer", "Beginner-friendly full-stack project in pure Node.js: collects and analyzes user feedback.", "javascript · node · express"),
    ("ExpenseMaster", "Track your expenses. Python, persisted locally, zero dependencies at runtime.", "python · cli"),
]

STACK = [  # (label, badge color, two-letter code) -- `ls ~/stack | wc -l`
    ("python", "#3572a5", "py"), ("typescript", "#3178c6", "ts"), ("javascript", "#f1e05a", "js"),
    ("react", "#61dafb", "re"), ("fastapi", "#05998b", "fa"), ("node.js", "#539e43", "no"),
    ("mongodb", "#47a248", "db"), ("gemini", "#7c5cff", "ge"), ("vite", "#ffc517", "vi"),
    ("tailwind", "#38bdf8", "tw"), ("docker", "#2496ed", "dk"), ("firebase", "#ffa000", "fb"),
    ("n8n", "#ea4b71", "n8"), ("git", "#f05033", "gt"),
]

FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"

CYCLE = 14.0   # seconds: build for ~10s, hold, then rebuild ("again and again")
POP = 0.14     # seconds a single square takes to pop in
W = 880

THEMES = {
    "dark": dict(
        bg="#000000", card="#000000", term_bg="#0a0a0a", ink="#eaeaea", muted="#8b8b8b", dim="#222222",
        red="#e51313", red2="#b30d0d", red3="#7a0b0b", red4="#3f0808",
        hash="#e3b341", repo="#79c0ff", msg="#c9d1d9", cursor="#e51313", badge_ink="#0a0a0a",
        empty="#181818",
    ),
    "light": dict(
        bg="#ffffff", card="#ffffff", term_bg="#fafafa", ink="#111111", muted="#6b6b6b", dim="#e0e0e0",
        red="#c40d0d", red2="#a90b0b", red3="#8f0a0a", red4="#d98080",
        hash="#9a6700", repo="#0969da", msg="#24292f", cursor="#c40d0d", badge_ink="#ffffff",
        empty="#efefef",
    ),
}

# 3x5 pixel font (rows top->bottom, 3 bits each) for lowercase headings
G35 = {
    "a": "111101111101101", "b": "111101110101111", "c": "111100100100111", "d": "110101101101110",
    "e": "111100111100111", "f": "111100111100100", "g": "111100101101111", "h": "101101111101101",
    "i": "111010010010111", "j": "001001001101111", "k": "101101110101101", "l": "100100100100111",
    "m": "101111111101101", "n": "110101101101101", "o": "111101101101111", "p": "111101111100100",
    "q": "111101101111001", "r": "111101111110101", "s": "111100111001111", "t": "111010010010010",
    "u": "101101101101111", "v": "101101101101010", "w": "101101111111101", "x": "101101010101101",
    "y": "101101010010010", "z": "111001010100111", "0": "111101101101111", "1": "010110010010111",
    "2": "111001111100111", "3": "111001011001111", "4": "101101111001001", "5": "111100111001111",
    "6": "111100111101111", "7": "111001010010010", "8": "111101111101111", "9": "111101111001111",
    " ": "000000000000000", ".": "000000000000010", ":": "000010000010000", "-": "000000111000000",
}

# 5x7 pixel font for the big name
G57 = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
}


def api(url: str):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "squares-readme"})
    if token := os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", f"Bearer {token}")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except Exception as exc:
            if attempt == 2:
                raise
            time.sleep(2)
            print(f"retrying {url} ({exc})", file=sys.stderr)


CACHE = Path(__file__).resolve().parent.parent / ".reanimate" / "readme-anim" / "data-cache.json"


def fetch_data() -> dict:
    if os.environ.get("SQUARES_USE_CACHE") == "1" and CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8"))
    try:
        data = _fetch_data_live()
    except Exception as exc:
        if CACHE.exists():
            print(f"falling back to cached data ({exc})", file=sys.stderr)
            return json.loads(CACHE.read_text(encoding="utf-8"))
        raise
    if data["commits"] == 0 and data["log"]:  # degraded search answer; don't clobber a good cache
        if CACHE.exists():
            cached = json.loads(CACHE.read_text(encoding="utf-8"))
            if cached.get("commits"):
                print("live fetch degraded; keeping cached data", file=sys.stderr)
                return cached
        print("live fetch degraded (commits=0); writing anyway", file=sys.stderr)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(data), encoding="utf-8")
    return data


def _fetch_data_live() -> dict:
    user = api(f"https://api.github.com/users/{USERNAME}")
    repos = api(f"https://api.github.com/users/{USERNAME}/repos?per_page=100")

    # unauthenticated search allows ~10 req/min (secondary limits are stricter); pace generously
    page_gap = 1.0 if os.environ.get("GITHUB_TOKEN") else 12.0

    commits_total, year_days, log = 0, Counter(), []
    page, per_page = 1, 100
    while True:
        res = api(f"https://api.github.com/search/commits?q=author:{USERNAME}+is:public&sort=author-date&order=desc&per_page={per_page}&page={page}")
        commits_total = res["total_count"]
        if commits_total == 0 and res["items"]:  # transient degraded answer; re-ask once
            time.sleep(3)
            probe = api(f"https://api.github.com/search/commits?q=author:{USERNAME}+is:public&per_page=1")
            commits_total = probe["total_count"] or len(res["items"])
        for item in res["items"]:
            day = (item.get("author") or {}).get("date") or item["commit"]["author"]["date"]
            year_days[day[:10]] += 1
        if page == 1:  # keep the newest for the log
            for item in res["items"]:
                repo = item["repository"]["full_name"].split("/")[1]
                msg = item["commit"]["message"].splitlines()[0].strip()
                if repo == USERNAME or msg.lower().startswith("merge "):
                    continue
                log.append({"sha": item["sha"][:7], "repo": repo, "msg": msg})
        if len(res["items"]) < per_page or page * per_page >= min(commits_total, 1000):
            break
        page += 1
        time.sleep(page_gap)

    time.sleep(page_gap)
    prs = api(f"https://api.github.com/search/issues?q=author:{USERNAME}+type:pr+is:public&per_page=1")["total_count"]
    time.sleep(page_gap)
    issues = api(f"https://api.github.com/search/issues?q=author:{USERNAME}+type:issue+is:public&per_page=1")["total_count"]

    langs = Counter()
    for r in repos:
        if r["language"]:
            langs[r["language"]] += max(r["size"], 1)

    streak_cur, streak_max, run = 0, 0, 0
    for day in sorted(year_days):
        run = run + 1 if run and (date.fromisoformat(day) - date.fromisoformat(prev)).days == 1 else 1
        streak_max = max(streak_max, run)
        prev = day
    today = date.today()
    streak_cur = run if year_days and (today - date.fromisoformat(sorted(year_days)[-1])).days <= 1 else 0

    return {
        "commits": commits_total, "prs": prs, "issues": issues,
        "stars": sum(r["stargazers_count"] for r in repos), "forks": sum(r["forks_count"] for r in repos),
        "repos": user["public_repos"], "followers": user["followers"],
        "year_days": dict(year_days), "log": log[:13], "langs": langs.most_common(6),
        "streak_cur": streak_cur, "streak_max": max(streak_max, streak_cur),
    }


def load_avatar():
    try:
        from PIL import Image
        url = f"https://github.com/{USERNAME}.png?size=460"
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "squares-readme"}), timeout=30) as resp:
            return Image.open(io.BytesIO(resp.read()))
    except Exception as exc:
        print(f"avatar unavailable: {exc}", file=sys.stderr)
        return None


# ---------------------------------------------------------------- svg helpers

def anim(delay: float, pop: float = POP, cycle: float = CYCLE) -> str:
    """Opacity 0 -> 1 pop at `delay` seconds of the cycle, held until the loop restarts."""
    a = min(max(delay / cycle, 0.004), 0.995)
    b = min((delay + pop) / cycle, 0.999)
    return (f'<animate attributeName="opacity" values="0;0;1;1" keyTimes="0;{a:.4f};{b:.4f};1" '
            f'dur="{cycle}s" repeatCount="indefinite"/>')


def sq(x, y, s, fill, delay, extra: str = "") -> str:
    return f'<rect x="{x}" y="{y}" width="{s}" height="{s}" fill="{fill}" opacity="0" shape-rendering="crispEdges"{extra}>{anim(delay)}</rect>'


def pixtext(text, x, y, cell, fill, delay, stagger=0.07, gap=1) -> str:
    """Lowercase pixel text built out of squares, popping in left to right."""
    out, cx = [], x
    for ch in text:
        glyph = G35.get(ch, G35[" "])
        for r in range(5):
            row = glyph[r * 3:(r + 1) * 3]
            for c in range(3):
                if row[c] == "1":
                    out.append(sq(cx + c * cell, y + r * cell, cell, fill, delay))
                    delay += stagger / 3
        cx += 4 * cell
    return "".join(out)


def bigtext(text, x, y, cell, fill, delay, stagger=0.06) -> str:
    """5x7 pixel font for the name; returns svg and its width."""
    out, cx = [], x
    for ch in text:
        glyph = G57.get(ch)
        if glyph is None:
            cx += 6 * cell
            continue
        for r, row in enumerate(glyph):
            for c, bit in enumerate(row):
                if bit == "1":
                    out.append(sq(cx + c * cell, y + r * cell, cell, fill, delay))
                    delay += stagger / 3
        cx += 6 * cell
    return "".join(out), cx - x


def mtext(x, y, s, fill, size, delay, weight=400, anchor="start", opacity=1, spacing=None) -> str:
    ls = f' letter-spacing="{spacing}"' if spacing else ""
    return (f'<text x="{x}" y="{y}" fill="{fill}" font-family="{FONT}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}" opacity="0"{ls}>{escape(s)}{anim(delay, 0.25)}</text>')


def heading(t, x, y, label, delay) -> str:
    """Red square bullet + pixel lowercase label."""
    return sq(x, y + 3, 11, t["red"], delay) + pixtext(label, x + 22, y, 5, t["ink"], delay + 0.08, stagger=0.05)


def bar(x, baseline, w, h, fill, delay, grow=0.5) -> str:
    a = min(max(delay / CYCLE, 0.004), 0.99)
    b = min((delay + grow) / CYCLE, 0.99)
    kt = f'keyTimes="0;{a:.4f};{b:.4f};1"'
    return (f'<rect x="{x}" y="{baseline}" width="{w}" height="0" fill="{fill}" shape-rendering="crispEdges">'
            f'<animate attributeName="height" values="0;0;{h};{h}" {kt} dur="{CYCLE}s" repeatCount="indefinite"/>'
            f'<animate attributeName="y" values="{baseline};{baseline};{baseline - h};{baseline - h}" {kt} dur="{CYCLE}s" repeatCount="indefinite"/></rect>')


def clip(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def wrap(text: str, width: int) -> list[str]:
    """Word-boundary wrap into lines of at most `width` chars (last line may end with …)."""
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        if len(cur) + len(w_) + (1 if cur else 0) <= width:
            cur = f"{cur} {w_}".strip()
        else:
            lines.append(cur)
            cur = w_
    if cur:
        lines.append(cur)
    if len(lines) > 2:  # keep at most 2 lines
        lines = lines[:2]
        while len(" ".join(lines)) > 2 * width - 1:
            lines[-1] = lines[-1].rsplit(" ", 1)[0] if " " in lines[-1] else lines[-1][:-2]
        lines[-1] = clip(lines[-1], width)
    return lines


def card(body: str, h: int, t: dict, aria: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{W}" height="{h}" viewBox="0 0 {W} {h}" '
            f'role="img" aria-label="{escape(aria)}">\n{body}\n</svg>\n')


# ------------------------------------------------------------ card 1: hero/log

PORTRAIT_SHADES = ["#1c0404", "#3f0707", "#6e0a0a", "#a30f0f", "#e51313", "#ff6b6b"]  # dark -> bright red


def build_log(data: dict, t: dict, avatar_img) -> str:
    p, d = [], 0.0  # d = running delay through the card
    PAD = 40

    # ---- hero row: pixel-squares portrait left, pixel name right
    CELLS, CELL = 24, 12  # 24x24 grid of 12px squares -> 288px portrait
    PX, PY = PAD, 44
    if avatar_img is not None:
        from PIL import Image, ImageOps
        img = avatar_img.convert("L")
        w, h = img.size
        img = img.crop((int(0.15 * w), int(0.17 * h), int(0.85 * w), int(0.87 * h)))
        img = ImageOps.autocontrast(img, cutoff=1).resize((CELLS, CELLS))
        for r in range(CELLS):
            for c in range(CELLS):
                lum = img.getpixel((c, r)) / 255
                idx = min(len(PORTRAIT_SHADES) - 1, int(lum * len(PORTRAIT_SHADES)))
                p.append(sq(PX + c * CELL, PY + r * CELL, CELL, PORTRAIT_SHADES[idx], d + (r + c) * 0.016))
    else:  # placeholder: diagonal checkerboard of red squares
        for r in range(CELLS):
            for c in range(CELLS):
                p.append(sq(PX + c * CELL, PY + r * CELL, CELL,
                            PORTRAIT_SHADES[(r + c) % 6], d + (r + c) * 0.016))
    d += 1.0

    NX = PX + CELLS * CELL + 56
    name1, _ = bigtext(FIRST.upper(), NX, 64, 15, t["red"], d)
    name2, _ = bigtext(LAST.upper(), NX, 196, 15, t["red"], d + 0.4)
    p.append(name1 + name2)
    d += 1.3
    p.append(mtext(NX, 330, ROLE, t["ink"], 19, d, weight=700, spacing=1.5))
    tag_lines = wrap(TAGLINE, 55)
    for ti, tl in enumerate(tag_lines):
        p.append(mtext(NX, 358 + ti * 22, tl, t["muted"], 14, d + 0.25 + ti * 0.08, spacing=1))
    ty = 358 + len(tag_lines) * 22 + 4
    p.append(mtext(NX, ty, LOCATION, t["muted"], 13, d + 0.5))
    p.append(f'<text x="{NX}" y="{ty + 28}" fill="{t["muted"]}" font-family="{FONT}" font-size="13" opacity="0">'
             f'@{USERNAME.lower()} · {data["repos"]} repos · {data["followers"]} followers{anim(d + 0.7, 0.25)}</text>')
    d += 1.0

    # ---- terminal: red left border, tabs, git log, prompt
    TY = max(PY + CELLS * CELL, ty + 28 + 18) + 28  # terminal top: below portrait AND name block
    TX, TW = PAD, W - 2 * PAD
    LH, FS = 25, 13.5
    n_lines = len(data["log"]) + 2  # command + prompt
    TH = 34 + n_lines * LH + 14
    p.append(f'<rect x="{TX}" y="{TY}" width="{TW}" height="{TH}" fill="{t["term_bg"]}" stroke="{t["dim"]}" stroke-width="1"/>')
    p.append(f'<rect x="{TX}" y="{TY}" width="4" height="0" fill="{t["red"]}" shape-rendering="crispEdges">'
             f'<animate attributeName="height" values="0;0;{TH};{TH}" keyTimes="0;0.02;0.3;1" dur="{CYCLE}s" repeatCount="indefinite"/></rect>')
    # tabs
    tabs = ("about", "git log", "graph")
    tx = TX + 18
    for label in tabs:
        active = label == "git log"
        color = t["ink"] if active else t["muted"]
        p.append(mtext(tx, TY + 22, label, color, 13, d, weight=700 if active else 400))
        if active:
            p.append(f'<rect x="{tx - 2}" y="{TY + 30}" width="0" height="3" fill="{t["red"]}" shape-rendering="crispEdges">'
                     f'<animate attributeName="width" values="0;0;{len(label) * 8 + 8};{len(label) * 8 + 8}" '
                     f'keyTimes="0;0.03;0.1;1" dur="{CYCLE}s" repeatCount="indefinite"/></rect>')
        tx += len(label) * 8 + 34
    p.append(f'<rect x="{TX}" y="{TY + 33}" width="{TW}" height="1" fill="{t["dim"]}"/>')
    d += 0.3

    # command line + commits
    LX = TX + 20
    p.append(f'<text x="{LX}" y="{TY + 56}" font-family="{FONT}" font-size="{FS}" opacity="0" xml:space="preserve">'
             f'<tspan fill="{t["red"]}">$</tspan> <tspan fill="{t["muted"]}">git log --oneline</tspan>{anim(d, 0.2)}</text>')
    d += 0.25
    p.append(f'<rect x="{LX + 1}" y="{TY + 64}" width="2" height="0" fill="{t["red3"]}">'
             f'<animate attributeName="height" values="0;0;{LH * (len(data["log"]) - 1)};{LH * (len(data["log"]) - 1)}" '
             f'keyTimes="0;0.05;0.65;1" dur="{CYCLE}s" repeatCount="indefinite"/></rect>')
    for i, c in enumerate(data["log"]):
        ld = d + i * 0.3
        yy = TY + 82 + i * LH
        p.append(f'<circle cx="{LX + 2}" cy="{yy - 5}" r="4" fill="{t["red"]}" opacity="0">{anim(ld)}</circle>')
        head = f' <tspan fill="{t["muted"]}">(HEAD -> main)</tspan>' if i == 0 else ""
        p.append(f'<text x="{LX + 16}" y="{yy}" font-family="{FONT}" font-size="{FS}" opacity="0" xml:space="preserve">'
                 f'<tspan fill="{t["hash"]}">{c["sha"]}</tspan>{head} <tspan fill="{t["repo"]}">{escape(clip(c["repo"], 16))}:</tspan> '
                 f'<tspan fill="{t["msg"]}">{escape(clip(c["msg"], 54))}</tspan>{anim(ld + 0.05, 0.2)}</text>')
    d += len(data["log"]) * 0.3 + 0.3
    py = TY + 82 + len(data["log"]) * LH
    p.append(f'<text x="{LX}" y="{py}" font-family="{FONT}" font-size="{FS}" fill="{t["red"]}" opacity="0" xml:space="preserve">'
             f'$ {anim(d, 0.2)}<tspan fill="{t["cursor"]}">▍</tspan>'
             f'<animate attributeName="opacity" values="0;0;1;1" keyTimes="0;{d / CYCLE:.4f};{(d + 0.3) / CYCLE:.4f};1" '
             f'dur="{CYCLE}s" repeatCount="indefinite"/></text>'
             f'<text x="{LX + 14}" y="{py}" fill="{t["cursor"]}" font-family="{FONT}" font-size="{FS}">'
             f'<animate attributeName="opacity" values="1;0;1" dur="1.1s" begin="{d}s" repeatCount="indefinite"/></text>')
    d += 0.6

    # ---- stack: heading + command + two rows of badges
    sy = TY + TH + 34
    p.append(heading(t, PAD, sy, "stack", d))
    p.append(mtext(PAD + 130, sy + 12, f"$ ls ~/stack | wc -l  {len(STACK)}", t["muted"], 12.5, d + 0.1))
    d += 0.3
    per_row = 7
    for i, (label, color, code) in enumerate(STACK):
        row, col = divmod(i, per_row)
        bx, by = PAD + 6 + col * 112, sy + 28 + row * 78
        bd = d + i * 0.12
        p.append(f'<g opacity="0">{anim(bd, 0.18)}'
                 f'<rect x="{bx}" y="{by}" width="30" height="30" rx="6" fill="{color}" shape-rendering="auto"/>'
                 f'<text x="{bx + 15}" y="{by + 21}" text-anchor="middle" fill="{t["badge_ink"]}" '
                 f'font-family="{FONT}" font-size="12" font-weight="700">{code}</text></g>')
        p.append(mtext(bx + 15, by + 48, label, t["muted"], 11.5, bd + 0.04, anchor="middle"))
    d += 0.8

    H = sy + 28 + ((len(STACK) + per_row - 1) // per_row) * 78 + 26
    return card("".join(p), H, t, f"{FIRST} {LAST}: {ROLE}. Latest commits and stack, built out of squares.")


# ------------------------------------------------------------- card 2: stats

def build_stats(data: dict, t: dict) -> str:
    p, d = [], 0.0
    PAD = 40
    p.append(heading(t, PAD, 44, "stats", d))
    d += 0.3

    bars = [("commits", data["commits"]), ("prs", data["prs"]), ("issues", data["issues"]),
            ("stars", data["stars"]), ("forks", data["forks"])]
    top = max(v for _, v in bars) or 1
    baseline, max_h, bw, gap = 260, 170, 72, 34
    for i, (label, value) in enumerate(bars):
        h = max(6, round(max_h * value / top))
        x = PAD + 10 + i * (bw + gap)
        bd = d + i * 0.28
        p.append(bar(x, baseline, bw, h, t["red"], bd))
        p.append(f'<rect x="{x}" y="{baseline}" width="{bw}" height="2" fill="{t["dim"]}"/>')
        p.append(mtext(x + bw / 2, baseline - h - 14, f"{value:,}", t["ink"], 17, bd + 0.45, weight=700, anchor="middle"))
        p.append(mtext(x + bw / 2, baseline + 26, label, t["muted"], 13.5, bd + 0.55, anchor="middle"))
    d += len(bars) * 0.28 + 1.0

    # languages: a 20x5 grid of squares (100 cells = 100%), red shades per language
    ly = 330
    p.append(heading(t, PAD, ly, "languages", d))
    d += 0.3
    total = sum(v for _, v in data["langs"]) or 1
    shades = [t["red"], "#f54444" if t is THEMES["dark"] else "#a90b0b", t["red2"], t["red3"], t["red4"], t["dim"]]
    cells, cell, cgap = [], 15, 3
    filled = 0
    for li, (lang, val) in enumerate(data["langs"]):
        n = round(100 * val / total)
        for _ in range(n):
            if filled < 100:
                cells.append(shades[min(li, len(shades) - 1)])
                filled += 1
    cells += [t["empty"]] * (100 - filled)
    for i, colr in enumerate(cells):
        gx, gy = PAD + 4 + (i % 20) * (cell + cgap), ly + 30 + (i // 20) * (cell + cgap)
        p.append(sq(gx, gy, cell, colr, d + i * 0.045))
    d += 100 * 0.045 + 0.6
    lx = PAD + 4 + 20 * (cell + cgap) + 24
    for li, (lang, val) in enumerate(data["langs"]):
        pct = 100 * val / total
        p.append(sq(lx, ly + 32 + li * 26, 11, shades[min(li, len(shades) - 1)], d + li * 0.1))
        p.append(mtext(lx + 22, ly + 42 + li * 26, f"{lang}  {pct:.0f}%", t["ink"], 14, d + li * 0.1 + 0.05))
    d += 0.8

    # streak: one year of commit days as a contribution graph
    sy = ly + 42 + len(data["langs"]) * 26 + 28  # below the language legend
    p.append(heading(t, PAD, sy, "streak", d))
    d += 0.3
    weeks, s_cell, s_gap = 52, 11, 2
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    start = monday - timedelta(weeks=weeks - 1)
    counts = data["year_days"]
    peak = max(counts.values()) or 1
    levels = [t["empty"], t["red4"], t["red3"], t["red2"], t["red"]]
    month_seen, mi = set(), 0
    for wk in range(weeks):
        for dow in range(7):
            day = start + timedelta(days=wk * 7 + dow)
            v = counts.get(day.isoformat(), 0)
            lvl = 0 if v == 0 else min(4, 1 + int(3 * v / peak))
            dd = d + (wk * 7 + dow) * 0.012
            if day <= today:
                p.append(sq(PAD + 4 + wk * (s_cell + s_gap), sy + 34 + dow * (s_cell + s_gap), s_cell, levels[lvl], dd))
            if day.day <= 7 and day.month not in month_seen:
                month_seen.add(day.month)
                if mi % 2 == 0:
                    p.append(mtext(PAD + 4 + wk * (s_cell + s_gap), sy + 16, day.strftime("%b"), t["muted"], 11, dd, opacity=0.9))
                mi += 1
    d += 52 * 7 * 0.012 + 0.6
    sx = PAD + 4 + weeks * (s_cell + s_gap) + 20
    stats_right = [(f"{data['commits']:,}", "commits this year"),
                   (f"{data['streak_cur']} days", "current streak"),
                   (f"{data['streak_max']} days", "longest streak")]
    for i, (big, small) in enumerate(stats_right):
        p.append(mtext(sx, sy + 48 + i * 44, big, t["ink"], 19, d + i * 0.25, weight=700))
        p.append(mtext(sx, sy + 66 + i * 44, small, t["muted"], 11.5, d + i * 0.25 + 0.1))
    d += 1.0

    H = sy + 34 + 7 * (s_cell + s_gap) + 26
    return card("".join(p), H, t, f"{USERNAME}'s GitHub stats: bars, languages and streak built out of squares.")


# ---------------------------------------------------------- card 3: projects

def build_projects(t: dict) -> str:
    p, d = [], 0.0
    PAD = 40
    p.append(heading(t, PAD, 44, "projects", d))
    d += 0.25
    p.append(f'<text x="{PAD + 26}" y="82" fill="{t["muted"]}" font-family="{FONT}" font-size="13.5" opacity="0">'
             f'$ gh repo list {USERNAME.lower()} --limit 4{anim(d, 0.25)}</text>')
    d += 0.4

    cw, ch, cgapx, cgapy = 390, 128, 20, 20
    for i, (title, desc, tags) in enumerate(PROJECTS):
        x, y = PAD + (i % 2) * (cw + cgapx), 104 + (i // 2) * (ch + cgapy)
        bd = d + i * 0.35
        # card frame: build the border out of squares, then the text lands
        for k in range(0, cw - 8, 14):
            p.append(sq(x + k, y, 8, t["red3"], bd + k * 0.002))
            p.append(sq(x + k, y + ch - 8, 8, t["red3"], bd + k * 0.002))
        for k in range(0, ch - 8, 14):
            p.append(sq(x, y + k, 8, t["red3"], bd + k * 0.002))
            p.append(sq(x + cw - 8, y + k, 8, t["red3"], bd + k * 0.002))
        # red pixel folder icon (tab + body, built of squares)
        fx, fy = x + 18, y + 16
        for k in range(3):
            p.append(sq(fx + k * 7, fy, 7, t["red2"], bd + 0.28 + k * 0.02))
        for r in range(2):
            for k in range(6):
                p.append(sq(fx + k * 7, fy + 7 + r * 7, 7, t["red"] if r else t["red2"], bd + 0.32 + (r * 6 + k) * 0.015))
        p.append(mtext(x + 66, y + 34, title, t["red"], 16.5, bd + 0.35, weight=700))
        p.append(mtext(x + 66, y + 54, tags, t["red3"], 11.5, bd + 0.45))
        for wi, line in enumerate(wrap(desc, 46)):
            p.append(mtext(x + 16, y + 84 + wi * 18, line, t["msg"], 12.5, bd + 0.5 + wi * 0.05))
    d += len(PROJECTS) * 0.35 + 0.8

    # socials
    sy = 104 + 2 * (ch + cgapy) + 16
    p.append(heading(t, PAD, sy, "socials", d))
    d += 0.25
    socials = [("portfolio", "adamamzar.my"), ("github", f"@{USERNAME.lower()}"),
               ("linkedin", "/in/adamamzar"), ("email", "adamnajmin15@gmail.com")]
    bx = PAD
    for i, (label, handle) in enumerate(socials):
        bd = d + i * 0.25
        p.append(sq(bx, sy + 32, 14, t["red"], bd))
        p.append(mtext(bx + 26, sy + 44, label, t["ink"], 14, bd + 0.05, weight=700))
        p.append(mtext(bx + 26, sy + 62, handle, t["muted"], 12, bd + 0.1))
        bx += 200
    d += 1.0

    H = sy + 84
    return card("".join(p), H, t, f"{USERNAME}'s projects and socials, built out of squares.")


if __name__ == "__main__":
    try:
        data = fetch_data()
    except Exception as exc:
        sys.exit(f"could not fetch GitHub data: {exc}")
    avatar_img = load_avatar()
    for name, theme in THEMES.items():
        suffix = "" if name == "dark" else f"-{name}"
        for kind, builder in (("log", lambda: build_log(data, theme, avatar_img)),
                              ("stats", lambda: build_stats(data, theme)),
                              ("projects", lambda: build_projects(theme))):
            out = ASSETS / f"squares-{kind}{suffix}.svg"
            out.write_text(builder(), encoding="utf-8")
            print(f"wrote {out} ({out.stat().st_size // 1024} KB)")
    print(f"commits={data['commits']} prs={data['prs']} issues={data['issues']} stars={data['stars']} "
          f"repos={data['repos']} streak={data['streak_cur']}/{data['streak_max']}")
