"""Generate the squares-style GitHub profile README cards.

Matches the reference contribution-squares aesthetic in both dark and light themes:
  - assets/squares-log.svg (+ -light.svg)       Hero portrait, ADAM matrix, git log, 14 real stack icons
  - assets/squares-stats.svg (+ -light.svg)     Brick-bar stats, language waffle grid, streak calendar
  - assets/squares-projects.svg (+ -light.svg)  2x2 GitHub-style pinned project cards
  - assets/squares-social-{name}.svg (+ -light) 4 clickable social button cards
  - assets/squares-footer.svg (+ -light.svg)    git push origin main progress bar

Usage:
  python scripts/generate_squares.py
  SQUARES_USE_CACHE=1 python scripts/generate_squares.py
"""

import io
import json
import math
import os
import sys
import time
import urllib.request
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

USERNAME = "ADAMAMZAR"
NAME_BIG = "ADAM"
BIO = "AI engineer who builds scalable products & workflows"
LOCATION = "Kuala Lumpur, Malaysia"
ASSETS = Path(__file__).resolve().parent.parent / "assets"
CACHE = Path(__file__).resolve().parent.parent / ".reanimate" / "readme-anim" / "data-cache.json"

PROJECTS = [
    ("TenderVise-AI", "Automated tendering and bid-management powered by RAG pipelines and vector databases.", "Python", "#3572A5", ["FastAPI", "RAG", "MongoDB"]),
    ("Abang-Mystery", "An autonomous AI testing architecture that hunts bugs on its own.", "Python", "#3572A5", ["LLM", "Agents"]),
    ("AI-Feedback-Analyzer", "Full-stack app in pure Node.js that collects and analyzes user feedback.", "JavaScript", "#F1E05A", ["Node.js", "Express"]),
    ("ExpenseMaster", "Track your expenses locally in Python with zero runtime dependencies.", "Python", "#3572A5", ["CLI", "Local"]),
]

STACK = [
    ("python", "Python"),
    ("typescript", "TypeScript"),
    ("javascript", "JavaScript"),
    ("react", "React"),
    ("fastapi", "FastAPI"),
    ("nodejs", "Node.js"),
    ("mongodb", "MongoDB"),
    ("gemini", "Gemini"),
    ("vite", "Vite"),
    ("tailwind", "Tailwind"),
    ("docker", "Docker"),
    ("firebase", "Firebase"),
    ("n8n", "n8n"),
    ("git", "Git"),
]

SOCIALS = [
    ("portfolio", "Portfolio"),
    ("github", "GitHub"),
    ("linkedin", "LinkedIn"),
    ("email", "Email"),
]

FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"

POP = 0.14
W = 880

THEMES = {
    "dark": dict(
        ink="#e6edf3",
        muted="#7d8590",
        subtle="#484f58",
        card_bg="#0d1117",
        border="#21262d",
        pill_border="#30363d",
        red="#e51313",
        red2="#b30d0d",
        red3="#7a0b0b",
        red4="#3f0808",
        empty="#161b22",
        ring_bg="#0d1117",
        streak_stroke="#ffffff",
        portrait=[
            "#320606", "#4a0808", "#660b0b", "#820d0d", "#9e1010",
            "#ba1212", "#d61414", "#ed2626", "#f75252", "#ff8282",
        ],
        matrix_noise=["#3f0808", "#5c0909", "#850d0d", "#b30d0d"],
        brick_shades=["#6e0a0a", "#8f0c0c", "#b30d0d", "#cf1111", "#e51313", "#f03232"],
        waffle=["#e51313", "#e6edf3", "#f87171", "#6e7681", "#30363d"],
        gh_icon="#e6edf3",
        globe_icon="#e51313",
        mail_icon="#e6edf3",
    ),
    "light": dict(
        ink="#1f2328",
        muted="#656d76",
        subtle="#8c959f",
        card_bg="#ffffff",
        border="#d0d7de",
        pill_border="#d0d7de",
        red="#dc2626",
        red2="#ef4444",
        red3="#f87171",
        red4="#fecaca",
        empty="#ebedf0",
        ring_bg="#ffffff",
        streak_stroke="#1f2328",
        portrait=[
            "#5c0b0b", "#7a1111", "#991818", "#b81f1f", "#d12929",
            "#e53e3e", "#f05a5a", "#f57c7c", "#faa2a2", "#fcc5c5",
        ],
        matrix_noise=["#fecaca", "#fca5a5", "#f87171", "#ef4444"],
        brick_shades=["#fca5a5", "#f87171", "#ef4444", "#dc2626", "#b91c1c", "#991b1b"],
        waffle=["#dc2626", "#1f2328", "#f87171", "#8c959f", "#d0d7de"],
        gh_icon="#1f2328",
        globe_icon="#dc2626",
        mail_icon="#1f2328",
    ),
}

# 5x7 pixel font for single-line hero name
G57 = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
}


# -------------------------------------------------------------------- data I/O

def api(url: str):
    req = urllib.request.Request(
        url, headers={"Accept": "application/vnd.github+json", "User-Agent": "squares-readme"}
    )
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


def _compute_streaks(year_days: dict) -> dict:
    active = sorted(d for d, c in year_days.items() if c > 0)
    if not active:
        return {
            "streak_cur": 0, "streak_cur_start": "", "streak_cur_end": "",
            "streak_max": 0, "streak_max_start": "", "streak_max_end": "",
            "streak_max_days": [],
        }
    runs = []
    cur_run = [active[0]]
    for day in active[1:]:
        prev_d = date.fromisoformat(cur_run[-1])
        cur_d = date.fromisoformat(day)
        if (cur_d - prev_d).days == 1:
            cur_run.append(day)
        else:
            runs.append(cur_run)
            cur_run = [day]
    runs.append(cur_run)

    # Pick the longest run (prefer most recent on tie)
    best = max(runs, key=lambda r: (len(r), r[-1]))

    # Current streak relative to today (or latest date in data if slightly ahead)
    latest_run = runs[-1]
    today = date.today()
    last_day = date.fromisoformat(latest_run[-1])
    if (today - last_day).days <= 1 or last_day >= today:
        cur = latest_run
    else:
        cur = []

    return {
        "streak_cur": len(cur),
        "streak_cur_start": cur[0] if cur else "",
        "streak_cur_end": cur[-1] if cur else "",
        "streak_max": len(best),
        "streak_max_start": best[0],
        "streak_max_end": best[-1],
        "streak_max_days": best,
    }


def _enrich_data(data: dict) -> dict:
    data = dict(data)
    data["contributions"] = data.get("contributions") or (
        data.get("commits", 0) + data.get("prs", 0) + data.get("issues", 0)
    )
    streaks = _compute_streaks(data.get("year_days", {}))
    for k, v in streaks.items():
        if k not in data or (k == "streak_max_days" and not data[k]):
            data[k] = v
    # Keep top 6 log entries and assign fallback relative date labels if missing
    fallback_dates = ["today", "2d ago", "this week", "last week", "Dec 2026", "init"]
    today = date.today()
    enriched_log = []
    for i, entry in enumerate(data.get("log", [])[:6]):
        item = dict(entry)
        if item.get("date"):
            try:
                d = date.fromisoformat(item["date"][:10])
                diff = (today - d).days
                if diff <= 0:
                    rel = "today"
                elif diff == 1:
                    rel = "yesterday"
                elif diff < 7:
                    rel = f"{diff}d ago"
                elif diff < 14:
                    rel = "last week"
                else:
                    rel = d.strftime("%b %Y")
            except ValueError:
                rel = fallback_dates[min(i, len(fallback_dates) - 1)]
            item["rel"] = rel
        else:
            item["rel"] = fallback_dates[min(i, len(fallback_dates) - 1)]
        enriched_log.append(item)
    data["log"] = enriched_log
    return data


def graphql(query: str, variables: dict, token: str) -> dict:
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "squares-readme",
        },
        method="POST",
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = json.load(resp)
            if body.get("errors"):
                raise RuntimeError(f"GraphQL errors: {body['errors']}")
            return body["data"]
        except Exception as exc:
            if attempt == 2:
                raise
            time.sleep(2)
            print(f"retrying graphql ({exc})", file=sys.stderr)


GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100) {
      totalCount
      nodes {
        stargazerCount
        forkCount
        diskUsage
        isPrivate
        primaryLanguage { name }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalPullRequestReviewContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def _parse_graphql_response(user: dict, log: list[dict]) -> dict:
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    year_days = {
        day["date"]: day["contributionCount"]
        for week in cal["weeks"]
        for day in week["contributionDays"]
        if day["contributionCount"] > 0
    }
    nodes = user["repositories"]["nodes"] or []
    public_nodes = [n for n in nodes if not n.get("isPrivate")]
    langs = Counter()
    for n in public_nodes:
        lang = (n.get("primaryLanguage") or {}).get("name")
        if lang:
            langs[lang] += max(n.get("diskUsage") or 0, 1)

    streaks = _compute_streaks(year_days)
    return {
        "contributions": cal["totalContributions"],
        "commits": cc["totalCommitContributions"] + cc.get("restrictedContributionsCount", 0),
        "prs": cc["totalPullRequestContributions"],
        "issues": cc["totalIssueContributions"],
        "stars": sum(n.get("stargazerCount", 0) for n in public_nodes),
        "forks": sum(n.get("forkCount", 0) for n in public_nodes),
        "repos": len(public_nodes) if public_nodes else user["repositories"]["totalCount"],
        "followers": user["followers"]["totalCount"],
        "year_days": year_days,
        "log": log[:6],
        "langs": langs.most_common(6),
        **streaks,
    }


def _fetch_data_graphql(token: str) -> dict:
    gdata = graphql(GRAPHQL_QUERY, {"login": USERNAME}, token)
    log = []
    try:
        res = api(
            f"https://api.github.com/search/commits?q=author:{USERNAME}+is:public"
            f"&sort=author-date&order=desc&per_page=30"
        )
        for item in res.get("items", []):
            repo = item["repository"]["full_name"].split("/")[1]
            msg = item["commit"]["message"].splitlines()[0].strip()
            day = (item.get("author") or {}).get("date") or item["commit"]["author"]["date"]
            if repo.lower() == USERNAME.lower() or msg.lower().startswith("merge "):
                continue
            log.append({"sha": item["sha"][:7], "repo": repo, "msg": msg, "date": day[:10]})
    except Exception as exc:
        print(f"public commit log fetch failed ({exc}); keeping empty log", file=sys.stderr)
    return _parse_graphql_response(gdata["user"], log)


def _fetch_data_live() -> dict:
    token = os.environ.get("PROFILE_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        try:
            return _fetch_data_graphql(token)
        except Exception as exc:
            print(f"GraphQL fetch failed ({exc}); falling back to REST", file=sys.stderr)
    return _fetch_data_rest()


def _fetch_data_rest() -> dict:
    user = api(f"https://api.github.com/users/{USERNAME}")
    repos = api(f"https://api.github.com/users/{USERNAME}/repos?per_page=100")

    page_gap = 1.0 if os.environ.get("GITHUB_TOKEN") else 12.0

    commits_total, year_days, log = 0, Counter(), []
    page, per_page = 1, 100
    while True:
        res = api(
            f"https://api.github.com/search/commits?q=author:{USERNAME}+is:public"
            f"&sort=author-date&order=desc&per_page={per_page}&page={page}"
        )
        commits_total = res["total_count"]
        if commits_total == 0 and res["items"]:
            time.sleep(3)
            probe = api(f"https://api.github.com/search/commits?q=author:{USERNAME}+is:public&per_page=1")
            commits_total = probe["total_count"] or len(res["items"])
        for item in res["items"]:
            day = (item.get("author") or {}).get("date") or item["commit"]["author"]["date"]
            year_days[day[:10]] += 1
        if page == 1:
            for item in res["items"]:
                repo = item["repository"]["full_name"].split("/")[1]
                msg = item["commit"]["message"].splitlines()[0].strip()
                day = (item.get("author") or {}).get("date") or item["commit"]["author"]["date"]
                if repo.lower() == USERNAME.lower() or msg.lower().startswith("merge "):
                    continue
                log.append({"sha": item["sha"][:7], "repo": repo, "msg": msg, "date": day[:10]})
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

    streaks = _compute_streaks(dict(year_days))
    data = {
        "contributions": commits_total + prs + issues,
        "commits": commits_total,
        "prs": prs,
        "issues": issues,
        "stars": sum(r["stargazers_count"] for r in repos),
        "forks": sum(r["forks_count"] for r in repos),
        "repos": user["public_repos"],
        "followers": user["followers"],
        "year_days": dict(year_days),
        "log": log[:6],
        "langs": langs.most_common(6),
        **streaks,
    }
    return data


def fetch_data() -> dict:
    if os.environ.get("SQUARES_USE_CACHE") == "1" and CACHE.exists():
        return _enrich_data(json.loads(CACHE.read_text(encoding="utf-8")))
    try:
        data = _fetch_data_live()
    except Exception as exc:
        if CACHE.exists():
            print(f"falling back to cached data ({exc})", file=sys.stderr)
            return _enrich_data(json.loads(CACHE.read_text(encoding="utf-8")))
        raise
    if data["commits"] == 0 and data["log"] and CACHE.exists():
        cached = json.loads(CACHE.read_text(encoding="utf-8"))
        if cached.get("commits"):
            print("live fetch degraded; keeping cached data", file=sys.stderr)
            return _enrich_data(cached)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(data), encoding="utf-8")
    return _enrich_data(data)


def load_avatar():
    try:
        from PIL import Image
        local = ASSETS / "adam.png"
        if local.exists():
            return Image.open(local).convert("RGBA")
        url = f"https://github.com/{USERNAME}.png?size=460"
        with urllib.request.urlopen(
            urllib.request.Request(url, headers={"User-Agent": "squares-readme"}), timeout=30
        ) as resp:
            return Image.open(io.BytesIO(resp.read())).convert("RGBA")
    except Exception as exc:
        print(f"avatar unavailable: {exc}", file=sys.stderr)
        return None


# ----------------------------------------------------------------- SVG helpers

def anim_hold(delay: float, pop: float = POP) -> str:
    """Fade 0 -> 1 once at delay and stay visible (fill="freeze")."""
    return (
        f'<animate attributeName="opacity" from="0" to="1" '
        f'begin="{delay:.2f}s" dur="{pop:.2f}s" fill="freeze"/>'
    )


def anim_pulse(t_in: float, t_out: float, pop: float = 0.12) -> str:
    """Appear transiently once between t_in and t_out, then stay hidden."""
    total = max(t_out + 0.28 - t_in, pop + 0.35)
    k1 = min(max(pop / total, 0.05), 0.45)
    k2 = min(max((t_out - t_in) / total, k1 + 0.05), 0.95)
    return (
        f'<animate attributeName="opacity" values="0;1;1;0" '
        f'keyTimes="0;{k1:.4f};{k2:.4f};1" '
        f'begin="{t_in:.2f}s" dur="{total:.2f}s" fill="freeze"/>'
    )


def sq(x, y, s, fill, delay, rx=1.4, pop=POP, extra="") -> str:
    rxa = f' rx="{rx}"' if rx else ""
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{s:.1f}" height="{s:.1f}"{rxa} '
        f'fill="{fill}" opacity="0"{extra}>{anim_hold(delay, pop)}</rect>'
    )


def mtext(x, y, s, fill, size, delay, weight=400, anchor="start", spacing=None) -> str:
    ls = f' letter-spacing="{spacing}"' if spacing else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" fill="{fill}" font-family="{FONT}" '
        f'font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" '
        f'opacity="0"{ls}>{escape(s)}{anim_hold(delay, 0.22)}</text>'
    )


def heading(t: dict, x: float, y: float, label: str, cmd: str, delay: float) -> str:
    """10x10 rounded red square + crisp bold monospace label + optional muted shell command."""
    out = [
        f'<rect x="{x}" y="{y + 2}" width="10" height="10" rx="2" fill="{t["red"]}" opacity="0">'
        f'{anim_hold(delay, 0.14)}</rect>',
        mtext(x + 18, y + 12, label, t["ink"], 16, delay + 0.05, weight=700),
    ]
    if cmd:
        cmd_x = x + 18 + len(label) * 9.8 + 12
        out.append(mtext(cmd_x, y + 12, cmd, t["muted"], 13, delay + 0.12))
    return "".join(out)


def clip(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def wrap(text: str, width: int, max_lines: int = 2) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) <= width:
            cur = f"{cur} {w}".strip()
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = clip(lines[-1], width)
    return lines


def fmt_range(start_iso: str, end_iso: str) -> str:
    if not start_iso or not end_iso:
        return ""
    try:
        s = date.fromisoformat(start_iso)
        e = date.fromisoformat(end_iso)
    except ValueError:
        return ""
    if s == e:
        return s.strftime("%b %d")
    if s.month == e.month and s.year == e.year:
        return f"{s.strftime('%b')} {s.day}–{e.day}"
    return f"{s.strftime('%b')} {s.day}–{e.strftime('%b')} {e.day}"


def card(body: str, h: int, aria: str, w: int = W) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img" aria-label="{escape(aria)}">\n{body}\n</svg>\n'
    )


# ----------------------------------------------------------- Authentic icons

def stack_icon(slug: str, uid: str = "s") -> str:
    """Return authentic multi-color vector SVG markup inside a 36x36 viewBox."""
    icons = {
        "python": (
            '<path fill="#3776AB" d="M17.8 3c-7.5 0-7 3.3-7 3.3v3.4h7.1v1H8s-4.8-.5-4.8 7.1'
            ' 4.2 7.3 4.2 7.3h2.5v-3.5s-.1-4.2 4.1-4.2h7.1s4 .1 4-3.9V7c0 0 .6-4-7.3-4z'
            'm-3.9 2.3a1.3 1.3 0 1 1 0 2.6 1.3 1.3 0 0 1 0-2.6z"/>'
            '<path fill="#FFD43B" d="M18.2 33c7.5 0 7-3.3 7-3.3v-3.4h-7.1v-1H28s4.8.5 4.8-7.1'
            '-4.2-7.3-4.2-7.3h-2.5v3.5s.1 4.2-4.1 4.2h-7.1s-4-.1-4 3.9V29c0 0-.6 4 7.3 4z'
            'm3.9-2.3a1.3 1.3 0 1 1 0-2.6 1.3 1.3 0 0 1 0 2.6z"/>'
        ),
        "typescript": (
            '<rect x="2" y="2" width="32" height="32" rx="4" fill="#3178C6"/>'
            '<text x="31" y="29" text-anchor="end" fill="#ffffff" '
            'font-family="system-ui, -apple-system, Segoe UI, Arial, sans-serif" '
            'font-size="16" font-weight="800" letter-spacing="-0.5">TS</text>'
        ),
        "javascript": (
            '<rect x="2" y="2" width="32" height="32" rx="4" fill="#F7DF1E"/>'
            '<text x="31" y="29" text-anchor="end" fill="#000000" '
            'font-family="system-ui, -apple-system, Segoe UI, Arial, sans-serif" '
            'font-size="16" font-weight="800" letter-spacing="-0.5">JS</text>'
        ),
        "react": (
            '<g fill="none" stroke="#61DAFB" stroke-width="1.9">'
            '<ellipse cx="18" cy="18" rx="15" ry="5.8"/>'
            '<ellipse cx="18" cy="18" rx="15" ry="5.8" transform="rotate(60 18 18)"/>'
            '<ellipse cx="18" cy="18" rx="15" ry="5.8" transform="rotate(120 18 18)"/>'
            '</g>'
            '<circle cx="18" cy="18" r="2.9" fill="#61DAFB"/>'
        ),
        "fastapi": (
            '<circle cx="18" cy="18" r="16" fill="#009688"/>'
            '<path fill="#ffffff" d="M19.8 7.5 10.6 20h6.6l-1.4 8.5L25.4 16h-6.6l1-8.5z"/>'
        ),
        "nodejs": (
            '<path fill="#5FA04E" d="M18 2.2 31.8 10.1v15.8L18 33.8 4.2 25.9V10.1z"/>'
            '<path fill="#333333" opacity="0.22" d="M18 2.2v31.6l13.8-7.9V10.1z"/>'
            '<text x="18" y="22.5" text-anchor="middle" fill="#ffffff" '
            'font-family="system-ui, -apple-system, Segoe UI, Arial, sans-serif" '
            'font-size="11.5" font-weight="800">JS</text>'
        ),
        "mongodb": (
            '<path fill="#47A248" d="M18 2.5C15.5 7 9.5 11.4 9.5 19.6c0 5.6 3.9 9.7 7.7 11.1'
            'l.8 2.8.8-2.8c3.8-1.4 7.7-5.5 7.7-11.1C26.5 11.4 20.5 7 18 2.5z"/>'
            '<path fill="#3F8E3F" d="M18 2.5v28.2c3.8-1.4 7.7-5.5 7.7-11.1C25.7 11.4 20.5 7 18 2.5z"/>'
            '<path fill="#B8C4C2" d="M17.4 10.5h1.2v20.2h-1.2z"/>'
        ),
        "gemini": (
            f'<defs><linearGradient id="{uid}-gem" x1="0%" y1="0%" x2="100%" y2="100%">'
            '<stop offset="0%" stop-color="#4285F4"/>'
            '<stop offset="55%" stop-color="#9B72CB"/>'
            '<stop offset="100%" stop-color="#D96570"/>'
            '</linearGradient></defs>'
            f'<path fill="url(#{uid}-gem)" d="M18 2c1 8.8 7.2 15 16 16-8.8 1-15 7.2-16 16'
            '-1-8.8-7.2-15-16-16 8.8-1 15-7.2 16-16z"/>'
        ),
        "vite": (
            f'<defs><linearGradient id="{uid}-vite" x1="0%" y1="0%" x2="100%" y2="100%">'
            '<stop offset="0%" stop-color="#41D1FF"/>'
            '<stop offset="100%" stop-color="#BD34FE"/>'
            '</linearGradient></defs>'
            f'<path fill="url(#{uid}-vite)" d="M33.2 7.5 18.8 32.8a1 1 0 0 1-1.7 0L2.8 7.5'
            'a1 1 0 0 1 1-1.5l14 2.5a1 1 0 0 0 .4 0l14-2.5a1 1 0 0 1 1 1.5z"/>'
            '<path fill="#FFC517" d="M24.6 3.2 14.3 5.2a.6.6 0 0 0-.5.6l-.6 10.6a.6.6 0 0 0 .7.6'
            'l2.9-.7a.6.6 0 0 1 .7.7l-.9 4.2a.6.6 0 0 0 .8.7l1.8-.5a.6.6 0 0 1 .7.7l-1.4 6.6'
            'c-.1.4.4.7.7.3l.2-.2 8.2-16.3a.6.6 0 0 0-.6-.8l-3 .6a.6.6 0 0 1-.7-.8l2-6.8'
            'a.6.6 0 0 0-.7-.7z"/>'
        ),
        "tailwind": (
            '<path fill="#38BDF8" d="M18 9.2c-4.3 0-7 2.1-8 6.4 1.6-2.1 3.5-2.9 5.6-2.4'
            ' 1.2.3 2.1 1.2 3.1 2.2 1.6 1.6 3.4 3.4 7.3 3.4 4.3 0 7-2.1 8-6.4-1.6 2.1-3.5 2.9'
            '-5.6 2.4-1.2-.3-2.1-1.2-3.1-2.2-1.6-1.6-3.4-3.4-7.3-3.4zm-8 9.6c-4.3 0-7 2.1-8 6.4'
            ' 1.6-2.1 3.5-2.9 5.6-2.4 1.2.3 2.1 1.2 3.1 2.2 1.6 1.6 3.4 3.4 7.3 3.4 4.3 0 7-2.1'
            ' 8-6.4-1.6 2.1-3.5 2.9-5.6 2.4-1.2-.3-2.1-1.2-3.1-2.2-1.6-1.6-3.4-3.4-7.3-3.4z"/>'
        ),
        "docker": (
            '<g fill="#2496ED">'
            '<rect x="7" y="14" width="4" height="3.6" rx="0.5"/>'
            '<rect x="11.7" y="14" width="4" height="3.6" rx="0.5"/>'
            '<rect x="16.4" y="14" width="4" height="3.6" rx="0.5"/>'
            '<rect x="21.1" y="14" width="4" height="3.6" rx="0.5"/>'
            '<rect x="11.7" y="9.7" width="4" height="3.6" rx="0.5"/>'
            '<rect x="16.4" y="9.7" width="4" height="3.6" rx="0.5"/>'
            '<rect x="21.1" y="9.7" width="4" height="3.6" rx="0.5"/>'
            '<rect x="16.4" y="5.4" width="4" height="3.6" rx="0.5"/>'
            '<path d="M33.6 16.5c-.9-.6-2.9-.8-4.5-.5-.2-1.6-1.1-2.9-2.2-3.8l-.4-.4-.4.4'
            'c-.9 1-1.3 2.7-1.2 4 .1.7.3 1.4.7 1.9-.6.4-1.4.7-2.5.7H2.5l-.1.7c-.2 2.4.3 5.5'
            ' 2 7.8 2 2.7 4.9 4 8.8 4 8.4 0 14.6-3.8 17.5-10.9 1.2 0 3.7 0 5-2.5.1-.2.3-.7.4-.9'
            'l-.5-.3-.1-.1c-.3-.2-.9-.5-1.9-1.1z"/>'
            '</g>'
        ),
        "firebase": (
            '<path fill="#FFA000" d="M8 27.6 12.1 4.5a.8.8 0 0 1 1.5-.2l4.1 7.7z"/>'
            '<path fill="#F57C00" d="M8 27.6 18.8 7.5a.8.8 0 0 1 1.4 0l7.7 20.1-9.9 5.5z"/>'
            '<path fill="#FFCA28" d="M8 27.6 25.1 10.6a.8.8 0 0 1 1.3.4l2.1 16.6-10.5 5.8z"/>'
        ),
        "n8n": (
            '<g fill="none" stroke="#EA4B71" stroke-width="2.4" stroke-linecap="round">'
            '<path d="M9.5 18h6.5c2 0 3-5.5 5-5.5h5"/>'
            '<path d="M16 18c2 0 3 5.5 5 5.5h5"/>'
            '</g>'
            '<circle cx="6.5" cy="18" r="3.4" fill="#0d1117" stroke="#EA4B71" stroke-width="2.4"/>'
            '<circle cx="29" cy="12.5" r="3.4" fill="#0d1117" stroke="#EA4B71" stroke-width="2.4"/>'
            '<circle cx="29" cy="23.5" r="3.4" fill="#0d1117" stroke="#EA4B71" stroke-width="2.4"/>'
        ),
        "git": (
            '<g transform="translate(18 18) rotate(45) translate(-12 -12)">'
            '<rect width="24" height="24" rx="3.2" fill="#F05032"/>'
            '<path d="M11 0v14.8M11 7.4l6.2 6.2" stroke="#ffffff" stroke-width="2.3" fill="none"/>'
            '<circle cx="11" cy="7.4" r="2.5" fill="#ffffff"/>'
            '<circle cx="11" cy="15.5" r="2.5" fill="#ffffff"/>'
            '<circle cx="17.2" cy="13.6" r="2.5" fill="#ffffff"/>'
            '</g>'
        ),
    }
    return icons.get(slug, "")


def social_icon(slug: str, t: dict) -> str:
    """Centered 20x20 vector icon for social link cards."""
    if slug == "portfolio":
        return (
            f'<g fill="none" stroke="{t["globe_icon"]}" stroke-width="1.8">'
            '<circle cx="10" cy="10" r="8"/>'
            '<ellipse cx="10" cy="10" rx="3.6" ry="8"/>'
            '<line x1="2" y1="10" x2="18" y2="10"/>'
            '</g>'
        )
    if slug == "github":
        return (
            f'<path fill="{t["gh_icon"]}" fill-rule="evenodd" d="M10 1.2a8.8 8.8 0 0 0-2.78 17.15'
            'c.44.08.6-.19.6-.42v-1.48c-2.45.53-2.96-1.18-2.96-1.18-.4-1.02-.98-1.29-.98-1.29'
            '-.8-.55.06-.54.06-.54.89.06 1.35.91 1.35.91.79 1.35 2.07.96 2.57.73.08-.57.31-.96'
            '.56-1.18-1.95-.22-4-.98-4-4.35 0-.96.34-1.74.9-2.36-.09-.22-.39-1.12.09-2.33 0 0'
            ' .74-.24 2.42.9a8.4 8.4 0 0 1 4.4 0c1.68-1.14 2.42-.9 2.42-.9.48 1.21.18 2.11.09'
            ' 2.33.56.62.9 1.4.9 2.36 0 3.38-2.06 4.12-4.02 4.34.32.27.6.81.6 1.64v2.43c0 .24'
            '.16.51.61.42A8.8 8.8 0 0 0 10 1.2z"/>'
        )
    if slug == "linkedin":
        return (
            '<rect x="1.5" y="1.5" width="17" height="17" rx="3" fill="#0A66C2"/>'
            '<text x="10" y="14.2" text-anchor="middle" fill="#ffffff" '
            'font-family="system-ui, -apple-system, Segoe UI, Arial, sans-serif" '
            'font-size="11" font-weight="800">in</text>'
        )
    # email
    return (
        f'<g fill="none" stroke="{t["mail_icon"]}" stroke-width="1.8" stroke-linejoin="round">'
        '<rect x="2" y="4" width="16" height="12" rx="2"/>'
        '<path d="M2.5 5l7.5 5.6L17.5 5"/>'
        '</g>'
    )


# ---------------------------------------------------- card 1: hero/about/stack

def _portrait_squares(avatar_img, t: dict, px: float, py: float, d_start: float) -> list[str]:
    max_cols, max_rows, size, step = 44, 44, 4.6, 5.6
    shades = t["portrait"]
    out = []

    if avatar_img is None:
        for r in range(32):
            for c in range(32):
                dist = math.hypot((c - 15.5) / 14.0, (r - 15.5) / 15.0)
                if dist <= 1.0:
                    delay = d_start + ((r * 37 + c * 17 + r * c) % 31) * 0.045
                    out.append(sq(px + c * 7.5, py + r * 7.5, 6.0, shades[(r + c) % len(shades)], delay, rx=1.2))
        return out

    from PIL import Image, ImageFilter
    img = avatar_img.convert("RGBA")
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)

    # Subtle sharpening on RGB only so facial features pop without altering cutout alpha
    rgb = img.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.2, percent=135, threshold=2))
    alpha = img.getchannel("A")
    img = Image.merge("RGBA", (*rgb.split(), alpha))

    bw, bh = img.size
    scale = min(max_cols / bw, max_rows / bh)
    cols = max(1, round(bw * scale))
    rows = max(1, round(bh * scale))
    resized = img.resize((cols, rows), Image.Resampling.LANCZOS)

    # Center inside the hero slot (same footprint beside ADAM)
    px_off = px + (max_cols * step - cols * step) / 2
    py_off = py + (240.0 - rows * step) / 2

    # Compute luminance strictly over opaque pixels so transparency never skews contrast
    pixels = resized.load()
    opaque_lums = []
    for r in range(rows):
        for c in range(cols):
            rv, gv, bv, av = pixels[c, r]
            if av >= 80:
                opaque_lums.append(0.299 * rv + 0.587 * gv + 0.114 * bv)

    if not opaque_lums:
        return out

    opaque_lums.sort()
    lo = opaque_lums[int(0.02 * (len(opaque_lums) - 1))]
    hi = opaque_lums[int(0.98 * (len(opaque_lums) - 1))]
    span = max(hi - lo, 1.0)

    for r in range(rows):
        for c in range(cols):
            rv, gv, bv, av = pixels[c, r]
            if av < 80:
                continue
            lum = 0.299 * rv + 0.587 * gv + 0.114 * bv
            norm = min(max((lum - lo) / span, 0.0), 1.0)
            curved = norm ** 0.92
            idx = min(len(shades) - 1, int(curved * len(shades)))
            delay = d_start + ((r * 37 + c * 17 + r * c) % 31) * 0.045
            out.append(sq(px_off + c * step, py_off + r * step, size, shades[idx], delay, rx=0.9))
    return out


def _big_name_matrix(text: str, x: float, y: float, t: dict) -> list[str]:
    cell, step, rx = 15, 18, 2
    grid_h = 7
    grid = []
    for r in range(grid_h):
        row_bits = []
        for idx, ch in enumerate(text):
            if idx > 0:
                row_bits.append("0")
            row_bits.extend(G57[ch][r])
        grid.append(row_bits)

    grid_w = len(grid[0])
    out = []
    noise_shades = t["matrix_noise"]

    for r in range(grid_h):
        for c in range(grid_w):
            sx = x + c * step
            sy = y + r * step
            h = (r * 53 + c * 29 + r * c * 7) % 100
            if grid[r][c] == "1":
                delay = 0.25 + (h / 100.0) * 1.25
                out.append(sq(sx, sy, cell, t["red"], delay, rx=rx, pop=0.14))
            else:
                if h < 65:
                    t_in = 0.12 + ((h * 3) % 70) / 100.0
                    t_out = 1.85 + ((h * 5) % 60) / 100.0
                    color = noise_shades[h % len(noise_shades)]
                    out.append(
                        f'<rect x="{sx:.1f}" y="{sy:.1f}" width="{cell}" height="{cell}" rx="{rx}" '
                        f'fill="{color}" opacity="0">{anim_pulse(t_in, t_out, 0.12)}</rect>'
                    )
    return out


def build_log(data: dict, t: dict, avatar_img, suffix: str) -> str:
    p = []
    PAD = 24

    # ---- 1. Hero row
    p.extend(_portrait_squares(avatar_img, t, PAD, 20, 0.0))

    NX, NY = 304, 44
    p.extend(_big_name_matrix(NAME_BIG, NX, NY, t))
    p.append(mtext(NX, 198, BIO, t["ink"], 14.5, 1.85, weight=600))
    p.append(sq(NX, 213, 7, t["red"], 2.05, rx=1.5))
    p.append(mtext(NX + 15, 221, LOCATION, t["muted"], 13, 2.1))

    # ---- 2. About (git log --graph), terminal-free
    AY = 296
    d = 1.2
    p.append(heading(t, PAD, AY, "about", "git log --graph", d))
    d += 0.35

    log_items = data["log"][:6]
    LH = 36
    row0_y = AY + 48
    GX = PAD + 8  # x=32

    if len(log_items) > 1:
        line_h = (len(log_items) - 1) * LH
        p.append(
            f'<rect x="{GX - 1}" y="{row0_y - 4}" width="2" height="0" fill="{t["red"]}" opacity="1">'
            f'<animate attributeName="height" from="0" to="{line_h}" '
            f'begin="{d:.2f}s" dur="{len(log_items) * 0.22:.2f}s" fill="freeze"/>'
            f'</rect>'
        )

    for i, item in enumerate(log_items):
        ry = row0_y + i * LH
        ld = d + i * 0.22

        # Graph node: hollow top ring, filled middle dots, filled bottom square
        if i == 0:
            p.append(
                f'<circle cx="{GX}" cy="{ry - 4}" r="5" fill="{t["ring_bg"]}" '
                f'stroke="{t["red"]}" stroke-width="2.2" opacity="0">{anim_hold(ld, 0.14)}</circle>'
            )
        elif i == len(log_items) - 1:
            p.append(sq(GX - 4.5, ry - 8.5, 9, t["red"], ld, rx=1.5))
        else:
            p.append(
                f'<circle cx="{GX}" cy="{ry - 4}" r="4.5" fill="{t["red"]}" opacity="0">'
                f'{anim_hold(ld, 0.14)}</circle>'
            )

        # Commit text line
        head_xml = f' <tspan fill="{t["red"]}" font-weight="600">(HEAD → main)</tspan>' if i == 0 else ""
        max_msg = 50 if i == 0 else 68
        summary = clip(f'{item["repo"]}: {item["msg"]}', max_msg)
        p.append(
            f'<text x="{PAD + 28}" y="{ry}" font-family="{FONT}" font-size="12.5" opacity="0">'
            f'<tspan fill="{t["muted"]}">{escape(item["sha"])}</tspan>{head_xml} '
            f'<tspan fill="{t["ink"]}">{escape(summary)}</tspan>'
            f'{anim_hold(ld + 0.04, 0.18)}</text>'
        )
        p.append(mtext(W - PAD, ry, item.get("rel", ""), t["subtle"], 11.5, ld + 0.08, anchor="end"))

    # ---- 3. Stack (2 rows x 7 columns of authentic brand icons)
    SY = row0_y + len(log_items) * LH + 28
    d_stack = d + len(log_items) * 0.22 + 0.35
    p.append(heading(t, PAD, SY, "stack", f"ls ~/stack | wc -l  {len(STACK)}", d_stack))
    d_stack += 0.3

    per_row = 7
    col_step = 118
    row_step = 82
    start_x = PAD + 14 + 34  # center of first icon = 72
    icon_y0 = SY + 36
    uid_prefix = "dk" if suffix == "" else "lt"

    for i, (slug, label) in enumerate(STACK):
        row, col = divmod(i, per_row)
        cx = start_x + col * col_step
        iy = icon_y0 + row * row_step
        id_ = d_stack + i * 0.1
        inner = stack_icon(slug, uid=f"{uid_prefix}{i}")
        # Adjust n8n ring fill to match theme bg
        if slug == "n8n":
            inner = inner.replace("#0d1117", t["ring_bg"])
        p.append(
            f'<g opacity="0" transform="translate({cx - 18:.1f},{iy:.1f})">'
            f'{inner}{anim_hold(id_, 0.16)}</g>'
        )
        p.append(mtext(cx, iy + 54, label, t["ink"], 12, id_ + 0.04, anchor="middle"))

    H = icon_y0 + ((len(STACK) + per_row - 1) // per_row) * row_step + 10
    return card("".join(p), H, f"{USERNAME}: {BIO}. Recent git log and tech stack.")


# ------------------------------------------------------------- card 2: stats

def build_stats(data: dict, t: dict) -> str:
    p = []
    PAD = 24

    # ---- Top Left: stats brick bars (x = 24..490)
    p.append(heading(t, PAD, 24, "stats", "", 0.0))
    bars = [
        ("commits", data["commits"]),
        ("PRs", data["prs"]),
        ("issues", data["issues"]),
        ("stars", data["stars"]),
        ("repos", data["repos"]),
    ]
    top_val = max(v for _, v in bars) or 1
    bw, bh, bgap = 54, 8, 2.5
    col_step = 84
    baseline = 218
    max_bricks = 12
    brick_shades = t["brick_shades"]

    for i, (label, val) in enumerate(bars):
        x = PAD + 14 + i * col_step
        if val > 0:
            n_bricks = max(1, round(max_bricks * math.sqrt(val / top_val)))
        else:
            n_bricks = 0
        bd = 0.25 + i * 0.18
        for k in range(n_bricks):
            by = baseline - (k + 1) * bh - k * bgap
            shade_idx = min(len(brick_shades) - 1, int(k * len(brick_shades) / max(n_bricks, 1)))
            p.append(
                f'<rect x="{x:.1f}" y="{by:.1f}" width="{bw}" height="{bh}" rx="1.5" '
                f'fill="{brick_shades[shade_idx]}" opacity="0">{anim_hold(bd + k * 0.045, 0.1)}</rect>'
            )
        top_y = baseline - n_bricks * (bh + bgap) - 8 if n_bricks else baseline - 10
        p.append(mtext(x + bw / 2, top_y, f"{val:,}", t["ink"], 14.5, bd + n_bricks * 0.045 + 0.05, weight=700, anchor="middle"))
        p.append(mtext(x + bw / 2, baseline + 20, label, t["muted"], 12, bd + 0.1, anchor="middle"))

    # ---- Top Right: languages 10x6 waffle grid (x = 520..856)
    LX = 520
    p.append(heading(t, LX, 24, "languages", "", 0.4))
    langs = data.get("langs", [])[:5]
    total_lang = sum(v for _, v in langs) or 1
    waffle_colors = t["waffle"]
    gw, gh, wcell, wgap = 10, 6, 13, 3
    total_cells = gw * gh  # 60

    counts = []
    assigned = 0
    for idx, (lang, val) in enumerate(langs):
        n = round(total_cells * val / total_lang)
        if idx == len(langs) - 1:
            n = max(0, total_cells - assigned)
        counts.append(n)
        assigned += n

    cell_fills = []
    for idx, n in enumerate(counts):
        cell_fills.extend([waffle_colors[idx % len(waffle_colors)]] * n)
    cell_fills.extend([t["empty"]] * max(0, total_cells - len(cell_fills)))
    cell_fills = cell_fills[:total_cells]

    wy0 = 84
    for i, colr in enumerate(cell_fills):
        r, c = divmod(i, gw)
        gx = LX + c * (wcell + wgap)
        gy = wy0 + r * (wcell + wgap)
        p.append(sq(gx, gy, wcell, colr, 0.55 + i * 0.018, rx=2.0, pop=0.1))

    leg_x = LX + gw * (wcell + wgap) + 18  # 698
    for i, (lang, val) in enumerate(langs):
        pct = 100.0 * val / total_lang
        ly = wy0 + 4 + i * 20
        p.append(sq(leg_x, ly, 9, waffle_colors[i % len(waffle_colors)], 0.8 + i * 0.08, rx=1.8))
        p.append(mtext(leg_x + 16, ly + 8.5, clip(lang, 11), t["ink"], 12, 0.85 + i * 0.08))
        p.append(mtext(W - PAD, ly + 8.5, f"{pct:.0f}%", t["muted"], 11.5, 0.88 + i * 0.08, anchor="end"))

    # ---- Bottom row: streak 52x7 calendar (y = 245..420)
    SY = 264
    p.append(heading(t, PAD, SY, "streak", "", 1.2))
    d_streak = 1.45

    weeks, cell, step = 52, 9.8, 11.8
    cal_x, cal_y = 56, SY + 49  # 294

    # Weekday labels
    for dow, name in ((0, "Mon"), (2, "Wed"), (4, "Fri")):
        p.append(mtext(PAD, cal_y + dow * step + 8.5, name, t["muted"], 10.5, d_streak))

    today = date.today()
    monday = today - timedelta(days=today.weekday())
    start = monday - timedelta(weeks=weeks - 1)
    day_counts = data.get("year_days", {})
    peak = max(day_counts.values()) if day_counts else 1
    peak = peak or 1
    levels = [t["empty"], t["red4"], t["red3"], t["red2"], t["red"]]
    best_set = set(data.get("streak_max_days", []))

    seen_months = set()
    for wk in range(weeks):
        for dow in range(7):
            day = start + timedelta(days=wk * 7 + dow)
            iso = day.isoformat()
            if day.day <= 7 and (day.year, day.month) not in seen_months:
                seen_months.add((day.year, day.month))
                p.append(mtext(cal_x + wk * step, cal_y - 10, day.strftime("%b"), t["muted"], 10.5, d_streak + wk * 0.015))
            if day > today:
                continue
            v = day_counts.get(iso, 0)
            lvl = 0 if v == 0 else min(4, 1 + int(3 * v / peak))
            delay = d_streak + (wk * 7 + dow) * 0.008
            extra = (
                f' stroke="{t["streak_stroke"]}" stroke-width="1.3"'
                if iso in best_set else ""
            )
            p.append(sq(cal_x + wk * step, cal_y + dow * step, cell, levels[lvl], delay, rx=1.8, pop=0.1, extra=extra))

    # Right metrics panel
    MX = 686
    d_m = d_streak + 0.8
    cur_rng = fmt_range(data.get("streak_cur_start", ""), data.get("streak_cur_end", ""))
    max_rng = fmt_range(data.get("streak_max_start", ""), data.get("streak_max_end", ""))
    metrics = [
        (f"{data['contributions']:,}", "contributions this year", t["red"], 20),
        (f"{data['streak_cur']} days", f"current streak · {cur_rng}" if cur_rng else "current streak", t["ink"], 18),
        (f"{data['streak_max']} days", f"longest streak · {max_rng}" if max_rng else "longest streak", t["ink"], 18),
    ]
    for i, (big, small, color, fsize) in enumerate(metrics):
        my = cal_y + 16 + i * 34
        p.append(mtext(MX, my, big, color, fsize, d_m + i * 0.2, weight=700))
        p.append(mtext(MX, my + 14, small, t["muted"], 10.5, d_m + i * 0.2 + 0.08))

    H = cal_y + 7 * step + 24
    return card("".join(p), int(H), f"{USERNAME}'s GitHub stats, languages, and contribution streak.")


# --------------------------------------------------------- card 3: projects

def build_projects(t: dict) -> str:
    p = []
    PAD = 24
    p.append(heading(t, PAD, 24, "projects", "gh repo list --pinned", 0.0))

    cw, ch, gap = 406, 126, 20
    y0 = 64
    for i, (name, desc, lang, lang_color, tags) in enumerate(PROJECTS):
        row, col = divmod(i, 2)
        x = PAD + col * (cw + gap)
        y = y0 + row * (ch + gap)
        bd = 0.25 + i * 0.22

        # Sleek bordered card
        p.append(
            f'<g opacity="0">{anim_hold(bd, 0.2)}'
            f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="6" '
            f'fill="{t["card_bg"]}" stroke="{t["border"]}" stroke-width="1"/>'
        )
        # Small vector repo-book icon
        p.append(
            f'<g transform="translate({x + 16},{y + 17})" fill="none" stroke="{t["muted"]}" '
            'stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M2 1.5h9.5v11H2a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1z"/>'
            '<path d="M1 10.5h10.5"/>'
            '</g>'
        )
        # Bold red repo name
        name_x = x + 35
        p.append(
            f'<text x="{name_x}" y="{y + 28}" fill="{t["red"]}" font-family="{FONT}" '
            f'font-size="14.5" font-weight="700">{escape(name)}</text>'
        )
        # Public pill badge
        pill_x = name_x + len(name) * 8.9 + 10
        p.append(
            f'<rect x="{pill_x:.1f}" y="{y + 15}" width="46" height="17" rx="8.5" '
            f'fill="none" stroke="{t["pill_border"]}" stroke-width="1"/>'
            f'<text x="{pill_x + 23:.1f}" y="{y + 27}" text-anchor="middle" fill="{t["muted"]}" '
            f'font-family="{FONT}" font-size="10">Public</text>'
        )
        # 3 tiny red contribution squares in top-right corner
        for sq_i, fill in enumerate((t["red3"], t["red2"], t["red"])):
            p.append(
                f'<rect x="{x + cw - 38 + sq_i * 8}" y="{y + 20}" width="6" height="6" rx="1" fill="{fill}"/>'
            )

        # 2-line wrapped description
        for wi, line in enumerate(wrap(desc, 50, max_lines=2)):
            p.append(
                f'<text x="{x + 16}" y="{y + 60 + wi * 18}" fill="{t["muted"]}" '
                f'font-family="{FONT}" font-size="12.5">{escape(line)}</text>'
            )

        # Bottom row: language dot + primary language + muted tech tags
        by = y + ch - 20
        p.append(f'<circle cx="{x + 21}" cy="{by - 4}" r="4.5" fill="{lang_color}"/>')
        p.append(
            f'<text x="{x + 31}" y="{by}" fill="{t["ink"]}" font-family="{FONT}" '
            f'font-size="11.5" font-weight="600">{escape(lang)}</text>'
        )
        tag_x = x + 31 + len(lang) * 7.2 + 12
        tags_str = " · ".join(tags)
        p.append(
            f'<text x="{tag_x:.1f}" y="{by}" fill="{t["subtle"]}" font-family="{FONT}" '
            f'font-size="11.5">{escape(tags_str)}</text>'
        )
        p.append('</g>')

    H = y0 + 2 * ch + gap + 12
    return card("".join(p), H, f"{USERNAME}'s pinned GitHub projects.")


# ------------------------------------------------ clickable social link SVGs

def build_social(slug: str, label: str, t: dict, idx: int) -> str:
    sw, sh = 208, 52
    # Center icon (20px) + 10px gap + text width
    tw = len(label) * 8.4
    start_x = (sw - (20 + 10 + tw)) / 2
    bd = 0.2 + idx * 0.12
    body = (
        f'<g opacity="0">{anim_hold(bd, 0.2)}'
        f'<rect x="1" y="1" width="{sw - 2}" height="{sh - 2}" rx="6" '
        f'fill="{t["card_bg"]}" stroke="{t["border"]}" stroke-width="1"/>'
        f'<g transform="translate({start_x:.1f},{(sh - 20) / 2:.1f})">{social_icon(slug, t)}</g>'
        f'<text x="{start_x + 30:.1f}" y="{sh / 2 + 5:.1f}" fill="{t["ink"]}" '
        f'font-family="{FONT}" font-size="13.5" font-weight="700">{escape(label)}</text>'
        '</g>'
    )
    return card(body, sh, f"{label} link", w=sw)


# ------------------------------------------------------------- card 5: footer

def build_footer(data: dict, t: dict) -> str:
    p = []
    PAD = 24
    commits = data["contributions"]
    p.append(
        f'<text x="{PAD}" y="28" font-family="{FONT}" font-size="14" opacity="0">'
        f'<tspan fill="{t["red"]}" font-weight="700">$</tspan> '
        f'<tspan fill="{t["ink"]}" font-weight="700">git push origin main</tspan>'
        f'{anim_hold(0.1, 0.18)}</text>'
    )
    p.append(
        mtext(
            PAD, 50,
            f"Writing objects: 100% ({commits:,}/{commits:,}), done.",
            t["muted"], 12.5, 0.35,
        )
    )
    n_sq, size, step = 58, 10, 14.4
    for i in range(n_sq):
        p.append(sq(PAD + i * step, 64, size, t["red"], 0.45 + i * 0.04, rx=1.5, pop=0.1))
    return card("".join(p), 94, "git push origin main progress bar.")


if __name__ == "__main__":
    try:
        data = fetch_data()
    except Exception as exc:
        sys.exit(f"could not fetch GitHub data: {exc}")
    avatar_img = load_avatar()
    ASSETS.mkdir(parents=True, exist_ok=True)
    for name, theme in THEMES.items():
        suffix = "" if name == "dark" else f"-{name}"
        outputs = [
            (f"squares-log{suffix}.svg", build_log(data, theme, avatar_img, suffix)),
            (f"squares-stats{suffix}.svg", build_stats(data, theme)),
            (f"squares-projects{suffix}.svg", build_projects(theme)),
            (f"squares-footer{suffix}.svg", build_footer(data, theme)),
        ]
        for idx, (slug, label) in enumerate(SOCIALS):
            outputs.append((f"squares-social-{slug}{suffix}.svg", build_social(slug, label, theme, idx)))
        for filename, content in outputs:
            out = ASSETS / filename
            out.write_text(content, encoding="utf-8")
            print(f"wrote {out.name} ({out.stat().st_size / 1024:.1f} KB)")
    print(
        f"contributions={data['contributions']} commits={data['commits']} prs={data['prs']} "
        f"issues={data['issues']} stars={data['stars']} repos={data['repos']} "
        f"streak={data['streak_cur']}/{data['streak_max']} "
        f"max_range={data.get('streak_max_start')}..{data.get('streak_max_end')}"
    )
