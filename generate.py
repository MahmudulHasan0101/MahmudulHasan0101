#!/usr/bin/env python3
"""Terminal-style GitHub profile generator -> README.md + animated SVGs.
Needs Python 3.8+. Optional: pip install pillow (for the ASCII avatar)."""
import hashlib, io, json, os, sys, textwrap, urllib.request
from html import escape
from pathlib import Path

BASE = Path(__file__).resolve().parent
UA = "profile-readme-generator"
NB = "\u00a0"

KEYS = ["GH_USERNAME", "GH_TOKEN", "DISPLAY_NAME", "ROLE", "ROLE_FIT", "LOCATION",
        "ABOUT", "ABOUT_TAG", "FEATURED_REPOS", "README_PATH", "OUT_DIR"]
DEFAULTS = {
    "DISPLAY_NAME": "", "ROLE": "Software developer", "ROLE_FIT": "", "LOCATION": "Earth",
    "ABOUT": "Building in public", "ABOUT_TAG": "open to collaboration",
    "FEATURED_REPOS": "", "README_PATH": "README.md", "OUT_DIR": "assets",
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
    req.add_header("User-Agent", UA)
    if token:
        req.add_header("Authorization", "Bearer " + token)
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
            print("  language fetch failed for", r["name"], e)
    return totals

CAL_QUERY = """query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{
totalContributions weeks{contributionDays{contributionCount}}}}}}"""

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
        print("  calendar fetch failed:", e)
        return 0, []

# ---------- ASCII avatar ----------
ASCII_COLS, ASCII_ROWS = 70, 34

def ascii_art(avatar_url):
    try:
        from PIL import Image, ImageOps
    except ImportError:
        print("  Pillow not installed -> no ASCII avatar (pip install pillow)")
        return None
    try:
        sep = "&" if "?" in avatar_url else "?"
        req = urllib.request.Request(avatar_url + sep + "s=240", headers={"User-Agent": UA})
        img = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=30).read())).convert("L")
        img = ImageOps.autocontrast(img).resize((ASCII_COLS, ASCII_ROWS))
        ramp = " .:-=+*#%@"
        return ["".join(ramp[img.getpixel((x, y)) * (len(ramp) - 1) // 255] for x in range(ASCII_COLS))
                for y in range(ASCII_ROWS)]
    except Exception as e:
        print("  ascii avatar failed:", e)
        return None

# ---------- SVG helpers ----------
SANS = "Segoe UI, Helvetica, Arial, sans-serif"
MONO = "SFMono-Regular, Consolas, 'Liberation Mono', Menlo, monospace"
LANG_COLORS = {"C++": "#f34b7d", "TypeScript": "#3178c6", "JavaScript": "#f1e05a", "HTML": "#e34c26",
               "Python": "#3572A5", "C": "#7a7a7a", "CSS": "#8b5cf6", "GLSL": "#5686a5",
               "CMake": "#DA3434", "Shell": "#89e051", "Java": "#b07219", "Kotlin": "#A97BFF",
               "Dart": "#00B4AB", "Batchfile": "#C1F12E", "Rust": "#dea584", "Go": "#00ADD8"}
FALLBACK = ["#8957e5", "#d29922", "#3fb950", "#db61a2", "#79c0ff"]

def lang_color(n):
    return LANG_COLORS.get(n) or FALLBACK[sum(map(ord, n)) % len(FALLBACK)]

def fit(s, n):
    s = str(s)
    return s if len(s) <= n else s[:n - 1] + "…"

CSS = """
@keyframes blink{50%{opacity:0}}
@keyframes pulse{50%{opacity:.3}}
@keyframes fade{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}
@keyframes scan{from{transform:translateY(0)}to{transform:translateY(340px)}}
@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}
.cur{animation:blink 1s steps(1) infinite}
.live{animation:pulse 1.6s ease-in-out infinite}
.in{opacity:0;animation:fade .6s ease forwards}
.bar{transform-box:fill-box;transform-origin:left center;animation:grow 1.2s ease-out both}
.scan{animation:scan 4s linear infinite}
"""

def frame(w, h, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{SANS}">
<defs>
<style>{CSS}</style>
<linearGradient id="bd" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#22d3ee" stop-opacity=".7"/><stop offset=".5" stop-color="#6366f1" stop-opacity=".5"/><stop offset="1" stop-color="#10b981" stop-opacity=".6"/></linearGradient>
<radialGradient id="g1" cx=".15" cy=".1" r=".6"><stop offset="0" stop-color="#3b82f6" stop-opacity=".35"/><stop offset="1" stop-color="#3b82f6" stop-opacity="0"/></radialGradient>
<radialGradient id="g2" cx=".9" cy=".9" r=".6"><stop offset="0" stop-color="#10b981" stop-opacity=".22"/><stop offset="1" stop-color="#10b981" stop-opacity="0"/></radialGradient>
<linearGradient id="txt" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#7dd3fc"/><stop offset="1" stop-color="#34d399"/></linearGradient>
<clipPath id="cl"><rect width="{w}" height="{h}" rx="16"/></clipPath>
</defs>
<rect width="{w}" height="{h}" rx="16" fill="#080c18"/>
<g clip-path="url(#cl)"><rect width="{w}" height="{h}" fill="url(#g1)"/><rect width="{w}" height="{h}" fill="url(#g2)"/></g>
<rect x=".75" y=".75" width="{w-1.5}" height="{h-1.5}" rx="16" fill="none" stroke="url(#bd)" stroke-width="1.5"/>
{body}</svg>"""

# ---------- SVG sections ----------
def terminal_svg(d, art):
    w, h = 900, 440
    b = ('<circle cx="30" cy="26" r="6" fill="#ff5f56"/><circle cx="50" cy="26" r="6" fill="#ffbd2e"/>'
         '<circle cx="70" cy="26" r="6" fill="#27c93f"/>')
    b += (f'<text x="450" y="30" text-anchor="middle" font-family="{MONO}" font-size="12" fill="#64748b">'
          f'{escape(d["login"].lower())}@devos ~ % ./profile.sh --live</text>')
    b += (f'<circle class="live" cx="838" cy="26" r="4" fill="#22d3ee"/>'
          f'<text x="848" y="30" font-family="{MONO}" font-size="11" fill="#94a3b8">LIVE</text>')
    b += ('<rect x="24" y="52" width="380" height="360" rx="12" fill="#0a1226" stroke="#1e3a4a"/>'
          '<rect x="424" y="52" width="452" height="360" rx="12" fill="#0a1226" stroke="#1e3a4a"/>')
    b += (f'<text x="40" y="74" font-family="{MONO}" font-size="10" letter-spacing="2" fill="#38bdf8">VISUAL.MAP</text>'
          f'<text x="440" y="74" font-family="{MONO}" font-size="10" letter-spacing="2" fill="#38bdf8">SYSTEM.INFO</text>')
    if art:
        for i, line in enumerate(art):
            if not line.strip():
                continue
            txt = escape(line.replace(" ", NB))
            b += (f'<text x="56.5" y="{100 + i * 8.6:.1f}" font-family="{MONO}" font-size="7.4" fill="#38bdf8" '
                  f'textLength="315" lengthAdjust="spacingAndGlyphs">{txt}</text>')
    else:
        b += f'<text x="214" y="236" text-anchor="middle" font-family="{MONO}" font-size="12" fill="#475569">[ avatar ]</text>'
    b += ('<clipPath id="pn"><rect x="24" y="52" width="380" height="360" rx="12"/></clipPath>'
          '<g clip-path="url(#pn)"><rect class="scan" x="24" y="56" width="380" height="2" fill="#22d3ee" opacity=".4"/></g>')

    def label(y, t):
        return f'<text x="444" y="{y}" font-family="{MONO}" font-size="11" letter-spacing="1.5" fill="#10b981">{t}</text>'

    def row(y, k, v, delay, size=14, mx=38):
        return (f'<g class="in" style="animation-delay:{delay:.1f}s">'
                f'<text x="444" y="{y}" font-family="{MONO}" font-size="12" fill="#06b6d4">{k}</text>'
                f'<text x="530" y="{y}" font-family="{MONO}" font-size="{size}" fill="#e2e8f0">{escape(fit(v, mx))}</text></g>')

    b += label(104, "IDENTITY")
    b += row(138, "Name", d["name"], .2) + row(168, "Role", d["role"], .4)
    b += row(198, "Location", d["location"], .6) + row(228, "Stack", d["stack"], .8, 12, 46)
    b += label(272, "PUBLIC SIGNAL")
    b += row(302, "Repos", d["repos"], 1.0) + row(328, "Stars", d["stars"], 1.2)
    b += row(354, "Activity", d["activity"], 1.4) + row(388, "GitHub", "@" + d["login"], 1.6)
    b += (f'<text x="28" y="432" font-family="{MONO}" font-size="12" fill="#10b981">$</text>'
          '<rect class="cur" x="42" y="421" width="8" height="14" fill="#22d3ee"/>')
    return frame(w, h, b)

def about_svg(text, tag, focus):
    b = (f'<text x="48" y="52" font-family="{MONO}" font-size="12" letter-spacing="3" fill="#94a3b8">ABOUT</text>'
         f'<text x="48" y="100" font-size="38" font-weight="800" fill="#f1f5f9">{escape(fit(text, 38))}</text>'
         f'<text x="48" y="132" font-size="14" fill="#94a3b8">{escape(fit(focus, 105))}</text>'
         f'<text x="48" y="166" font-family="{MONO}" font-size="14" font-weight="700" fill="#60a5fa">&gt; {escape(tag)}</text>')
    return frame(900, 190, b)

def stats_svg(items):
    w, h = 900, 130
    cw, b = w / len(items), ""
    for i, (val, label) in enumerate(items):
        cx = cw * i + cw / 2
        b += (f'<g class="in" style="animation-delay:{i * .15:.2f}s">'
              f'<text x="{cx}" y="68" text-anchor="middle" font-size="38" font-weight="800" fill="url(#txt)">{escape(str(val))}</text>'
              f'<text x="{cx}" y="96" text-anchor="middle" font-family="{MONO}" font-size="12" letter-spacing="1" fill="#94a3b8">{escape(label.upper())}</text></g>')
        if i:
            b += f'<line x1="{cw * i}" y1="34" x2="{cw * i}" y2="96" stroke="#1e293b"/>'
    return frame(w, h, b)

def stack_svg(langs):
    h = 110 + len(langs) * 34 + 14
    mx = max(p for _, p in langs) or 1
    b = ('<text x="48" y="56" font-size="30" font-weight="800" fill="#f1f5f9">Language Stack</text>'
         '<text x="48" y="80" font-size="13" fill="#94a3b8">Repository-weighted technologies</text>'
         f'<text x="852" y="56" text-anchor="end" font-family="{MONO}" font-size="13" font-weight="700" fill="#60a5fa">&gt; stack.scan</text>')
    for i, (name, pct) in enumerate(langs):
        y = 110 + i * 34
        b += (f'<text x="48" y="{y + 11}" font-size="14" fill="#e2e8f0">{escape(name)}</text>'
              f'<rect x="180" y="{y}" width="560" height="12" rx="6" fill="#111a2e"/>'
              f'<rect class="bar" x="180" y="{y}" width="{560 * pct / mx:.1f}" height="12" rx="6" fill="{lang_color(name)}" '
              f'style="animation-delay:{i * .15:.2f}s"/>'
              f'<text x="852" y="{y + 11}" text-anchor="end" font-family="{MONO}" font-size="13" fill="#94a3b8">{pct:.1f}%</text>')
    return frame(900, h, b)

def projects_svg(repos):
    n, w = len(repos), 900
    gap = 16
    cw = (w - 96 - gap * (n - 1)) / n
    b = '<text x="48" y="52" font-size="24" font-weight="800" fill="#f1f5f9">Selected Work</text>'
    for i, r in enumerate(repos):
        x = 48 + i * (cw + gap)
        b += (f'<rect x="{x:.1f}" y="76" width="{cw:.1f}" height="150" rx="12" fill="#0b1224" stroke="#1e293b"/>'
              f'<text x="{x + 18:.1f}" y="108" font-size="17" font-weight="700" fill="#7dd3fc">{escape(fit(r["name"], 24))}</text>')
        desc = r.get("description") or "No description yet."
        for j, line in enumerate(textwrap.wrap(desc, 30)[:3]):
            b += f'<text x="{x + 18:.1f}" y="{134 + j * 18}" font-size="12.5" fill="#94a3b8">{escape(line)}</text>'
        b += (f'<text x="{x + 18:.1f}" y="212" font-family="{MONO}" font-size="12" fill="#64748b">'
              f'{escape(r.get("language") or "-")}  ★ {r["stargazers_count"]}</text>')
    return frame(w, 256, b)

def heatmap_svg(weeks, total):
    cell, gap = 12, 3
    w, top = 900, 56
    left = max(30, (w - len(weeks) * (cell + gap)) / 2)
    h = top + 7 * (cell + gap) + 22
    mx = max((c for wk in weeks for c in wk), default=1) or 1
    pal = ["#111a2e", "#0e7490", "#0891b2", "#22d3ee", "#a5f3fc"]
    b = f'<text x="{left}" y="34" font-size="16" font-weight="700" fill="#f1f5f9">{total} contributions in the last year</text>'
    for i, wk in enumerate(weeks):
        for j, c in enumerate(wk):
            r = c / mx
            lvl = 0 if c == 0 else 1 if r <= .25 else 2 if r <= .5 else 3 if r <= .75 else 4
            b += (f'<rect x="{left + i * (cell + gap):.1f}" y="{top + j * (cell + gap)}" width="{cell}" height="{cell}" '
                  f'rx="3" fill="{pal[lvl]}"/>')
    return frame(w, h, b)

# ---------- README ----------
def build_readme(cfg, profile, featured, has_stack, has_heat, out):
    a = cfg["OUT_DIR"].strip("/")
    login = escape(profile["login"])
    name = escape(cfg["DISPLAY_NAME"] or profile.get("name") or profile["login"])

    def img(f, alt):
        v = hashlib.md5((out / f).read_bytes()).hexdigest()[:8]
        return f'<p align="center"><img src="{a}/{f}?v={v}" width="100%" alt="{escape(alt)}" /></p>\n'

    out_html = '<div align="center">\n\n'
    out_html += img("terminal.svg", f"{name} - {cfg['ROLE']}")
    out_html += img("about.svg", cfg["ABOUT"])
    out_html += img("stats.svg", "GitHub stats")
    if has_stack:
        out_html += img("stack.svg", "Language stack")
    if featured:
        out_html += img("projects.svg", "Selected work")
        out_html += "<p>" + " · ".join(f'<a href="{r["html_url"]}">{escape(r["name"])}</a>' for r in featured) + "</p>\n"
    if has_heat:
        out_html += img("heatmap.svg", "Contribution heatmap")
    out_html += f'<p><a href="https://github.com/{login}">github.com/{login}</a></p>\n\n</div>\n'
    return out_html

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

    print("Building ASCII avatar...")
    art = ascii_art(profile["avatar_url"])

    wanted = [n.strip().lower() for n in cfg["FEATURED_REPOS"].split(",") if n.strip()]
    by_name = {r["name"].lower(): r for r in repos}
    featured = [by_name[n] for n in wanted if n in by_name][:3]
    for n in wanted:
        if n not in by_name:
            print(f"  featured repo '{n}' not found among your PUBLIC repos")

    d = {"login": profile["login"], "name": cfg["DISPLAY_NAME"] or profile.get("name") or profile["login"],
         "role": cfg["ROLE"], "location": cfg["LOCATION"], "stack": ", ".join(n for n, _ in langs) or "-",
         "repos": len(own), "stars": stars, "activity": str(total_contrib) if weeks else "n/a"}

    items = [(len(own), "Repositories"), (stars, "Stars"), (profile["followers"], "Followers")]
    if weeks:
        items.insert(2, (total_contrib, "Contributions"))

    readme_path = Path(cfg["README_PATH"])
    if not readme_path.is_absolute():
        readme_path = BASE / readme_path
    out = readme_path.parent / cfg["OUT_DIR"]
    out.mkdir(parents=True, exist_ok=True)

    def save(name, text):
        (out / name).write_text(text, encoding="utf-8")

    save("terminal.svg", terminal_svg(d, art))
    save("about.svg", about_svg(cfg["ABOUT"], cfg["ABOUT_TAG"], cfg["ROLE_FIT"]))
    save("stats.svg", stats_svg(items))
    if langs:
        save("stack.svg", stack_svg(langs))
    if featured:
        save("projects.svg", projects_svg(featured))
    if weeks:
        save("heatmap.svg", heatmap_svg(weeks, total_contrib))
    readme_path.write_text(build_readme(cfg, profile, featured, bool(langs), bool(weeks), out), encoding="utf-8")
    print("Done ->", readme_path)

if __name__ == "__main__":
    main()
