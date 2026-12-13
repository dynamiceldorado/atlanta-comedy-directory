#!/usr/bin/env python3
"""Pre-render the Atlanta Comedy Directory so search engines and AI tools can read it.

Run after any change to the dir-data JSON in index.html:
    python3 build.py

It is idempotent. It rewrites three things in index.html, between marker comments:
  1. SEO tags in <head>: title, description, canonical, Open Graph and a JSON-LD ItemList.
  2. A static copy of every listing inside <div id="dir-root">. The page script
     replaces it with the interactive version on load, so visitors see no change.
  3. robots.txt, sitemap.xml and llms.txt (markdown copy for AI tools) next to index.html.
"""
import html, json, re, pathlib, datetime, hashlib

ROOT = pathlib.Path(__file__).parent
PAGE = ROOT / "index.html"
SITE = "https://directory.dynamiceldorado.com/"
FORM = "https://docs.google.com/forms/d/e/1FAIpQLSdmeltLBWwirmeO_R6KCv9PdUNMEizfonqVJX2pDmcGjky0cQ/viewform"
GUIDE = "https://guide.dynamiceldorado.com/"

GENRES = {"clown": ("Clown", "--clown"), "burlesque": ("Burlesque", "--burlesque"),
          "standup": ("Stand-up", "--standup"), "improv": ("Improv", "--improv"),
          "sketch": ("Sketch", "--sketch"), "variety": ("Variety & theater", "--other")}
# Section titles and order come from sections.json (edited from the Comedy Database sheet).
# DEFAULT_TYPES is the fallback if that file is missing.
DEFAULT_TYPES = [("venue", "Theaters & clubs"), ("show", "Shows & troupes"), ("openmic", "Open mics & jams"),
                 ("classes", "Classes & schools"), ("podcast", "Podcasts"), ("festival", "Festivals"),
                 ("performer", "Performers"), ("resource", "Calendars & resources")]


# Oct 21 2026: sections are listed A to Z on the page, whatever order the sheet gives.
# Set to False to go back to the order in sections.json (Shows first, Venues last).
ALPHABETICAL_SECTIONS = False


def load_sections():
    path = ROOT / "sections.json"
    if path.exists():
        rows = json.loads(path.read_text(encoding="utf-8"))
    else:
        rows = [{"key": k, "order": n, "title": t, "active": True} for n, (k, t) in enumerate(DEFAULT_TYPES, 1)]
    secs = [{"key": r["key"], "title": r["title"]}
            for r in sorted(rows, key=lambda r: r["order"]) if r.get("active", True)]
    if ALPHABETICAL_SECTIONS:
        secs.sort(key=lambda s: s["title"].lower())
    return secs
DESC = ("Atlanta's comedy scene in one place: theaters and clubs, improv troupes, open mics, "
        "comedy classes, podcasts and festivals, inside and outside the Perimeter.")

e = lambda s: html.escape(s or "", quote=True)


def ig_href(v):
    return v if v.startswith("http") else "https://www.instagram.com/" + v.lstrip("@")


def card(it):
    name = e(it["name"])
    title = f'<a href="{e(it["url"])}" target="_blank" rel="noopener">{name}</a>' if it.get("url") else name
    g0 = (it.get("genres") or [None])[0]
    out = [f'<article class="card{" g-" + g0 if g0 else ""}{" has-img" if it.get("img") else ""}">']
    if it.get("img"):
        out.append(f'<img class="thumb" src="{e(it["img"])}" alt="{e(it.get("alt", ""))}" width="100" height="100" loading="lazy">')
    out.append(f'<h3>{title}</h3>')
    # Genre/area line comes right under the name, matching the interactive card
    tags = []
    if it.get("area"):
        full = "Outside the Perimeter (I-285)" if it["area"] == "OTP" else "Inside the Perimeter (I-285)"
        tags.append(f'<abbr class="area{" otp" if it["area"] == "OTP" else ""}" title="{full}">{e(it["area"])}</abbr>')
    for g in it.get("genres") or []:
        label, var = GENRES.get(g, (g, "--other"))
        tags.append(f'<span class="tag"><span class="sq" aria-hidden="true" style="background:var({var})"></span>{e(label)}</span>')
    if tags:
        out.append(f'<div class="tags">{"".join(tags)}</div>')
    if it.get("where"):
        out.append(f'<div class="where">{e(it["where"])}</div>')
    if it.get("details"):
        out.append(f'<div class="where">{e(it["details"])}</div>')
    if it.get("links"):
        a = " · ".join(f'<a href="{e(l["href"])}" target="_blank" rel="noopener">{e(l["label"])}</a>' for l in it["links"])
        out.append(f'<div class="where">{a}</div>')
    if it.get("ig"):
        v = it["ig"]
        label = "Instagram" if v.startswith("http") else "@" + v.lstrip("@")
        out.append(f'<div class="where"><a href="{e(ig_href(v))}" target="_blank" rel="noopener">{e(label)}</a></div>')
    if it.get("note"):
        # Full text in the static copy (for search engines); the page script clamps it to 2 lines
        out.append(f'<p class="note">{e(it["note"])}</p>')
    out.append('</article>')
    return "".join(out)


NAV = ('<nav class="topnav" aria-label="Dynamic El Dorado sites"><div class="wrap">'
       '<a class="home" href="https://dynamiceldorado.com/" aria-label="Dynamic El Dorado"><img src="logo.png" alt="Dynamic El Dorado" width="107" height="34"></a>'
       '<span class="presents">presents:</span>'
       f'<a href="{GUIDE}">Live Comedy (cheap!)</a>'
       f'<a href="{FORM}" target="_blank" rel="noopener">Submit your info!</a></div></nav>')
FOOTNAV = ('<ul class="footnav">'
           '<li><a href="https://dynamiceldorado.com/">Dynamic El Dorado</a></li>'
           '<li><a href="https://directory.dynamiceldorado.com/">Directory</a></li>'
           f'<li><a href="{GUIDE}">Live Comedy Guide</a></li>'
           '<li><a href="https://www.instagram.com/dynamiceldorado/">Instagram</a></li></ul>')


def prerender(data):
    items = data["items"]
    parts = [NAV + '<header class="mast"><div class="wrap">'
             '<h1>Atlanta Comedy <span>Directory</span></h1>'
             "<p class=\"lede\">A directory of Atlanta comedy: venues, troupes, performers, podcasts, classes, open mics, and festivals. Curated by Dynamic El Dorado.</p>"
             f'<div class="mast-meta"><span>{len(items)} listings</span><span>Last updated {e(data.get("updated") or "—")}</span></div>'
             '</div></header><main><div class="wrap"><div id="results">']
    for sec in data["sections"]:
        key, label = sec["key"], sec["title"]
        group = sorted((i for i in items if i.get("type") == key),
                       key=lambda i: ((i.get("next") is None), i.get("next") or "", i["name"].lower()) if key == "show" else i["name"].lower())
        if not group:
            continue
        parts.append(f'<details class="group" data-key="{e(key)}"><summary><h2>{e(label)} <small>{len(group)}</small></h2></summary><div class="grid">')
        parts.extend(card(i) for i in group)
        parts.append("</div></details>")
    parts.append('</div><section class="suggest"><h2>Suggest a listing</h2>'
                 '<p>Run a show, a mic, a troupe, a class or a podcast? Performing in Atlanta and want to be listed? '
                 f'<a href="{FORM}">Got a thing we should add here? Let us know about it!</a></p></section>'
                 '</div></main><footer><div class="wrap">' + FOOTNAV + '<p>Listings are checked against public sources and updated regularly. '
                 'Details change: confirm dates and prices with the venue before you go.</p>'
                 f'<p>What\'s on this weekend? See the <a href="{GUIDE}">Live Comedy Guide</a>.</p></div></footer>')
    return "".join(parts)


SCHEMA_TYPES = {"venue": "PerformingArtsTheater", "classes": "EducationalOrganization",
                "show": "Organization", "festival": "Organization", "podcast": "PodcastSeries"}
OG_IMAGE = SITE + "og.png"


def seo_head(data):
    publisher = {"@type": "Organization", "@id": "https://dynamiceldorado.com/#org", "name": "Dynamic El Dorado",
                 "url": "https://dynamiceldorado.com/", "logo": SITE + "logo.png",
                 "sameAs": ["https://www.instagram.com/dynamiceldorado/"]}
    itemlist = {"@type": "ItemList", "@id": SITE + "#list", "name": "Atlanta Comedy Directory",
                "numberOfItems": len(data["items"]), "itemListElement": []}
    for n, it in enumerate(sorted(data["items"], key=lambda i: i["name"].lower()), 1):
        thing = {"@type": SCHEMA_TYPES.get(it.get("type"), "Thing"), "name": it["name"]}
        if it.get("url"):
            thing["url"] = it["url"]
        if it.get("note"):
            thing["description"] = it["note"]
        itemlist["itemListElement"].append({"@type": "ListItem", "position": n, "item": thing})
    ld = {"@context": "https://schema.org", "@graph": [
        publisher,
        {"@type": "WebSite", "@id": SITE + "#site", "url": SITE, "name": "Atlanta Comedy Directory",
         "inLanguage": "en-US", "publisher": {"@id": publisher["@id"]}},
        {"@type": "CollectionPage", "@id": SITE + "#page", "url": SITE, "name": "Atlanta Comedy Directory",
         "description": DESC, "inLanguage": "en-US", "dateModified": data.get("updated"),
         "isPartOf": {"@id": SITE + "#site"}, "publisher": {"@id": publisher["@id"]},
         "about": {"@type": "Place", "name": "Atlanta, Georgia"}, "mainEntity": {"@id": SITE + "#list"}},
        itemlist]}
    ld_json = json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c")
    return ("<!--seo:start-->"
            "<title>Atlanta Comedy Directory: Theaters, Open Mics, Classes &amp; Troupes</title>"
            f'<meta name="description" content="{e(DESC)}">'
            f'<link rel="canonical" href="{SITE}">'
            '<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1">'
            '<meta property="og:type" content="website">'
            '<meta property="og:locale" content="en_US">'
            '<meta property="og:title" content="Atlanta Comedy Directory">'
            f'<meta property="og:description" content="{e(DESC)}">'
            f'<meta property="og:url" content="{SITE}">'
            '<meta property="og:site_name" content="Dynamic El Dorado">'
            f'<meta property="og:image" content="{OG_IMAGE}">'
            '<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
            '<meta property="og:image:alt" content="Atlanta Comedy Directory, by Dynamic El Dorado">'
            '<meta name="twitter:card" content="summary_large_image">'
            f'<meta name="twitter:image" content="{OG_IMAGE}">'
            f'<link rel="alternate" type="text/markdown" href="{SITE}llms.txt" title="llms.txt">'
            f'<script type="application/ld+json">{ld_json}</script>'
            "<!--seo:end-->")


def llms_txt(data):
    """A plain-markdown copy of the directory for AI tools (llmstxt.org convention)."""
    out = ["# Atlanta Comedy Directory", "",
           f"> {DESC} Curated by Dynamic El Dorado, an Atlanta comedy arts incubator. "
           f"{len(data['items'])} listings, last changed {data.get('updated')}.", "",
           "Details change often: confirm dates and prices with the venue or organizer.", "",
           "## Related", "",
           f"- [Live Comedy Guide]({GUIDE}): what's on this weekend in Atlanta",
           f"- [Dynamic El Dorado](https://dynamiceldorado.com/): the incubator behind this directory",
           f"- [Suggest a listing]({FORM})", ""]
    for sec in data["sections"]:
        group = sorted((i for i in data["items"] if i.get("type") == sec["key"]), key=lambda i: i["name"].lower())
        if not group:
            continue
        out += [f"## {sec['title']}", ""]
        for i in group:
            bits = [x for x in (i.get("where"), i.get("details"), i.get("note")) if x]
            line = f"- [{i['name']}]({i['url']})" if i.get("url") else f"- {i['name']}"
            if i.get("area"):
                bits.insert(0, "Outside the Perimeter" if i["area"] == "OTP" else "Inside the Perimeter")
            out.append(line + (": " + " | ".join(bits) if bits else ""))
        out.append("")
    return "\n".join(out)


# Dec 2026: neon accent. One neon per screen, small doses. The Directory uses lime #C8FF2E.
# On cream, neon is a fill with dark text, never text color. Never used for genre colors.
# Injected between marker comments so every build keeps it in sync with this file.
NEON_CSS = (
    ':root{--neon:#C8FF2E;--on-neon:#0c2118}'
    '.chip:hover{border-color:var(--neon)}'
    '.chip[aria-pressed="true"]{background:var(--neon);border-color:var(--neon);color:var(--on-neon)}'
    '.group summary h2 small{color:var(--neon)}'  # section counts sit on dark green, so neon text is allowed there
)


def main():
    src = PAGE.read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script type="application/json" id="dir-data">(.*?)</script>', src, re.S).group(1))
    data["sections"] = load_sections()
    # "Last updated" used to be frozen at 2026-10-17. Stamp today (US Eastern) only when listings or sections change.
    fp = hashlib.sha256(json.dumps([data["items"], data["sections"]], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    if data.get("fp") != fp:
        data["fp"] = fp
        data["updated"] = datetime.datetime.now(__import__("zoneinfo").ZoneInfo("America/New_York")).date().isoformat()
    today = datetime.datetime.now(__import__("zoneinfo").ZoneInfo("America/New_York")).date().isoformat()
    data["items"] = [dict(i, next=None) if i.get("next") and i["next"] < today else i for i in data["items"]]
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    src = re.sub(r'(<script type="application/json" id="dir-data">).*?(</script>)',
                 lambda m: m.group(1) + data_json + m.group(2), src, count=1, flags=re.S)

    # 1. SEO tags in <head> (replace an earlier run, or insert before </head>)
    src = re.sub(r"<!--seo:start-->.*?<!--seo:end-->", "", src, flags=re.S)
    src = src.replace("</head>", seo_head(data) + "</head>", 1)
    src = re.sub(r"<!--neon:start-->.*?<!--neon:end-->", "", src, flags=re.S)
    src = src.replace("</head>", f"<!--neon:start--><style>{NEON_CSS}</style><!--neon:end--></head>", 1)
    if src.startswith("<!doctype html><html>"):
        src = src.replace("<html>", '<html lang="en">', 1)
    src = re.sub(r"<body>\s*<title>[^<]*</title>", "<body>", src, count=1)  # stray title from the editor copy

    # 2. Static listings inside dir-root
    src = re.sub(r'<div id="dir-root">.*?</div><!--/dir-root-->|<div id="dir-root"></div>',
                 lambda _: f'<div id="dir-root">{prerender(data)}</div><!--/dir-root-->', src, count=1, flags=re.S)
    PAGE.write_text(src, encoding="utf-8")

    # 3. robots.txt and sitemap.xml
    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}sitemap.xml\n", encoding="utf-8")
    lastmod = data.get("updated") or datetime.date.today().isoformat()
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{SITE}</loc><lastmod>{lastmod}</lastmod></url>\n"
        "</urlset>\n", encoding="utf-8")
    (ROOT / "llms.txt").write_text(llms_txt(data), encoding="utf-8")
    print(f"Pre-rendered {len(data['items'])} listings; updated {lastmod}")


if __name__ == "__main__":
    main()
