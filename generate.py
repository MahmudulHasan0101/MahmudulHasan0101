#!/usr/bin/env python3
"""Generates README.md + SVG assets for a GitHub profile. Stdlib only."""
import json, os, sys, urllib.request, urllib.error
from html import escape
from pathlib import Path

BASE = Path(__file__).resolve().parent

KEYS = ["GH_USERNAME", "GH_TOKEN", "FEATURED_REPOS", "HEADLINE", "TAGLINE",
        "ROLE_FIT", "LOCATION", "README_PATH", "OUT_DIR"]
DEFAULTS = {
    "HEADLINE": "C++ engine &amp; systems developer",
    "TAGLINE": "Game engines · networking · full-stack when needed",
    "ROLE_FIT": "C++ · Game engine / rendering · Networking · TypeScript",
    "LOCATION": "Mars",
    "FEATURED_REPOS": "",
    "README_PATH": "README.md",
    "OUT_DIR": "assets",
}

# ---------- config: profile.env (committed) -> .env (local, secret) -> real env vars ----------
def read_env_file(path):
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out

def load_config():
    cfg = dict(DEFAULTS)
    cfg.update(read_env_file(BASE / "profile.env"))
    cfg.update(read_env_file(BASE / ".env"))
    cfg.update({k: os.environ[k] for k in KEYS if os.environ.get(k)})
    return cfg

# ---------- GitHub API ----------
def api(url, token, payload=None):
    req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload else None)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "profile-readme-generator")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if payload:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def get_repos(user, token):
    repos, page = [], 1
    while True:
        batch = api(f"https://api.github.com/users/{user}/repos?per_page=100&type=owner&page={page}", token)
        repos += batch
        if len(batch) < 100:
            return repos
        page += 1

def get_languages(repos, token):
    totals = {}
    for r in repos:
        if r.get("fork"):
            continue
        try:
            for lang, b in api(r["languages_url"], token).items():
                totals[lang] = totals.get(lang, 0) + b
        except Exception as e:
            print(f"  language fetch failed for {r['name']}: {e}")
    return totals

CAL_QUERY = """query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{
totalContributions weeks{contributionDays{date contributionCount}}}}}}"""

def get_calendar(user, token):
    if not token:
        print("  no GH_TOKEN: skipping contributions/heatmap")
        return 0, []
    try:
        d = api("https://api.github.com/graphql", token, {"query": CAL_QUERY, "variables": {"u": user}})
        cal = d["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        weeks = [[x["contributionCount"] for x in w["contributionDays"]] for w in cal["weeks"]]
        return cal["totalContributions"], weeks
    except Exception as e:
        print(f"  calendar fetch failed: {e}")
        return 0, []

# ---------- SVG ----------
BG, BORDER, TEXT, MUTED, ACCENT = "#0d1117", "#30363d", "#e6edf3", "#8b949e", "#58a6ff"
FONT = "Segoe UI, Helvetica, Arial, sans-serif"
LANG_COLORS = {"C++": "#f34b7d", "TypeScript": "#3178c6", "JavaScript": "#f1e05a", "HTML": "#e34c26",
               "Python": "#3572A5", "C": "#555555", "CSS": "#563d7c", "GLSL": "#5686a5",
               "CMake": "#DA3434", "Shell": "#89e051", "Java": "#b07219", "Kotlin": "#A97BFF",
               "Dart": "#00B4AB", "Batchfile": "#C1F12E", "Rust": "#dea584", "Go": "#00ADD8"}
FALLBACK = ["#8957e5", "#d29922", "#3fb950", "#db61a2", "#79c0ff"]

def lang_color(name):
    return LANG_COLORS.get(name) or FALLBACK[sum(map(ord, name)) % len(FALLBACK)]

def wrap(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="{FONT}"><rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="10" '
            f'fill="{BG}" stroke="{BORDER}"/>{body}</svg>')

def stats_svg(items):
    w, h = 900, 120
    cw = w / len(items)
    body = ""
    for i, (val, label) in enumerate(items):
        cx = cw * i + cw / 2
        body += (f'<text x="{cx}" y="62" text-anchor="middle" font-size="34" font-weight="700" '
                 f'fill="{ACCENT}">{escape(str(val))}</text>'
                 f'<text x="{cx}" y="90" text-anchor="middle" font-size="14" fill="{MUTED}">{escape(label)}</text>')
    return wrap(w, h, body)

def stack_svg(langs):
    w, h, x, bw = 900, 130, 30, 840
    body = (f'<text x="30" y="32" font-size="16" font-weight="600" fill="{TEXT}">'
            f'Languages (public, non-fork repos)</text>'
            f'<clipPath id="c"><rect x="{x}" y="48" width="{bw}" height="14" rx="7"/></clipPath><g clip-path="url(#c)">')
    cx = x
    for name, pct in langs:
        wd = bw * pct / 100
        body += f'<rect x="{cx:.1f}" y="48" width="{wd:.1f}" height="14" fill="{lang_color(name)}"/>'
        cx += wd
    body += "</g>"
    lx = 30
    for name, pct in langs:
        body += (f'<circle cx="{lx+5}" cy="95" r="5" fill="{lang_color(name)}"/>'
                 f'<text x="{lx+16}" y="100" font-size="13" fill="{TEXT}">{escape(name)} '
                 f'<tspan fill="{MUTED}">{pct:.1f}%</tspan></text>')
        lx += 170
    return wrap(w, h, body)

def heatmap_svg(weeks, total):
    cell, gap, left, top = 11, 3, 30, 52
    w = left * 2 + len(weeks) * (cell + gap)
    h = top + 7 * (cell + gap) + 18
    mx = max((c for wk in weeks for c in wk), default=1) or 1
    palette = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]
    body = (f'<text x="30" y="32" font-size="16" font-weight="600" fill="{TEXT}">'
            f'{total} contributions in the last year</text>')
    for i, wk in enumerate(weeks):
        for j, c in enumerate(wk):
            r = c / mx
            lvl = 0 if c == 0 else 1 if r <= .25 else 2 if r <= .5 else 3 if r <= .75 else 4
            body += (f'<rect x="{left + i*(cell+gap)}" y="{top + j*(cell+gap)}" width="{cell}" '
                     f'height="{cell}" rx="2" fill="{palette[lvl]}"/>')
    return wrap(w, h, body)

# ---------- README ----------
def build_readme(cfg, user, profile, stats, langs, featured, has_heatmap):
    a = cfg["OUT_DIR"].strip("/")
    login = escape(profile["login"])
    cards = ""
    for r in featured:
        desc = escape((r.get("description") or "No description yet.")[:160])
        lang = escape(r.get("language") or "")
        cards += (f'<td width="33%" valign="top"><h3><a href="{r["html_url"]}">{escape(r["name"])}</a></h3>'
                  f'<p>{desc}</p><p><sub>{lang} · ⭐ {r["stargazers_count"]}</sub></p></td>\n')
    work = f'<h2>Selected work</h2>\n<table width="100%">\n<tr>\n{cards}</tr>\n</table>\n' if cards else ""
    heat = (f'<h2>Consistency</h2>\n<p align="center"><img src="{a}/heatmap.svg" width="100%" '
            f'alt="Contribution heatmap" /></p>\n') if has_heatmap else ""
    return f"""<div align="center">

<table width="100%">
<tr>
<td width="64%" valign="middle">
<h1>{escape(profile.get("name") or profile["login"])}</h1>
<h2>{cfg["HEADLINE"]}</h2>
<p>{cfg["TAGLINE"]}</p>
<p><sub>Based in {escape(cfg["LOCATION"])}</sub></p>
<p><a href="https://github.com/{login}">GitHub</a></p>
</td>
<td width="36%" valign="middle" align="center">
<img src="{profile["avatar_url"]}" width="180" alt="avatar" />
</td>
</tr>
</table>
</div>

<h2>Role fit</h2>
<p>{escape(cfg["ROLE_FIT"])}</p>

<p align="center"><img src="{a}/stats.svg" width="100%" alt="GitHub stats" /></p>
<p align="center"><img src="{a}/stack.svg" width="100%" alt="Languages" /></p>

{work}
{heat}
<hr />
<p align="center"><sub>Auto-generated · see generate.py</sub></p>
"""

# ---------- main ----------
def main():
    cfg = load_config()
    user, token = cfg.get("GH_USERNAME"), cfg.get("GH_TOKEN")
    if not user:
        sys.exit("Set GH_USERNAME in profile.env (or as an environment variable).")

    print("Fetching profile + repos...")
    profile = api(f"https://api.github.com/users/{user}", token)
    repos = get_repos(user, token)
    own = [r for r in repos if not r.get("fork")]
    stars = sum(r["stargazers_count"] for r in own)

    print("Fetching languages...")
    totals = get_languages(repos, token)
    grand = sum(totals.values()) or 1
    langs = [(n, b * 100 / grand) for n, b in sorted(totals.items(), key=lambda x: -x[1])[:5]]

    print("Fetching contributions...")
    total_contrib, weeks = get_calendar(user, token)

    items = [(len(own), "Repositories"), (stars, "Stars"), (profile["followers"], "Followers")]
    if weeks:
        items.insert(2, (total_contrib, "Contributions"))

    wanted = [n.strip().lower() for n in cfg["FEATURED_REPOS"].split(",") if n.strip()]
    by_name = {r["name"].lower(): r for r in repos}
    featured = [by_name[n] for n in wanted if n in by_name][:3]
    for n in wanted:
        if n not in by_name:
            print(f"  featured repo '{n}' not found among your PUBLIC repos")

    readme_path = Path(cfg["README_PATH"])
    if not readme_path.is_absolute():
        readme_path = BASE / readme_path
    out_dir = readme_path.parent / cfg["OUT_DIR"]
    out_dir.mkdir(parents=True, exist_ok=True)

    (out_dir / "stats.svg").write_text(stats_svg(items), encoding="utf-8")
    if langs:
        (out_dir / "stack.svg").write_text(stack_svg(langs), encoding="utf-8")
    if weeks:
        (out_dir / "heatmap.svg").write_text(heatmap_svg(weeks, total_contrib), encoding="utf-8")
    readme_path.write_text(build_readme(cfg, user, profile, items, langs, featured, bool(weeks)),
                           encoding="utf-8")
    print(f"Done -> {readme_path}")

if __name__ == "__main__":
    main()
