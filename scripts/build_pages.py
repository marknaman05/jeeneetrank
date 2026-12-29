#!/usr/bin/env python3
"""Generate the static cutoff pages and sitemap.xml from site-data/josaa.json.

    python3 scripts/build_pages.py

Writes, at the repository root:
  cutoffs.html                     hub: every institute, every branch, every rank page
  cutoff/<institute>.html          one page per institute, every programme
  cutoff/branch/<family>.html      one branch family (CSE, ECE, ...) across institutes
  rank/<n>.html                    "what can I get at JEE Main rank n"
  sitemap.xml                      hand-written pages + everything above

Standard library only.  Rerun after the yearly site-data refresh and commit the
output; GitHub Pages serves it as is.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import shutil
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://jeeneetrank.com"
DATA = json.loads((ROOT / "site-data" / "josaa.json").read_text())
SEASON = DATA["season"]
PREV = SEASON - 1
TODAY = dt.date.today().isoformat()

INST, PROG = DATA["institutes"], DATA["programs"]
QUOTAS, CATS, GENDERS = DATA["quotas"], DATA["categories"], DATA["genders"]
GN = GENDERS.index("Gender-Neutral")
QUOTA_WORDS = {"AI": "All India", "HS": "Home state", "OS": "Other state",
               "GO": "Goa", "JK": "J&K", "LA": "Ladakh"}
QUOTA_ORDER = ["AI", "HS", "OS", "GO", "JK", "LA"]
MAIN_CATS = ["OPEN", "EWS", "OBC-NCL", "SC", "ST"]
CAT_SHORT = {"OPEN": "Open", "EWS": "EWS", "OBC-NCL": "OBC", "SC": "SC", "ST": "ST"}
TYPE_WORDS = {"IIT": "IITs", "NIT": "NITs", "IIIT": "IIITs", "GFTI": "GFTIs"}
TYPE_ORDER = ["IIT", "NIT", "IIIT", "GFTI"]

# Same families as the predictor's branch chips (predict.html, BRANCHES).
FAMILIES = [
    ("computer-science", "Computer Science & AI", "CSE, IT, AI, data science and maths & computing",
     r"computer|\bcse\b|artificial|data science|software|information tech|\bIT\b|cyber|machine learn|mathematics (and|&) computing|computational|animation"),
    ("electronics", "Electronics & Communication", "ECE, VLSI, instrumentation and communication",
     r"electronic|communication|vlsi|instrumentation|signal"),
    ("electrical", "Electrical", "electrical, power and energy engineering",
     r"el[e]?ctrical|power|energy"),
    ("mechanical", "Mechanical", "mechanical, production, aerospace and robotics",
     r"mechanical|production|industrial|manufactur|automobile|aerospace|aeronautic|aviation|robotics|mechatronic|engineering design|design engineering"),
    ("civil", "Civil & Architecture", "civil, structural, environmental and architecture",
     r"civil|\bCE\b|architecture|planning|construction|infrastructure|geotechnical|structural|environmental"),
    ("chemical", "Chemical, Bio & Materials", "chemical, metallurgy, mining, biotech and materials",
     r"chemical|polymer|petroleum|ceramic|metallurg|material|mineral|mining|food|dairy|agricultur|textile|carpet|handloom|fashion|biotech|\bbio"),
]
FAMILY_RE = [(slug, re.compile(rx, re.I)) for slug, _, _, rx in FAMILIES]


def family_of(program: str) -> str | None:
    for slug, rx in FAMILY_RE:
        if rx.search(program):
            return slug
    return None


RANKS = [1000, 2000, 3000, 5000, 7500, 10000, 12500, 15000, 20000, 25000, 30000, 35000,
         40000, 50000, 60000, 75000, 100000, 125000, 150000, 200000, 250000, 300000]

esc = lambda s: html.escape(str(s), quote=True)
num = lambda n: f"{n:,}" if n is not None else "—"


def slugify(s: str) -> str:
    s = s.lower().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def split_prog(p: str) -> tuple[str, str]:
    """'Civil Engineering (4 Years, Bachelor of Technology)' -> name, '4 yrs · B.Tech'."""
    m = re.match(r"^(.*)\s\((\d+) Years?, (.*)\)$", p)
    if not m:
        return p, ""
    deg = m.group(3)
    short = {"Bachelor of Technology": "B.Tech", "Bachelor of Architecture": "B.Arch",
             "Bachelor of Science": "B.Sc", "Bachelor and Master of Technology (Dual Degree)": "Dual degree",
             "Integrated Master of Technology": "Integrated M.Tech",
             "B.Tech. + M.Tech./MS (Dual Degree)": "Dual degree"}.get(deg, deg)
    return m.group(1), f"{m.group(2)} yrs · {short}"


# ── index the seats ─────────────────────────────────────────────────────────
# seat = [institute, program, quota, category, gender, closing, opening, prev_closing]
by_inst: dict[int, list[list]] = defaultdict(list)
for s in DATA["seats"]:
    by_inst[s[0]].append(s)

# What students actually type into Google.
ALIASES = {
    "NIT Tiruchirappalli": "NIT Trichy", "NIT Karnataka, Surathkal": "NIT Surathkal (NITK)",
    "Malaviya NIT Jaipur": "MNIT Jaipur", "Maulana Azad NIT Bhopal": "MANIT Bhopal",
    "Motilal Nehru NIT Allahabad": "MNNIT Allahabad", "Visvesvaraya NIT Nagpur": "VNIT Nagpur",
    "Sardar Vallabhbhai NIT Surat": "SVNIT Surat", "Dr. B R Ambedkar NIT Jalandhar": "NIT Jalandhar",
    "IIIT SENAPATI MANIPUR": "IIIT Senapati Manipur",
    "Atal Bihari Vajpayee IIIT & Management Gwalior": "ABV-IIITM Gwalior",
    "Pt. Dwarka Prasad Mishra IIIT Design & Manufacture Jabalpur": "IIITDM Jabalpur",
    "IIIT Design & Manufacturing, Kancheepuram": "IIITDM Kancheepuram",
    "IIIT Design & Manufacturing Kurnool, Andhra Pradesh": "IIITDM Kurnool",
}
show = lambda i: ALIASES.get(INST[i]["short"], INST[i]["short"])

slug_of: dict[int, str] = {}
used: set[str] = set()
for i, inst in enumerate(INST):
    base = slugify(show(i).split(" (")[0])
    sl, k = base, 2
    while sl in used:
        sl, k = f"{base}-{k}", k + 1
    used.add(sl)
    slug_of[i] = sl


PAPER2 = re.compile(r"Bachelor of (Architecture|Planning)\)$")


def paper2(inst_type: str, program: int) -> bool:
    """B.Arch / B.Plan outside the IITs close on JEE Main Paper 2 ranks, not the CRL."""
    return inst_type != "IIT" and bool(PAPER2.search(PROG[program]))


def open_gn(seats, quotas=None):
    """OPEN, gender-neutral rows, optionally limited to some quotas."""
    o = CATS.index("OPEN")
    return [s for s in seats if s[3] == o and s[4] == GN and (quotas is None or QUOTAS[s[2]] in quotas)]


def headline_quota(inst_type: str, seats) -> list[str]:
    """The quota a student from elsewhere competes in: AI for IITs/most IIITs, OS for NITs."""
    qs = {QUOTAS[s[2]] for s in seats}
    if "AI" in qs:
        return ["AI"]
    return ["OS"] if "OS" in qs else sorted(qs)


def rank_word(inst_type: str) -> str:
    return "JEE Advanced" if inst_type == "IIT" else "JEE Main"


# ── shared page chrome ──────────────────────────────────────────────────────
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1'
         '&family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500&display=swap">')


def page(path: str, title: str, desc: str, body: str, crumbs: list[tuple[str, str]], extra_ld: list | None = None) -> str:
    url = f"{SITE}/{path}"
    ld = [{
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [{"@type": "ListItem", "position": n + 1, "name": name, "item": f"{SITE}{href}"}
                            for n, (name, href) in enumerate(crumbs)],
    }] + (extra_ld or [])
    crumb_html = " / ".join(f'<a href="{esc(h)}">{esc(n)}</a>' for n, h in crumbs[:-1]) + f" / {esc(crumbs[-1][0])}"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{url}">
<meta name="theme-color" content="#171717">
<meta property="og:type" content="website">
<meta property="og:site_name" content="jeeneetrank">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}/og.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
{FONTS}
<link rel="stylesheet" href="/site.css">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head>
<body class="pg">
<header class="top"><div class="wrap">
  <a class="brand" href="/"><i>jn</i>jeeneetrank<span>.com</span></a>
  <nav class="links"><a href="/cutoffs.html">Cutoffs</a><a href="/cutoffs.html#ranks">By rank</a><a href="/book.html">1:1 session</a></nav>
  <a class="cta dark" href="/predict.html">Check my chances</a>
</div></header>
<main class="wrap">
<p class="crumbs">{crumb_html}</p>
{body}
</main>
<footer><div class="wrap">
  <p>Opening and closing ranks are JoSAA's published final-round figures for {SEASON}, with {PREV} for comparison. Category seats close on category ranks; IIT seats on JEE Advanced ranks; everything else on JEE Main ranks. Advisory only: confirm on the official JoSAA portal before you submit anything. Not affiliated with NTA, JoSAA or any college.</p>
  <p><a href="/">Home</a> · <a href="/predict.html">Free predictor</a> · <a href="/cutoffs.html">All cutoffs</a> · <a href="/book.html">Book a 1:1 session</a> · <a href="/privacy.html">Privacy</a> · <a href="/terms.html">Terms</a></p>
</div></footer>
</body>
</html>
"""


def predictor_box(q: str = "", crl: int | None = None, heading: str = "Will your rank get in?") -> str:
    hidden_q = f'<input type="hidden" name="q" value="{esc(q)}">' if q else ""
    return f"""<section class="box">
  <div>
    <h2>{esc(heading)}</h2>
    <p>A closing rank is one number from one year. The free predictor simulates 2,000 versions of next season's closing ranks for every seat you're eligible for, and tells you the chance yours gets in, for your category, gender and home state.</p>
    <form class="quick" action="/predict.html" method="get">{hidden_q}
      <div><label for="qc">JEE Main rank (CRL)</label><input id="qc" name="crl" type="number" min="1" required inputmode="numeric" placeholder="e.g. 18500" value="{crl or ''}"></div>
      <div><label for="qk">Category</label><select id="qk" name="cat"><option>OPEN</option><option>EWS</option><option>OBC-NCL</option><option>SC</option><option>ST</option></select></div>
      <button>See my chances →</button>
    </form>
  </div>
</section>"""


def change_cell(now: int, before: int | None) -> str:
    if not before:
        return '<td class="na">new</td>'
    pct = (now - before) / before * 100
    if abs(pct) < 1:
        return "<td>±0%</td>"
    # A lower closing rank means the seat got harder to get.
    cls = "up" if pct < 0 else "dn"
    word = "harder" if pct < 0 else "easier"
    return f'<td><span class="{cls}" title="{word} than {PREV}">{pct:+.0f}%</span></td>'


# ── institute pages ─────────────────────────────────────────────────────────
def program_grid(seats, quota: str, gender: int, kind: str = "") -> str:
    rows: dict[int, dict[str, list]] = defaultdict(dict)
    for s in seats:
        if QUOTAS[s[2]] != quota or s[4] != gender or CATS[s[3]] not in MAIN_CATS:
            continue
        rows[s[1]][CATS[s[3]]] = s
    if not rows:
        return ""
    order = sorted(rows, key=lambda p: (rows[p].get("OPEN", [0] * 8)[5] or 10**9))
    head = "".join(f"<th>{CAT_SHORT[c]}</th>" for c in MAIN_CATS)
    body = []
    for p in order:
        name, meta = split_prog(PROG[p])
        if paper2(kind, p):
            meta += " · Paper 2 (B.Arch/B.Plan) ranks"
        cells = []
        for c in MAIN_CATS:
            s = rows[p].get(c)
            cells.append(f"<td>{num(s[5])}</td>" if s else '<td class="na">—</td>')
        o = rows[p].get("OPEN")
        prev = f"<td>{num(o[7])}</td>" + change_cell(o[5], o[7]) if o else '<td class="na">—</td><td class="na">—</td>'
        body.append(f"<tr><td>{esc(name)}<small>{esc(meta)}</small></td>{''.join(cells)}{prev}</tr>")
    return (f'<div class="tbl"><table><thead><tr><th>Programme</th>{head}<th>Open {PREV}</th><th>Change</th></tr></thead>'
            f"<tbody>{''.join(body)}</tbody></table></div>")


def institute_page(i: int) -> tuple[str, str]:
    inst, seats = INST[i], by_inst[i]
    short, kind, state = show(i), inst["type"], inst["state"]
    path = f"cutoff/{slug_of[i]}.html"
    n_prog = len({s[1] for s in seats})
    quotas = [q for q in QUOTA_ORDER if any(QUOTAS[s[2]] == q for s in seats)]
    hq = headline_quota(kind, seats)
    og = sorted((s for s in open_gn(seats, hq) if not paper2(kind, s[1])), key=lambda s: s[5])
    toughest = og[0] if og else None
    easiest = og[-1] if og else None
    cs = [s for s in og if family_of(PROG[s[1]]) == "computer-science"]
    cs_best = cs[0] if cs else None
    rw = rank_word(kind)

    facts = [f'<div><dt>Type</dt><dd>{esc(kind)}<small>{esc(state)}</small></dd></div>',
             f'<div><dt>Programmes</dt><dd>{n_prog}<small>{len(seats):,} seat rows in {SEASON}</small></dd></div>']
    qlabel = QUOTA_WORDS.get(hq[0], hq[0]) if hq else ""
    if toughest:
        facts.append(f'<div><dt>Hardest to get</dt><dd>{num(toughest[5])}<small>{esc(split_prog(PROG[toughest[1]])[0])}, Open, {esc(qlabel)}</small></dd></div>')
    if easiest and easiest is not toughest:
        facts.append(f'<div><dt>Most accessible</dt><dd>{num(easiest[5])}<small>{esc(split_prog(PROG[easiest[1]])[0])}, Open, {esc(qlabel)}</small></dd></div>')

    intro_bits = [f"{esc(inst['name'])} filled {n_prog} programmes through JoSAA {SEASON}."]
    if cs_best:
        intro_bits.append(f"Its most sought-after computing seat, {esc(split_prog(PROG[cs_best[1]])[0])}, closed at {rw} rank "
                          f"<b>{num(cs_best[5])}</b> for the Open category ({esc(qlabel)} quota, gender-neutral) in the final round"
                          + (f", against {num(cs_best[7])} in {PREV}." if cs_best[7] else "."))
    if kind == "NIT":
        intro_bits.append(f"Like every NIT, half its seats are held for students who passed class XII in {esc(state)} (home-state quota), "
                          "which can close at a very different rank from the other-state seats below.")

    sections = []
    for q in quotas:
        g = program_grid(seats, q, GN, kind)
        if g:
            sections.append(f'<h2>{esc(QUOTA_WORDS.get(q, q))} quota · gender-neutral</h2>'
                            f'<p class="note">Final-round closing {rw} ranks, {SEASON}. Open seats close on the common rank list; EWS, OBC, SC and ST seats on that category\'s rank. Rows sorted hardest first.</p>{g}')
    fem = []
    for q in quotas:
        g = program_grid(seats, q, 1 - GN, kind)
        if g:
            fem.append(f"<h3>{esc(QUOTA_WORDS.get(q, q))} quota</h3>{g}")
    if fem:
        sections.append(f'<details><summary>Female-only (supernumerary) seats</summary>{"".join(fem)}</details>')

    # Related: same type in the same state first, then same type elsewhere.
    sib = [j for j, x in enumerate(INST) if j != i and x["type"] == kind]
    sib.sort(key=lambda j: (INST[j]["state"] != state, show(j).lower()))
    rel = "".join(f'<a href="/cutoff/{slug_of[j]}.html">{esc(show(j))}<small>{esc(INST[j]["state"])}</small></a>' for j in sib[:12])
    fams = "".join(f'<a href="/cutoff/branch/{slug}.html">{esc(name)}<small>all colleges</small></a>' for slug, name, _, _ in FAMILIES)

    title = f"{short} cutoff {SEASON}: JoSAA closing ranks for every branch"
    desc = (f"{short} JoSAA {SEASON} final-round opening and closing ranks for all {n_prog} programmes, by category, quota and gender, "
            f"with {PREV} for comparison. Then check your own chance free.")
    body = f"""<h1>{esc(short)} cutoff {SEASON}<br><span style="color:#737373">JoSAA closing ranks, every branch</span></h1>
<p class="lede">{' '.join(intro_bits)}</p>
<dl class="facts">{''.join(facts)}</dl>
{''.join(sections)}
{predictor_box(q=inst["short"], heading=f"Will your rank get you into {short}?")}
<h2>Other {esc(TYPE_WORDS[kind])}</h2>
<div class="linkgrid" style="margin-top:14px">{rel}</div>
<h2>Cutoffs by branch</h2>
<div class="linkgrid" style="margin-top:14px">{fams}</div>"""
    ld = [{"@context": "https://schema.org", "@type": "CollegeOrUniversity", "name": inst["name"],
           "address": {"@type": "PostalAddress", "addressRegion": state, "addressCountry": "IN"}}]
    crumbs = [("Home", "/"), ("Cutoffs", "/cutoffs.html"), (short, f"/{path}")]
    return path, page(path, title, desc, body, crumbs, ld)


# ── branch family pages ─────────────────────────────────────────────────────
def family_page(slug: str, name: str, blurb: str) -> tuple[str, str]:
    path = f"cutoff/branch/{slug}.html"
    parts, total = [], 0
    for kind in TYPE_ORDER:
        rows = []
        for i, inst in enumerate(INST):
            if inst["type"] != kind:
                continue
            seats = by_inst[i]
            for s in open_gn(seats, headline_quota(kind, seats)):
                if family_of(PROG[s[1]]) == slug and not paper2(kind, s[1]):
                    rows.append((i, s))
        if not rows:
            continue
        rows.sort(key=lambda r: r[1][5])
        total += len(rows)
        trs = []
        for n, (i, s) in enumerate(rows, 1):
            pname, meta = split_prog(PROG[s[1]])
            trs.append(f'<tr><td><a href="/cutoff/{slug_of[i]}.html">{esc(show(i))}</a><small>{esc(pname)} · {esc(meta)}</small></td>'
                       f"<td>{esc(QUOTA_WORDS.get(QUOTAS[s[2]], QUOTAS[s[2]]))}</td><td>{num(s[5])}</td><td>{num(s[7])}</td>{change_cell(s[5], s[7])}</tr>")
        rw = rank_word(kind)
        parts.append(f'<h2 id="{kind.lower()}">{esc(name)} at {esc(TYPE_WORDS[kind])}</h2>'
                     f'<p class="note">Open category, gender-neutral, {rw} ranks. {"Other-state quota for NITs; home-state seats close later — see each college." if kind == "NIT" else ""}</p>'
                     f'<div class="tbl"><table><thead><tr><th>College &amp; programme</th><th>Quota</th><th>Closing {SEASON}</th><th>Closing {PREV}</th><th>Change</th></tr></thead><tbody>{"".join(trs)}</tbody></table></div>')
    jump = " · ".join(f'<a href="#{k.lower()}">{TYPE_WORDS[k]}</a>' for k in TYPE_ORDER if f'id="{k.lower()}"' in "".join(parts))
    title = f"{name} cutoff {SEASON}: closing ranks at every IIT, NIT, IIIT and GFTI"
    desc = (f"JoSAA {SEASON} final-round Open closing ranks for {blurb} at every IIT, NIT, IIIT and GFTI, "
            f"sorted hardest first, with {PREV} for comparison.")
    body = f"""<h1>{esc(name)} cutoffs, JoSAA {SEASON}</h1>
<p class="lede">Every {esc(blurb)} programme in JoSAA {SEASON}, {total} in all, ranked by its final-round Open closing rank. Jump to {jump}.</p>
{''.join(parts)}
{predictor_box()}"""
    crumbs = [("Home", "/"), ("Cutoffs", "/cutoffs.html"), (name, f"/{path}")]
    return path, page(path, title, desc, body, crumbs)


# ── rank pages ──────────────────────────────────────────────────────────────
def rank_page(r: int) -> tuple[str, str]:
    path = f"rank/{r}.html"
    rows = []
    for i, inst in enumerate(INST):
        if inst["type"] == "IIT":
            continue  # IITs go on JEE Advanced ranks
        seats = by_inst[i]
        for s in open_gn(seats, headline_quota(inst["type"], seats)):
            if s[5] >= r and not paper2(inst["type"], s[1]):
                rows.append((i, s))
    rows.sort(key=lambda x: x[1][5])
    near = [x for x in rows if x[1][5] < r * 1.15]
    clear = [x for x in rows if x[1][5] >= r * 1.15]

    def table(items, limit):
        trs = []
        for i, s in items[:limit]:
            pname, meta = split_prog(PROG[s[1]])
            trs.append(f'<tr><td><a href="/cutoff/{slug_of[i]}.html">{esc(show(i))}</a><small>{esc(pname)} · {esc(meta)}</small></td>'
                       f"<td>{esc(INST[i]['type'])}</td><td>{esc(QUOTA_WORDS.get(QUOTAS[s[2]], QUOTAS[s[2]]))}</td><td>{num(s[5])}</td><td>{num(s[7])}</td></tr>")
        return (f'<div class="tbl"><table><thead><tr><th>College &amp; programme</th><th>Type</th><th>Quota</th><th>Closed {SEASON}</th><th>Closed {PREV}</th></tr></thead>'
                f'<tbody>{"".join(trs)}</tbody></table></div>')

    n_nit = len({i for i, _ in rows if INST[i]["type"] == "NIT"})
    cs = [x for x in rows if family_of(PROG[x[1][1]]) == "computer-science"]
    lede = (f"In JoSAA {SEASON}, {len(rows):,} Open, gender-neutral seats at NITs, IIITs and GFTIs (other-state or all-India quota) closed at "
            f"JEE Main rank {num(r)} or later, so a rank of {num(r)} would have been inside their final-round cutoff. "
            f"That spans {n_nit} NIT{'s' if n_nit != 1 else ''} and {len(cs)} computing-family programmes.")
    sec = []
    if near:
        sec.append(f'<h2>Borderline: closed within 15% of {num(r)}</h2><p class="note">These are the seats where a small shift in next year\'s cutoff decides it. Sorted hardest first.</p>{table(near, 60)}')
    if clear:
        sec.append(f'<h2>Comfortably inside last year\'s cutoff</h2><p class="note">The {min(80, len(clear))} hardest of {len(clear):,} seats that closed well after {num(r)}.</p>{table(clear, 80)}')
    if not rows:
        sec.append('<p class="lede">No Open, other-state seat closed this late in the final round. Category, home-state, female-only seats and later CSAB rounds can still be open: the predictor checks all of them.</p>')
    i_r = RANKS.index(r)
    nb = [x for x in (RANKS[i_r - 1] if i_r else None, RANKS[i_r + 1] if i_r + 1 < len(RANKS) else None) if x]
    nav = " · ".join(f'<a href="/rank/{x}.html">rank {num(x)}</a>' for x in nb)
    title = f"Colleges for JEE Main rank {num(r)}: NITs, IIITs and GFTIs (JoSAA {SEASON})"
    desc = (f"Which NIT, IIIT and GFTI seats closed after JEE Main rank {num(r)} in JoSAA {SEASON}? {len(rows):,} options, "
            f"borderline ones first, with {PREV} cutoffs. Then simulate your own chances free.")
    body = f"""<h1>JEE Main rank {num(r)}:<br><span style="color:#737373">which colleges can you get?</span></h1>
<p class="lede">{lede}</p>
<p class="note">This page uses the Open category, gender-neutral seats and the quota a student from another state competes in. Your home state's NIT, a category rank, or a female-only seat usually adds options; the predictor counts all of them. Nearby: {nav}.</p>
{''.join(sec)}
{predictor_box(crl=r, heading=f"Your exact chances at rank {num(r)}")}"""
    crumbs = [("Home", "/"), ("Cutoffs", "/cutoffs.html"), (f"Rank {num(r)}", f"/{path}")]
    return path, page(path, title, desc, body, crumbs)


# ── hub ─────────────────────────────────────────────────────────────────────
def hub() -> tuple[str, str]:
    path = "cutoffs.html"
    blocks = []
    for kind in TYPE_ORDER:
        idx = sorted((i for i, x in enumerate(INST) if x["type"] == kind), key=lambda i: show(i).lower())
        links = []
        for i in idx:
            og = sorted((s for s in open_gn(by_inst[i], headline_quota(kind, by_inst[i])) if not paper2(kind, s[1])), key=lambda s: s[5])
            tag = f"from {num(og[0][5])}" if og else ""
            links.append(f'<a href="/cutoff/{slug_of[i]}.html">{esc(show(i))}<small>{tag}</small></a>')
        blocks.append(f'<h2 id="{kind.lower()}">{TYPE_WORDS[kind]} <span class="tag">{len(idx)}</span></h2>'
                      f'<p class="note">"from" is the hardest Open, gender-neutral closing {rank_word(kind)} rank at that college in {SEASON}.</p>'
                      f'<div class="linkgrid" style="margin-top:12px">{"".join(links)}</div>')
    fams = "".join(f'<a href="/cutoff/branch/{s}.html">{esc(n)}<small>every college</small></a>' for s, n, _, _ in FAMILIES)
    ranks = "".join(f'<a href="/rank/{r}.html">Rank {num(r)}<small>JEE Main</small></a>' for r in RANKS)
    title = f"JoSAA cutoffs {SEASON}: closing ranks for all {len(INST)} IITs, NITs, IIITs and GFTIs"
    desc = (f"Final-round JoSAA {SEASON} opening and closing ranks for every IIT, NIT, IIIT and GFTI, by branch, category and quota, "
            f"plus what you can get at each JEE Main rank.")
    body = f"""<h1>JoSAA {SEASON} cutoffs</h1>
<p class="lede">Final-round opening and closing ranks for all {len(INST)} institutes and {len(DATA['seats']):,} seat rows in JoSAA {SEASON}, straight from the official OR-CR tables, with {PREV} alongside. Pick a college, a branch, or your rank.</p>
<h2>By branch</h2><div class="linkgrid" style="margin-top:12px">{fams}</div>
<h2 id="ranks">By JEE Main rank</h2><div class="linkgrid" style="margin-top:12px">{ranks}</div>
{''.join(blocks)}
{predictor_box()}"""
    crumbs = [("Home", "/"), ("Cutoffs", "/cutoffs.html")]
    return path, page(path, title, desc, body, crumbs)


def main() -> None:
    for d in ("cutoff", "rank"):
        target = ROOT / d
        if target.is_dir():
            shutil.rmtree(target)
    pages = [hub()]
    pages += [institute_page(i) for i in range(len(INST)) if by_inst[i]]
    pages += [family_page(s, n, b) for s, n, b, _ in FAMILIES]
    pages += [rank_page(r) for r in RANKS]
    for path, text in pages:
        out = ROOT / path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text)

    hand = [("", "1.0", "weekly"), ("predict.html", "0.9", "weekly"), ("cutoffs.html", "0.9", "monthly"),
            ("book.html", "0.7", "monthly"), ("privacy.html", "0.2", "yearly"), ("terms.html", "0.2", "yearly")]
    urls = [(p, pr, cf) for p, pr, cf in hand]
    urls += [(p, "0.6", "monthly") for p, _ in pages if p != "cutoffs.html"]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for p, pr, cf in urls:
        sm.append(f"  <url><loc>{SITE}/{p}</loc><lastmod>{TODAY}</lastmod><changefreq>{cf}</changefreq><priority>{pr}</priority></url>")
    sm.append("</urlset>\n")
    (ROOT / "sitemap.xml").write_text("\n".join(sm))
    print(f"wrote {len(pages)} pages and sitemap.xml ({len(urls)} urls)")


if __name__ == "__main__":
    main()
