#!/usr/bin/env python3
"""Génère le site statique Relais Populaire dans dist/.

Usage : python3 build.py
- Lit les données dans src/data/*.json
- Rend les gabarits Jinja2 de src/templates/
- Crée une page par Short (dist/actu/…) et, si on l'active, par vidéo longue (dist/video/…)
- Copie les fichiers statiques et produit sitemap, robots, manifest, .htaccess
"""
import base64
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape

import vignettes

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
DIST = ROOT / "dist"
BRAND = SRC / "brand"

site = json.loads((SRC / "data" / "site.json").read_text(encoding="utf-8"))
# Serveur de live RPM (ex. https://live.relaispopulaire.fr). Vide = désactivé : la page Live garde YouTube.
# Pendant un direct, le site met alors le lecteur et le chat au premier plan (accueil, pastille « En direct »).
# RPM_LIVE_URL permet de tester avec un autre serveur sans toucher à site.json.
RPM_LIVE = os.environ.get("RPM_LIVE_URL", site.get("rpm_live", "")).strip().rstrip("/")
# Compteur de visites GoatCounter : nom du compte (site.json → "goatcounter"). Vide = aucun compteur.
COUNTER = f"https://{site['goatcounter']}.goatcounter.com" if site.get("goatcounter") else ""
vdata = json.loads((SRC / "data" / "videos.json").read_text(encoding="utf-8"))
latest = json.loads((SRC / "data" / "latest.json").read_text(encoding="utf-8"))
# Pages d'offres (/offres/…) : textes et exemples (aucun prix, le dépôt est public). « visible » : false = pages en ligne mais cachées
# (ni menu, ni Google, bandeau « en préparation ») ; true = ouvertes au public.
offers = json.loads((SRC / "data" / "offres.json").read_text(encoding="utf-8"))
OFFERS_VISIBLE = bool(offers.get("visible"))
# Envoi automatique des propositions de prix (Google Apps Script, …/exec) ; vide : la demande part par WhatsApp ou e-mail
QUOTES = os.environ.get("RPM_DEVIS") or (offers.get("devis") or {}).get("envoi") or ""

MQ = timezone(timedelta(hours=-4))  # heure de la Martinique (UTC−4 toute l'année)
NOW = datetime.now(MQ)
MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
MONTHS_FULL = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
               "novembre", "décembre"]


def date_label(iso):
    d = datetime.fromisoformat(iso).astimezone(MQ)
    return f"{d.day} {MONTHS[d.month - 1]}" + ("" if d.year == NOW.year else f" {d.year}")


def date_full(iso):
    d = datetime.fromisoformat(iso).astimezone(MQ)
    return f"{'1er' if d.day == 1 else d.day} {MONTHS_FULL[d.month - 1]} {d.year}"


# Titres YouTube → titres lisibles sur le site (émojis, hashtags, majuscule…)
EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF⌀-⏿☀-➿⬀-⯿️‍⃣\U000E0020-\U000E007F]+"
)


def clean_title(t):
    t = re.sub(r"([.!?…])(?=[A-ZÀ-Ý])", r"\1 ", t)        # lignes d'une légende collées par YouTube :
    t = re.sub(r"([A-ZÀ-Ý0-9]{2,})(?=[A-ZÀ-Ý][a-zà-ÿ])", r"\1 ", t)  # « A2PAEMSamedi » → « A2PAEM Samedi »
    t = re.sub(r"#[^\s#]+", " ", t)                       # hashtags
    t = re.sub(rf"(?<=\w)\s*{EMOJI.pattern}\s*(?=\w)", " — ", t)  # émoji entre deux mots
    t = EMOJI.sub(" ", t)
    t = re.sub(r"\.{2,}", "…", t)
    t = re.sub(r"\s+", " ", t).strip(" -–—|")
    t = re.sub(r"\s+([,.…])", r"\1", t)
    t = re.sub(r"(?<![.…])\.$", "", t)                      # point final isolé
    t = re.sub(r"(?<=\w)([?!])", r" \1", t)                # « quoi? » → « quoi ? »
    t = re.sub(r"(?i)\brelais populaire\b", "Relais Populaire", t)
    if t[:1].islower():
        t = t[0].upper() + t[1:]
    return t


# ------------------------------------------------------------------ articles
# Un article par vidéo (Short ou enquête) : src/articles/<adresse>.md. En tête du fichier, entre deux lignes « --- » :
# id (identifiant YouTube), titre, description (pour Google), themes (séparés par des virgules),
# photo (ce que montre la photo de la page), maj (date de mise à jour), image (facultatif). Puis le
# texte : le premier paragraphe est le chapeau ; « ## » un intertitre ; « - » une liste ;
# « > Terme : valeur » une ligne de l'encadré « en bref » ;
# **gras**, *italique*, [lien](https://…) ou [lien](@identifiant YouTube) vers un autre article.
ARTICLES_DIR = SRC / "articles"
INLINE_RE = re.compile(r"\*\*(.+?)\*\*|\*(.+?)\*|\[([^\]]+)\]\(([^)\s]+)\)")


def load_articles():
    found = {}
    for path in sorted(ARTICLES_DIR.glob("*.md")) if ARTICLES_DIR.exists() else []:
        raw = re.sub(r"(?<=\w)'(?=\w)", "’", path.read_text(encoding="utf-8"))  # l'île → l’île
        m = re.match(r"\s*---\n(.*?)\n---\n(.*)", raw, flags=re.S)
        if not m:
            raise SystemExit(f"Article sans en-tête « --- » : {path.name}")
        meta = {}
        for line in m.group(1).splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                meta[key.strip().lower()] = value.strip()
        missing = [k for k in ("id", "titre", "description") if not meta.get(k)]
        if missing:
            raise SystemExit(f"Article {path.name} : il manque {', '.join(missing)}")
        found[meta["id"]] = {
            "file": path.name,
            "title": meta["titre"],
            "description": meta["description"],
            "themes": [t.strip() for t in meta.get("themes", "").split(",") if t.strip()],
            "photo": meta.get("photo", ""),  # texte alternatif de la photo, pour Google et les lecteurs d'écran
            "modified": meta.get("maj", ""),
            "image": meta.get("image", ""),  # « plan » : la liste de l'actu et les liens partagés montrent l'image de la page, pas la couverture
            "body": m.group(2),
        }
    return found


ARTICLES = load_articles()


# ---------------------------------------------------------------- pages vidéo
# Une page par Short (/actu/…) ; une page par vidéo longue (/video/…) si on l'active dans
# site.json, rubrique "video_pages". La description YouTube devient le texte de la page.
# Les lignes « 00:38 Titre » forment le sommaire.
PAGES_FOR = {"shorts": True, "long": False, **site.get("video_pages", {})}
# Vidéos longues gardées sans page tant que leur texte n'est pas au point (site.json → "long_skip")
LONG_SKIP = set(PAGES_FOR.get("long_skip", []))
ACTU_SHOWN = 14  # Shorts listés sur la page /actu/ ; ceux-là sont toujours proposés à Google
URL_RE = re.compile(r"https?://[^\s<>\"']+")
CHAPTER_RE = re.compile(r"^(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\s*[-–—:]?\s*(\S.*)$")
HASHTAGS_RE = re.compile(r"(?:#[^\s#]+\s*)+")
HASHTAGS_END_RE = re.compile(r"(?:\s+#(?=[^\W\d_])[^\s#]+)+\s*$")  # « … à voir. #interview #martinique »
MIN_TEXT = 120  # texte minimal pour qu'une page soit proposée à Google au-delà des derniers Shorts


def parse_description(text):
    """Description YouTube → (paragraphes, chapitres). Un paragraphe est une liste de lignes."""
    lines = [l.strip() for l in (text or "").splitlines()]
    with_time = [l for l in lines if CHAPTER_RE.match(l)]
    chapters, paragraphs, block = [], [], []
    for line in lines + [""]:
        m = CHAPTER_RE.match(line) if len(with_time) >= 2 else None
        if m:
            h, mi, sec, label = m.groups()
            start = int(h or 0) * 3600 + int(mi) * 60 + int(sec)
            shown = f"{int(h)}:{int(mi):02d}:{sec}" if h else f"{int(mi)}:{sec}"
            chapters.append({"start": start, "time": shown, "label": label.strip()})
        elif not line:
            if block:
                paragraphs.append(block)
            block = []
        elif not HASHTAGS_RE.fullmatch(line):  # les lignes de hashtags restent sur YouTube
            block.append(HASHTAGS_END_RE.sub("", line))  # … les hashtags en fin de ligne aussi
    return paragraphs, chapters


def plain_text(paragraphs):
    """Texte continu, sans adresses web ni émojis (pour la description affichée par Google)."""
    text = ""
    for line in (l for par in paragraphs for l in par):
        line = EMOJI.sub(" ", line).strip(" •·-–—➡▶►")
        # garde la ponctuation qui suit une adresse web : « (https://…), chez » → « (), chez »
        line = URL_RE.sub(lambda m: m.group(0)[len(m.group(0).rstrip(".,;:!?)»")):], line).strip()
        if not line:
            continue
        text += line if not text else (" " if text[-1] in ".!?:;,…" else " – ") + line
    text = re.sub(r"\(\s*\)", "", text)
    text = re.sub(r"\s+([,.])", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def shorten(text, limit=155):
    """Coupe sur un mot entier, pour la description affichée par Google."""
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:–—-")
    return cut + "…"


def linkify(line):
    """Ligne de texte → HTML sûr, avec les adresses web cliquables."""
    out, pos = [], 0
    for m in URL_RE.finditer(line):
        url = m.group(0).rstrip(".,;:!?)»")
        label = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
        if len(label) > 44:
            label = label[:42] + "…"
        out.append(escape(line[pos:m.start()]))
        out.append(Markup('<a href="{}" target="_blank" rel="nofollow noopener">{}</a>').format(url, label))
        pos = m.start() + len(url)
    out.append(escape(line[pos:]))
    return Markup("").join(out)


def has_page(v):
    """Une vidéo longue a sa page si elle a un article ou, à défaut, une vraie description YouTube."""
    return bool(v.get("slug")) and (
        v["id"] in ARTICLES or len(plain_text(parse_description(v.get("description"))[0])) >= MIN_TEXT)


# Adresse de la page de chaque vidéo qui en a une : {identifiant YouTube: "/actu/….html"}
PAGE_OF = {}
if PAGES_FOR["long"]:
    PAGE_OF.update({v["id"]: f"/video/{v['slug']}.html" for v in latest["long"]
                    if has_page(v) and v["id"] not in LONG_SKIP})
if PAGES_FOR["shorts"]:
    PAGE_OF.update({v["id"]: f"/actu/{v['slug']}.html" for v in latest["shorts"] if v.get("slug")})

# Vignettes allégées, servies par le site (vignettes.py). GONE : vidéos qui ne sont plus sur YouTube.
THUMBS, GONE = vignettes.prepare(
    [s["id"] for n, s in enumerate(latest["shorts"]) if s["id"] in PAGE_OF or n < 30] + [s["id"] for s in vdata["shorts"]],
    [v["id"] for n, v in enumerate(latest["long"]) if v["id"] in PAGE_OF or n < 3] + [v["id"] for v in vdata["videos"]],
    [(i, image) for i, v in offers["videos"].items() for image in v["images"]],
)
# Une vidéo de la sélection supprimée ou passée en privé sur YouTube disparaît du site (et revient avec elle)
for _key in ("videos", "shorts"):
    vdata[_key] = [v for v in vdata[_key] if v["id"] not in GONE]
vdata["collab_refs"] = [i for i in vdata["collab_refs"] if i not in GONE]

CATS = {c["id"]: c["label"] for c in vdata["categories"]}
VIDEOS = {v["id"]: v for v in vdata["videos"]}
# Titres retravaillés à la main : ils l'emportent sur ceux de YouTube
TITLES = {v["id"]: v["title"] for v in vdata["videos"] + vdata["shorts"]}
TITLES.update(vdata.get("titles", {}))
PHOTOS = vdata.get("photos", {})  # ce que montre la miniature des vidéos longues sans article
RESUMES = vdata.get("resumes", {})  # leur résumé pour Google, à la place du début de la description YouTube
LANGS = {s["id"]: s["lang"] for s in vdata["shorts"] if s.get("lang")}

def md_inline(text):
    """Texte d'article → HTML sûr (gras, italique, liens)."""
    out, pos = [], 0
    for m in INLINE_RE.finditer(text):
        out.append(escape(text[pos:m.start()]))
        pos = m.end()
        if m.group(1) is not None:
            out.append(Markup("<strong>{}</strong>").format(m.group(1)))
        elif m.group(2) is not None:
            out.append(Markup("<em>{}</em>").format(m.group(2)))
        else:
            label, href = m.group(3), m.group(4)
            if href.startswith("@"):  # page d'un autre Short, désignée par son identifiant YouTube
                href = PAGE_OF.get(href[1:])
            if not href:
                out.append(escape(label))
            elif href.startswith("/"):
                out.append(Markup('<a href="{}">{}</a>').format(href, label))
            else:
                out.append(Markup('<a href="{}" target="_blank" rel="noopener">{}</a>').format(href, label))
    out.append(escape(text[pos:]))
    return Markup("").join(out)


def md_plain(text):
    return INLINE_RE.sub(lambda m: m.group(1) or m.group(2) or m.group(3), text)


def md_article(body):
    """Texte d'un article → chapeau, encadré « en bref », blocs (intertitres, paragraphes, listes)."""
    lede, facts, blocks, words = None, [], [], 0
    for chunk in re.split(r"\n\s*\n", body.strip()):
        lines = [l.strip() for l in chunk.strip().splitlines() if l.strip()]
        if not lines:
            continue
        words += len(md_plain(" ".join(lines)).split())
        if lines[0].startswith("## "):
            blocks.append({"type": "h2", "html": md_inline(lines[0][3:].strip())})
            lines = lines[1:]
            if not lines:
                continue
        if all(l.startswith("> ") for l in lines):
            for l in lines:
                term, _, value = l[2:].partition(" : ")
                facts.append((term.strip(), md_inline(value.strip())))
        elif all(l.startswith("- ") for l in lines):
            blocks.append({"type": "ul", "rows": [md_inline(l[2:].strip()) for l in lines]})
        elif lede is None and not blocks:
            lede = md_inline(" ".join(lines))
        else:
            blocks.append({"type": "p", "html": md_inline(" ".join(lines))})
    return {"lede": lede, "facts": facts, "blocks": blocks, "words": words}


def video_thumbs(vid, kind="max"):
    """Vignette 16:9 : celle du site, ou à défaut celles de YouTube. thumb_hq sert de secours (main.js)."""
    hq = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
    if vid in THUMBS:
        return {"thumb_hq": hq, **THUMBS[vid]}
    sd = f"https://i.ytimg.com/vi/{vid}/sddefault.jpg"
    mx = f"https://i.ytimg.com/vi_webp/{vid}/maxresdefault.webp"
    srcset = f"{hq} 480w, {sd} 640w" + (f", {mx} 1280w" if kind == "max" else "")
    return {"thumb_hq": hq, "img": sd, "srcset": srcset}


for v in vdata["videos"]:
    v["title"] = ARTICLES.get(v["id"], {}).get("title") or TITLES[v["id"]]
    v["cat_label"] = CATS[v["cat"]]
    v.update(video_thumbs(v["id"], v.get("thumb", "max")))
    v["url"] = f"https://www.youtube.com/watch?v={v['id']}"
    v["page"] = PAGE_OF.get(v["id"])


def short_item(s):
    """Short vertical : la vignette 9:16 du site, ou à défaut celles de YouTube. Les miniatures
    YouTube classiques (4:3) contiennent l'image verticale au centre, recadrée en 9:16 par le CSS ;
    oar2 est la version verticale HD. Les largeurs du srcset sont celles de la partie utile."""
    vid = s["id"]
    base = f"https://i.ytimg.com/vi/{vid}"
    item = {
        "id": vid,
        # Le titre de l'article, s'il y en a un, l'emporte sur celui de YouTube
        "title": ARTICLES.get(vid, {}).get("title") or TITLES.get(vid) or clean_title(s["title"]),
        "url": f"https://www.youtube.com/shorts/{vid}",
        "thumb_hq": f"{base}/hqdefault.jpg",
        "img": f"{base}/sddefault.jpg",
        "srcset": f"{base}/hqdefault.jpg 202w, {base}/sddefault.jpg 270w, {base}/oar2.jpg 720w",
        "cover": f"{base}/sddefault.jpg",
        "cover_srcset": f"{base}/hqdefault.jpg 202w, {base}/sddefault.jpg 270w",
        "lang": LANGS.get(vid),
        "page": PAGE_OF.get(vid),
        "published": s.get("published"),
        "date_label": date_label(s["published"]) if s.get("published") else None,
    }
    item.update(THUMBS.get(vid, {}))
    return item


def long_item(v):
    vid = v["id"]
    cur = VIDEOS.get(vid, {})
    item = video_thumbs(vid, cur.get("thumb", "max" if v.get("maxres", True) else "sd"))
    item.update(
        id=vid,
        title=ARTICLES.get(vid, {}).get("title") or TITLES.get(vid) or clean_title(v["title"]),
        url=f"https://www.youtube.com/watch?v={vid}",
        page=PAGE_OF.get(vid),
        cat_label=CATS.get(cur.get("cat"), "Vidéo"),
        blurb=cur.get("blurb"),
        published=v["published"],
        date_label=date_label(v["published"]),
    )
    return item


def article_of(vid, published):
    """L'article d'une vidéo (src/articles/…), prêt pour les gabarits, ou None."""
    art = ARTICLES.get(vid)
    if not art:
        return None
    modified = art["modified"] if art["modified"] > published[:10] else ""
    return {
        **md_article(art["body"]),
        "themes": art["themes"],
        "image": art["image"],
        "modified": modified,
        "modified_full": date_full(modified + "T12:00:00-04:00") if modified else "",
    }


def video_page_item(v):
    """Tout ce qu'il faut pour la page d'une vidéo longue."""
    item = long_item(v)
    paragraphs, chapters = parse_description(v.get("description"))
    # Un premier paragraphe qui ne fait que répéter le titre n'est pas réaffiché
    same = lambda t: re.sub(r"\W+", "", t).lower()
    if len(paragraphs) > 1 and same(" ".join(paragraphs[0])) in (same(v["title"]), same(item["title"])):
        paragraphs = paragraphs[1:]
    big = v.get("maxres", True) and VIDEOS.get(v["id"], {}).get("thumb", "max") == "max"
    base = f"https://i.ytimg.com/vi/{v['id']}"
    item.update(
        curated=v["id"] in VIDEOS,
        date_full=date_full(v["published"]),
        paragraphs=[Markup("<br>").join(linkify(l) for l in par) for par in paragraphs],
        chapters=chapters,
        summary=RESUMES.get(v["id"]) or shorten(plain_text(paragraphs)),
        photo=ARTICLES.get(v["id"], {}).get("photo") or PHOTOS.get(v["id"]) or item["title"],
        video_title=TITLES.get(v["id"]) or clean_title(v["title"]),
        article=article_of(v["id"], v["published"]),
        image=f"{base}/maxresdefault.jpg" if big else f"{base}/sddefault.jpg",
        image_size=(1280, 720) if big else (640, 480),
    )
    if item["article"]:
        item.update(summary=ARTICLES[v["id"]]["description"], paragraphs=[])
    return item


# Bibliothèque : toutes les vidéos longues qui ont leur page, de la plus récente à la plus ancienne
LIBRARY = [video_page_item(v) for v in latest["long"] if v["id"] in PAGE_OF]


def short_page_item(s, rank):
    """Tout ce qu'il faut pour la page d'un Short. rank : 0 pour le plus récent."""
    item = short_item(s)
    paragraphs, chapters = parse_description(s.get("description"))
    text = plain_text(paragraphs)
    full = date_full(s["published"])
    base = f"https://i.ytimg.com/vi/{s['id']}"
    big = s.get("maxres", True)
    fallback = f"{item['title']} — une vidéo de Relais Populaire, média indépendant martiniquais, publiée le {full}."
    item.update(
        date_full=full,
        paragraphs=[Markup("<br>").join(linkify(l) for l in par) for par in paragraphs],
        chapters=chapters,
        summary=shorten(text if len(text) >= 60 else fallback),
        # Sans vraie description, la page reste en ligne mais n'est proposée à Google
        # que tant que le Short fait partie des derniers.
        indexable=rank < ACTU_SHOWN or len(text) >= MIN_TEXT,
        image=f"{base}/maxresdefault.jpg" if big else f"{base}/hqdefault.jpg",
        image_size=(1280, 720) if big else (480, 360),
        video_title=TITLES.get(s["id"]) or clean_title(s["title"]),
        photo=ARTICLES.get(s["id"], {}).get("photo") or item["title"],
        article=article_of(s["id"], s["published"]),
    )
    if item["article"]:
        if item["article"]["image"] == "plan":
            own = vignettes.share(s["id"]) if s["id"] in THUMBS else None
            item.update(image=f"{site['url']}{own}" if own else f"{base}/oar2.jpg",
                        image_size=vignettes.SHARE if own else (1080, 1920))
        # Un Short qui a son article reste proposé à Google, même quand il n'est plus parmi les derniers
        item.update(summary=ARTICLES[s["id"]]["description"], indexable=True, paragraphs=[])
    return item


# Tous les Shorts qui ont leur page, du plus récent au plus ancien
ACTU = [short_page_item(s, n) for n, s in enumerate(s for s in latest["shorts"] if s["id"] in PAGE_OF)]

SHORTS = [short_item(s) for s in latest["shorts"]]
LONG = [long_item(v) for v in latest["long"][:3]]
REEL_SHORTS = list(SHORTS[12:])
REEL_SHORTS += [short_item(s) for s in vdata["shorts"] if s["id"] not in {x["id"] for x in SHORTS}]
REEL_SHORTS = REEL_SHORTS[:18]


def pick(ids):
    return [VIDEOS[i] for i in ids]


# Chiffres des réseaux (site.json → "audience")
def compact(n):
    """70300 → « 70,3 k », 4800000 → « 4,8 M », 9078 → « 9 078 »."""
    if n >= 1_000_000:
        s = f"{n / 1_000_000:.1f}".replace(".", ",").replace(",0", "")
        return f"{s} M"
    if n >= 10_000:
        s = f"{n / 1000:.1f}".replace(".", ",").replace(",0", "")
        return f"{s} k"
    return f"{n:,}".replace(",", " ")


AUD = site["audience"]
FOLLOWERS_TOTAL = sum(p["followers"] for p in AUD if p.get("followers"))
# Vues : le total par an est une estimation (site.json → "stats", "views_year") ;
# les vues par réseau sont mesurées, chacune avec sa période ("views_period").
VIEWS_YEAR = site["stats"]["views_year"]

# Réseaux : liens « suivre » (seulement ceux dont l'adresse est connue)
SOCIAL_URL = {s["name"]: s["url"] for s in site["socials"] if s.get("url")}
FOLLOW = []
for s in site["socials"]:
    if not s.get("url"):
        continue
    aud = next((p for p in AUD if p["name"] == s["name"]), {})
    FOLLOW.append({
        **s,
        "link": s.get("follow_url") or s["url"],
        "followers_label": compact(aud["followers"]) if aud.get("followers") else None,
    })


def join_fr(names):
    return names[0] if len(names) < 2 else ", ".join(names[:-1]) + " et " + names[-1]


STATS = {
    "followers_total": FOLLOWERS_TOTAL,
    "followers_floor": FOLLOWERS_TOTAL // 1000 * 1000,
    "views_year_m": f"{VIEWS_YEAR / 1_000_000:g}",
    "views_year_label": compact(VIEWS_YEAR),
    "followers_label": f"{FOLLOWERS_TOTAL // 1000 * 1000:,}".replace(",", " "),
    "followers": [{"name": p["name"], "value": compact(p["followers"]), "url": SOCIAL_URL.get(p["name"])}
                  for p in sorted(AUD, key=lambda p: -p.get("followers", 0)) if p.get("followers")],
    "views": [{"name": p["name"], "value": compact(p["views"]), "period": p.get("views_period", ""),
               "url": SOCIAL_URL.get(p["name"])} for p in AUD if p.get("views")],
    "networks_label": join_fr([s["name"] for s in site["socials"]]),
    "follow_label": join_fr([s["name"] for s in FOLLOW]),
}


# ---------------------------------------------------------------- pages d'offres
def number(n):
    return f"{n:,}".replace(",", "\u00a0")


UNBREAKABLE = [
    (re.compile(r"(?<=\d) (?=\d{3}(?!\d))"), "\u00a0"),  # 1 500
    (re.compile(r"(?<=\d) (?=(?:%|h|e|ans?|mois|fois|jours?|heures?|minutes?|vidéos?|vues|abonnés|photos|places|clients)\b|%)"), "\u00a0"),
    (re.compile(r"(?<=\bh) (?=\d)"), "\u00a0"),  # 1 h 30
    (re.compile(r"(?<=\bSaint)-(?=[A-Z])"), "\u2011"),  # Saint-Joseph
    (re.compile(r"(?<=\b[Aa]ller)-(?=retour)|(?<=\b[Dd]emi)-(?=journées?\b)"), "\u2011"),
    (re.compile(r"(?<=\bL[ea]) (?=(?:Robert|Lamentin|Vauclin|François|Marin|Diamant|Carbet|Lorrain|Prêcheur|Marigot|Morne|Trinité)\b)"), "\u00a0"),
]


def offer_text(value, tokens):
    """Remplace {abonnes} dans tous les textes d'une offre, et garde les nombres avec leur unité."""
    if isinstance(value, str):
        for key, text in tokens.items():
            value = value.replace("{" + key + "}", text)
        for pattern, space in UNBREAKABLE:
            value = pattern.sub(space, value)
        return value
    if isinstance(value, list):
        return [offer_text(v, tokens) for v in value]
    if isinstance(value, dict):
        return {k: (v if k in ("slug", "bande") else offer_text(v, tokens)) for k, v in value.items()}
    return value


def short_number(n):
    """82800 → « 82,8 K », comme les vues affichées par Instagram."""
    value, unit = (n / 1e6, "M") if n >= 1e6 else (n / 1e3, "K") if n >= 1e3 else (n, "")
    return (f"{value:.1f}".removesuffix(".0").replace(".", ",") + "\u00a0" + unit).strip()


def crowd(n, cx, cy, radius):
    """n points en tournesol autour de (cx, cy), du centre vers le bord (scène « foule » : un point pour mille abonnés)."""
    turn = math.pi * (3 - math.sqrt(5))
    step = radius / math.sqrt(n + 4)
    return [(round(cx + step * math.sqrt(i + 4) * math.cos(i * turn), 1),
             round(cy + step * math.sqrt(i + 4) * math.sin(i * turn), 1)) for i in range(n)]


def around(n, cx, cy, radius):
    """n points régulièrement répartis autour de (cx, cy), le premier en haut (scène « annee » : les douze mois)."""
    return [(round(cx + radius * math.sin(2 * math.pi * i / n), 1),
             round(cy - radius * math.cos(2 * math.pi * i / n), 1)) for i in range(n)]


def offer_clip(vid):
    """Une vidéo de la bande qui défile : ses plans se suivent. Elle s'ouvre sur Instagram dès que son lien
    est connu (offres.json, « instagram »), sinon dans le lecteur du site."""
    clip = offers["videos"][vid]
    base = f"https://i.ytimg.com/vi/{vid}"
    plans = [{"img": f"{base}/{image}.jpg", "srcset": "", **THUMBS.get((vid, image), {})} for image in clip["images"]]
    return {"id": vid, "titre": offer_text(clip["titre"], {}), "plans": plans, "instagram": clip.get("instagram"),
            "vues": short_number(clip["vues"]) if clip.get("vues") else "",
            "url": clip.get("instagram") or f"https://www.youtube.com/shorts/{vid}"}


OFFERS = []
for _o in offers["offres"]:
    OFFERS.append({
        **offer_text(_o, {"abonnes": STATS["followers_label"]}),
        "url": f"/offres/{_o['slug']}.html",
        "bande": [offer_clip(i) for i in _o["bande"] if i not in GONE],
    })
# La page « Nos offres » montre les deux premières vidéos de chaque offre
OFFERS_REEL = list({c["id"]: c for n in range(2) for o in OFFERS for c in o["bande"][n:n + 1]}.values())


def fb_share(url):
    from urllib.parse import quote
    return "https://www.facebook.com/sharer/sharer.php?u=" + quote(url, safe="")


# ---------------------------------------------------------------- inline head script (+ hash CSP)
HEAD_SCRIPT = (
    "(function(d){d.classList.add('js');var m=null;try{m=localStorage.getItem('rpm-motion')}catch(e){}"
    "var r=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;"
    "d.setAttribute('data-motion',m?m:(r?'off':'on'))})(document.documentElement);"
)
HEAD_SCRIPT_HASH = "sha256-" + base64.b64encode(hashlib.sha256(HEAD_SCRIPT.encode()).digest()).decode()


def file_hash(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:10]


def svg_inline(name: str, id_prefix: str) -> Markup:
    """Logo SVG en ligne, identifiants de dégradés rendus uniques."""
    svg = (BRAND / name).read_text(encoding="utf-8")
    svg = re.sub(r"\b(rpm[smh])-", lambda m: f"{id_prefix}-", svg)
    svg = svg.replace("<svg ", '<svg aria-hidden="true" focusable="false" ', 1)
    svg = svg.replace(' role="img" aria-label="Relais Populaire"', "")
    return Markup(svg)


NAV = [
    {"slug": "live", "href": "live.html", "label": "Live"},
    {"slug": "videos", "href": "videos.html", "label": "Vidéos"},
    {"slug": "le-media", "href": "le-media.html", "label": "Le média"},
    {"slug": "collaborer", "href": "collaborer.html", "label": "Collaborer"},
    *([{"slug": "offres", "href": "offres/", "label": "Offres"}] if OFFERS_VISIBLE else []),
    {"slug": "contact", "href": "contact.html", "label": "Contact"},
]

PAGES = [
    {
        "tpl": "index.html", "out": "index.html", "slug": "accueil", "path": "/",
        "title": "Relais Populaire — le média qui raconte la Martinique",
        "description": "Média indépendant martiniquais : l’actu de la Martinique filmée sur le terrain chaque jour, des enquêtes, des reportages et des portraits. Sé ta nou.",
        "priority": "1.0",
    },
    {
        "tpl": "videos.html", "out": "videos.html", "slug": "videos", "path": "/videos.html",
        "title": "Enquêtes, reportages et vidéos en Martinique — Relais Populaire",
        "crumb": "Vidéos", "type": "CollectionPage",
        "description": "Les derniers Shorts qui font l’actu en Martinique, nos enquêtes et nos reportages : jeunesse, quartiers, mémoire, montagne Pelée, sport.",
        "priority": "0.9",
    },
    {
        "tpl": "live.html", "out": "live.html", "slug": "live", "path": "/live.html",
        "title": "Le live en direct de Martinique — Relais Populaire",
        "description": "Relais Populaire en direct depuis le terrain, en Martinique : le live s’affiche ici dès qu’il commence. Sinon, retrouve notre dernier direct en replay.",
        "crumb": "Live",
        "priority": "0.8",
    },
    {
        "tpl": "le-media.html", "out": "le-media.html", "slug": "le-media", "path": "/le-media.html",
        "title": "Le média, notre démarche et notre charte — Relais Populaire",
        "crumb": "Le média", "type": "AboutPage",
        "description": "Relais Populaire Média, média indépendant martiniquais : qui nous sommes, notre démarche de terrain et notre charte éditoriale.",
        "priority": "0.8",
    },
    {
        "tpl": "collaborer.html", "out": "collaborer.html", "slug": "collaborer", "path": "/collaborer.html",
        "title": "Vidéaste et production vidéo en Martinique — Relais Populaire",
        "description": "Vidéastes professionnels en Martinique : reportages, films de présentation, captation d’événements, formats courts pour les réseaux et images par drone.",
        "crumb": "Collaborer",
        "priority": "0.8",
    },
    {
        "tpl": "contact.html", "out": "contact.html", "slug": "contact", "path": "/contact.html",
        "title": "Contact : proposer un sujet ou un projet — Relais Populaire",
        "crumb": "Contact", "type": "ContactPage",
        "description": "Proposer un sujet, témoigner, lancer un projet ou exercer un droit de réponse : écrivez à la rédaction de Relais Populaire.",
        "priority": "0.7",
    },
    {
        "tpl": "mentions-legales.html", "out": "mentions-legales.html", "slug": "mentions", "path": "/mentions-legales.html",
        "title": "Mentions légales — Relais Populaire",
        "crumb": "Mentions légales",
        "description": "Mentions légales de relaispopulaire.fr : éditeur, directeur de la publication, hébergeur, propriété intellectuelle et droit de réponse.",
        "priority": "0.3",
    },
    {
        "tpl": "confidentialite.html", "out": "confidentialite.html", "slug": "confidentialite", "path": "/confidentialite.html",
        "title": "Confidentialité — Relais Populaire",
        "crumb": "Confidentialité",
        "description": "Politique de confidentialité de relaispopulaire.fr : aucun cookie, aucune publicité, visites comptées sans vous identifier, vidéos YouTube au clic.",
        "priority": "0.3",
    },
    {
        "tpl": "404.html", "out": "404.html", "slug": "404", "path": "/404.html",
        "title": "Page introuvable — Relais Populaire",
        "description": "Cette page n’existe pas ou a été déplacée.",
        "robots": "noindex, follow", "root": "/", "sitemap": False,
    },
]


def related(i, n=3):
    """Vidéos proposées sous une page : les voisines dans le temps (d'abord les précédentes)."""
    order = [i + 1, i + 2, i - 1, i + 3, i - 2, i + 4, i - 3]
    return [LIBRARY[j] for j in order if 0 <= j < len(LIBRARY)][:n]


def other_shorts(i, n=6):
    """Shorts proposés sous une page : les suivants parmi les derniers, en boucle."""
    pool = ACTU[:ACTU_SHOWN]
    return (pool[i + 1:] + pool[:i])[:n] if i < len(pool) else pool[:n]


def page_title(title):
    return title + (" — Relais Populaire" if len(title) <= 48 else "")


VIDEO_PAGES = []
if ACTU:
    VIDEO_PAGES.append({
        "tpl": "actu-index.html", "out": "actu/index.html", "slug": "actu-index", "nav": "videos",
        "path": "/actu/", "root": "/", "type": "CollectionPage",
        "title": "L’actu de la Martinique en vidéo — Relais Populaire",
        "description": "L’actualité de la Martinique filmée sur le terrain par Relais Populaire : chaque vidéo courte a sa page, avec l’article qui la raconte.",
        "crumbs": [("L’actu en vidéo", "/actu/")],
        "priority": "0.8", "listing": ACTU[:ACTU_SHOWN],
        # Les articles plus anciens restent accessibles depuis la liste
        "archive": [v for v in ACTU[ACTU_SHOWN:] if v["article"]],
    })
for _i, _v in enumerate(ACTU):
    VIDEO_PAGES.append({
        "tpl": "actu.html", "out": _v["page"].lstrip("/"), "slug": "actu", "nav": "videos",
        "path": _v["page"], "root": "/",
        "title": page_title(_v["title"]), "description": _v["summary"],
        "crumbs": [("L’actu en vidéo", "/actu/"), (_v["title"], _v["page"])],
        "priority": "0.7" if _v["article"] else "0.6",
        "lastmod": max(_v["published"][:10], (_v["article"] or {}).get("modified", "")),
        "robots": None if _v["indexable"] else "noindex, follow", "sitemap": _v["indexable"],
        "og_type": "article" if _v["article"] else "video.other",
        "og_image": _v["image"], "og_image_w": _v["image_size"][0],
        "og_image_h": _v["image_size"][1], "og_image_alt": _v["title"],
        "video": _v, "related": other_shorts(_i),
    })
if LIBRARY:
    VIDEO_PAGES.append({
        "tpl": "video-index.html", "out": "video/index.html", "slug": "video-index", "nav": "videos",
        "path": "/video/", "root": "/", "type": "CollectionPage",
        "title": "Toutes nos enquêtes et reportages vidéo — Relais Populaire",
        "description": "Enquêtes, reportages et entretiens de Relais Populaire en Martinique : toutes nos vidéos longues, de la plus récente à la plus ancienne.",
        "crumbs": [("Vidéos", "/videos.html"), ("Enquêtes et reportages", "/video/")],
        "priority": "0.7", "listing": LIBRARY,
    })
for _i, _v in enumerate(LIBRARY):
    VIDEO_PAGES.append({
        "tpl": "video.html", "out": _v["page"].lstrip("/"), "slug": "video", "nav": "videos",
        "path": _v["page"], "root": "/",
        "title": page_title(_v["title"]),
        "description": _v["summary"],
        "crumbs": [("Enquêtes et reportages", "/video/"), (_v["title"], _v["page"])],
        "priority": "0.7" if _v["article"] else "0.6", "section": "Enquêtes",
        "lastmod": max(_v["published"][:10], (_v["article"] or {}).get("modified", "")),
        "og_type": "article" if _v["article"] else "video.other", "og_image": _v["image"], "og_image_w": _v["image_size"][0],
        "og_image_h": _v["image_size"][1], "og_image_alt": _v["photo"],
        "video": _v, "related": related(_i),
    })


# Pages d'offres : une page qui les présente toutes, puis une page par offre
_offer_base = {"root": "/", "nav": "offres" if OFFERS_VISIBLE else "collaborer", "sitemap": OFFERS_VISIBLE,
               "robots": None if OFFERS_VISIBLE else "noindex, nofollow"}
OFFER_PAGES = [{
    **_offer_base, "tpl": "offres.html", "out": "offres/index.html", "slug": "offres", "path": "/offres/",
    "type": "CollectionPage", "priority": "0.9", "crumbs": [("Nos offres", "/offres/")],
    "title": "Nos offres : vidéo, formation, stratégie — Relais Populaire",
    "description": "Vidéo promotionnelle, accompagnement, formation, stratégie, émission SAOUFÈ : cinq offres pour "
                   "faire connaître votre activité en Martinique. Devis par e-mail.",
}] + [{
    **_offer_base, "tpl": "offre.html", "out": o["url"].lstrip("/"), "slug": "offre", "path": o["url"],
    "priority": "0.9", "crumbs": [("Nos offres", "/offres/"), (o["nom"], o["url"])],
    "title": o["seo_titre"], "description": o["seo_description"], "offre": o,
    "autres": [x for x in OFFERS if x is not o],
} for o in OFFERS]


# Services proposés (page Collaborer et accueil) : titre, texte court (accueil), texte complet
SERVICES = [
    ("Reportages & documentaires",
     "Raconter un projet, un territoire, une action de terrain.",
     "Raconter un projet, un territoire, une action de terrain, avec le format qui fait notre force : 15 à 20 minutes au plus près des gens."),
    ("Portraits & films de présentation",
     "Mettre en lumière une personne, une structure, un savoir-faire.",
     "Mettre en lumière une personne, une structure, un savoir-faire ou un produit du péyi."),
    ("Captation d’événements",
     "Sport, culture, conférences : tournage, interviews, montage.",
     "Sport, culture, conférences, lancements : tournage, interviews et montage, livrés rapidement."),
    ("Formats courts pour les réseaux",
     "Shorts, Reels, Stories : des vidéos pensées pour être partagées.",
     "Shorts, Reels, Stories : des vidéos verticales pensées pour être vues et partagées."),
    ("Images aériennes",
     "Des prises de vue par drone pour révéler un lieu ou un événement.",
     "Des prises de vue par drone pour révéler un lieu, un chantier ou un événement."),
    ("Affiches & visuels",
     "Flyers, affiches, miniatures et identité visuelle.",
     "Flyers, affiches, miniatures et identité visuelle pour accompagner vos communications."),
]


def page_lastmod(page):
    """Date de dernière modification d'une page (sitemap et données structurées)."""
    if page.get("lastmod"):
        return max(page["lastmod"], site["updated"])
    fresh = max(site["updated"], latest.get("updated", "")[:10])
    return fresh if page["slug"] in ("accueil", "videos", "live", "video-index", "actu-index") else site["updated"]


def jsonld(page):
    """Données structurées schema.org : le média, le site, la page, son fil d'Ariane."""
    url = site["url"]
    org_id = f"{url}/#organisation"
    page_url = f"{url}{page['path']}"
    graph = [
        {
            "@type": "NewsMediaOrganization",
            "@id": org_id,
            "name": site["org"],
            "alternateName": [site["name"], site["short"]],
            "url": f"{url}/",
            "logo": {"@type": "ImageObject", "url": f"{url}/assets/img/logo-512.png", "width": 512, "height": 512},
            "image": f"{url}/assets/img/og-image.jpg",
            "slogan": site["slogan"],
            "description": site["description"],
            "email": site["email"],
            "address": {"@type": "PostalAddress", "addressRegion": "Martinique", "addressCountry": "MQ"},
            "areaServed": ["Martinique", "Caraïbe", "France"],
            "knowsLanguage": ["fr", "gcf"],
            "sameAs": [s["url"] for s in site["socials"] if s.get("url")] + site.get("same_as", []),
            "contactPoint": {
                "@type": "ContactPoint",
                "contactType": "Rédaction",
                "email": site["email"],
                "url": f"{url}/contact.html",
                "availableLanguage": ["fr", "gcf"],
            },
            "publishingPrinciples": f"{url}/le-media.html#charte",
            "correctionsPolicy": f"{url}/le-media.html#charte",
        },
        {
            "@type": "WebSite",
            "@id": f"{url}/#site",
            "url": f"{url}/",
            "name": site["name"],
            "alternateName": [site["org"], site["short"]],
            "description": site["description"],
            "inLanguage": "fr-FR",
            "publisher": {"@id": org_id},
        },
        {
            "@type": page.get("type", "WebPage"),
            "@id": f"{page_url}#page",
            "url": page_url,
            "name": page["title"],
            "description": page["description"],
            "inLanguage": "fr-FR",
            "isPartOf": {"@id": f"{url}/#site"},
            **({} if page.get("video") else {"about": {"@id": org_id}}),
            "primaryImageOfPage": {
                "@type": "ImageObject",
                "url": page.get("og_image") or f"{url}/assets/img/og-image.jpg",
                "width": page.get("og_image_w", 1200),
                "height": page.get("og_image_h", 630),
            },
            "dateModified": page_lastmod(page),
        },
    ]
    webpage = graph[-1]
    crumbs = page.get("crumbs") or ([(page["crumb"], page["path"])] if page.get("crumb") else [])
    if crumbs:
        webpage["breadcrumb"] = {"@id": f"{page_url}#fil"}
        graph.append({
            "@type": "BreadcrumbList",
            "@id": f"{page_url}#fil",
            "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Accueil", "item": f"{url}/"}] + [
                {"@type": "ListItem", "position": n, "name": name, "item": f"{url}{path}"}
                for n, (name, path) in enumerate(crumbs, start=2)
            ],
        })
    if page.get("video"):
        v = page["video"]
        base = f"https://i.ytimg.com/vi/{v['id']}"
        images = [v["image"], f"{base}/hqdefault.jpg"]
        if (v.get("article") or {}).get("image") == "plan":  # la couverture YouTube montre quelqu'un d'autre
            images = images[:1]
        webpage["mainEntity"] = {"@id": f"{page_url}#video"}
        graph.append({
            "@type": "VideoObject",
            "@id": f"{page_url}#video",
            "name": v["title"],
            "description": v["summary"],
            "thumbnailUrl": images,
            "uploadDate": v["published"],
            "embedUrl": f"https://www.youtube.com/embed/{v['id']}",
            "url": page_url,
            "sameAs": v["url"],
            "inLanguage": "fr",
            "publisher": {"@id": org_id},
        })
        art = v.get("article")
        if art:
            graph[-1]["name"] = v["video_title"]
            webpage["mainEntity"] = {"@id": f"{page_url}#article"}
            modified = f"{art['modified']}T12:00:00-04:00" if art["modified"] else v["published"]
            graph.append({
                "@type": "NewsArticle",
                "@id": f"{page_url}#article",
                "headline": v["title"][:110],
                "description": v["summary"],
                "image": images,
                "datePublished": v["published"],
                "dateModified": modified,
                "author": {"@id": org_id},
                "publisher": {"@id": org_id},
                "mainEntityOfPage": {"@id": f"{page_url}#page"},
                "articleSection": page.get("section", "Actu"),
                "keywords": art["themes"],
                "wordCount": art["words"],
                "inLanguage": "fr-FR",
                "isAccessibleForFree": True,
                "contentLocation": {"@type": "AdministrativeArea", "name": "Martinique"},
                "video": {"@id": f"{page_url}#video"},
            })
    if page.get("listing"):
        listed = page["listing"] + page.get("archive", [])
        webpage["mainEntity"] = {"@id": f"{page_url}#liste"}
        graph.append({
            "@type": "ItemList",
            "@id": f"{page_url}#liste",
            "numberOfItems": len(listed),
            "itemListElement": [
                {"@type": "ListItem", "position": n, "name": v["title"], "url": f"{url}{v['page']}"}
                for n, v in enumerate(listed, start=1)
            ],
        })
    if page["slug"] == "collaborer":
        graph.append({
            "@type": "Service",
            "@id": f"{page_url}#services",
            "name": "Vidéaste et production vidéo en Martinique",
            "serviceType": "Production audiovisuelle",
            "description": page["description"],
            "url": page_url,
            "provider": {"@id": org_id},
            "areaServed": {"@type": "AdministrativeArea", "name": "Martinique"},
            "hasOfferCatalog": {
                "@type": "OfferCatalog",
                "name": "Services de Relais Populaire",
                "itemListElement": [
                    {"@type": "Offer", "itemOffered": {"@type": "Service", "name": t.replace("&", "et"), "description": long}}
                    for t, _short, long in SERVICES
                ],
            },
        })
    if page.get("offre"):
        o = page["offre"]
        webpage["mainEntity"] = {"@id": f"{page_url}#offre"}
        graph.append({
            "@type": "Service",
            "@id": f"{page_url}#offre",
            "name": o["nom"],
            "description": o["seo_description"],
            "url": page_url,
            "provider": {"@id": org_id},
            "areaServed": {"@type": "AdministrativeArea", "name": "Martinique"},
        })
    data = {"@context": "https://schema.org", "@graph": graph}
    return Markup(json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))


def llms_txt():
    """Fiche d'identité du média, lisible par une machine (format llms.txt, en Markdown)."""
    url = site["url"]
    out = [
        f"# {site['name']}",
        "",
        f"> {site['description']}",
        "",
        f"{site['org']} ({site['short']}) publie chaque jour des vidéos courtes sur l’actualité de la Martinique, "
        "et régulièrement des enquêtes et des reportages de 15 à 20 minutes, tournés sur le terrain. "
        f"Sa devise : « {site['slogan']} » (« c’est à nous », en créole martiniquais).",
        "",
        "- Territoire : Martinique, Caraïbe, Hexagone, diaspora",
        "- Langues : français et créole martiniquais",
        f"- Audience : plus de {STATS['followers_label']} abonnés cumulés sur {STATS['networks_label']}",
        f"- Contact : {site['email']}" + (f" · WhatsApp : {site['whatsapp_label']}" if WHATSAPP else ""),
        "",
        "## Pages du site",
        "",
    ]
    for pg in PAGES + OFFER_PAGES:
        if pg.get("sitemap", True):
            out.append(f"- [{pg['title']}]({url}{pg['path']}) : {pg['description']}")
    if ACTU:
        out += ["", "## L’actu en vidéo (derniers Shorts)", ""]
        for it in ACTU[:ACTU_SHOWN] + [v for v in ACTU[ACTU_SHOWN:] if v["article"]]:
            line = f"- [{it['title']}]({url}{it['page']}) — publié le {it['published'][:10]}"
            out.append(line + (f" : {it['summary']}" if it["article"] else ""))
    out += ["", "## Dernières enquêtes et reportages", ""]
    for v in latest["long"][:20]:
        it = long_item(v)
        link = f"{url}{it['page']}" if it["page"] else it["url"]
        out.append(f"- [{it['title']}]({link}) — publié le {v['published'][:10]}")
    out += ["", "## Services (production vidéo en Martinique)", ""]
    for t, _short, long in SERVICES:
        out.append(f"- {t.replace('&', 'et')} : {long}")
    out += ["", "## Réseaux", ""]
    for soc in site["socials"]:
        if soc.get("url"):
            out.append(f"- [{soc['name']} {soc['handle']}]({soc['url']})")
    return "\n".join(out) + "\n"


def sitemap_xml():
    """Plan du site pour Google et Bing. Chaque page de vidéo décrit sa vidéo (balises « video ») ;
    les articles des deux derniers jours sont signalés à Google Actualités (balises « news »)."""
    urls = []
    for p in PAGES + OFFER_PAGES + VIDEO_PAGES:
        if not p.get("sitemap", True):
            continue
        v, extra = p.get("video"), ""
        if v:
            extra = (
                f"<video:video><video:thumbnail_loc>{escape(v['image'])}</video:thumbnail_loc>"
                f"<video:title>{escape(v['title'])}</video:title>"
                f"<video:description>{escape(v['summary'])}</video:description>"
                f"<video:player_loc>https://www.youtube.com/embed/{v['id']}</video:player_loc>"
                f"<video:publication_date>{v['published']}</video:publication_date></video:video>"
            )
            age = datetime.now(timezone.utc) - datetime.fromisoformat(v["published"])
            if v["article"] and age < timedelta(days=2):
                extra += (
                    f"<news:news><news:publication><news:name>{escape(site['name'])}</news:name>"
                    "<news:language>fr</news:language></news:publication>"
                    f"<news:publication_date>{v['published']}</news:publication_date>"
                    f"<news:title>{escape(v['title'])}</news:title></news:news>"
                )
        urls.append(f"  <url><loc>{site['url']}{p['path']}</loc><lastmod>{page_lastmod(p)}</lastmod>"
                    f"<priority>{p['priority']}</priority>{extra}</url>")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
        ' xmlns:video="http://www.google.com/schemas/sitemap-video/1.1"'
        ' xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">\n' + "\n".join(urls) + "\n</urlset>\n"
    )


def rss_xml():
    """Flux RSS : les 30 derniers articles et enquêtes, pour les lecteurs d'actualités et Google Discover."""
    items = sorted((v for v in ACTU + LIBRARY if v["article"] or v in LIBRARY),
                   key=lambda v: v["published"], reverse=True)[:30]
    rows = []
    for v in items:
        link = f"{site['url']}{v['page']}"
        rows.append(
            f"  <item><title>{escape(v['title'])}</title><link>{link}</link>"
            f"<guid isPermaLink=\"true\">{link}</guid>"
            f"<pubDate>{format_datetime(datetime.fromisoformat(v['published']))}</pubDate>"
            f"<description>{escape(v['summary'])}</description>"
            f"<category>{'Actu' if v['page'].startswith('/actu/') else 'Enquêtes'}</category>"
            f"<media:content url=\"{escape(v['image'])}\" medium=\"image\""
            f" width=\"{v['image_size'][0]}\" height=\"{v['image_size'][1]}\"/></item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/">\n'
        f"<channel><title>{escape(site['name'])}</title><link>{site['url']}/</link>"
        f"<description>{escape(site['description'])}</description><language>fr</language>"
        f"<atom:link href=\"{site['url']}/flux.xml\" rel=\"self\" type=\"application/rss+xml\"/>\n"
        + "\n".join(rows) + "\n</channel></rss>\n"
    )


def wa_link(text, url):
    from urllib.parse import quote
    return "https://wa.me/?text=" + quote(f"{text}\n{url}")


# Numéro WhatsApp du média (site.json → "whatsapp", au format international sans « + »)
WHATSAPP = re.sub(r"\D", "", site.get("whatsapp", ""))


def wa_contact(text=""):
    """Lien qui ouvre une conversation WhatsApp avec le média, message prêt à partir."""
    from urllib.parse import quote
    if not WHATSAPP:
        return ""
    return f"https://wa.me/{WHATSAPP}" + (f"?text={quote(text)}" if text else "")


def french_spacing(html: str) -> str:
    """Espaces fines insécables avant : ; ! ? » et après « (hors scripts)."""
    parts = re.split(r"(<script\b.*?</script>)", html, flags=re.S)
    for i, part in enumerate(parts):
        if part.startswith("<script"):
            continue
        part = re.sub(r"(?<=\S) ([:;!?»])", "\u202f\\1", part)
        part = re.sub(r"« ", "«\u202f", part)
        parts[i] = part
    return "".join(parts)


def build():
    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "assets").mkdir(parents=True)
    # fichiers statiques
    for sub in ("css", "js", "fonts", "img"):
        src = SRC / "static" / sub
        if src.exists():
            shutil.copytree(src, DIST / "assets" / sub)

    # vignettes des vidéos
    if THUMBS:
        shutil.copytree(vignettes.OUT, DIST / "vignettes")

    # minification (sources lisibles dans src/, fichiers compacts dans dist/)
    bin_dir = ROOT / "node_modules" / ".bin"
    if not (bin_dir / "esbuild").exists():
        bin_dir = ROOT / "work" / "node_modules" / ".bin"
    css = DIST / "assets/css/style.css"
    js = DIST / "assets/js/main.js"
    subprocess.run([str(bin_dir / "lightningcss"), "--minify", "--targets", ">= 0.25%, not dead",
                    str(css), "-o", str(css)], check=True)
    subprocess.run([str(bin_dir / "esbuild"), str(js), "--minify", "--target=es2018",
                    f"--outfile={js}", "--allow-overwrite", "--log-level=warning"], check=True)

    v_css = file_hash(DIST / "assets/css/style.css")
    v_js = file_hash(DIST / "assets/js/main.js")

    env = Environment(
        loader=FileSystemLoader(SRC / "templates"),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals.update(
        site=site,
        nav=NAV,
        cats=vdata["categories"],
        videos=vdata["videos"],
        shorts=SHORTS,
        ring=SHORTS[:12],
        reel_shorts=REEL_SHORTS,
        long_latest=LONG,
        stats=STATS,
        follow=FOLLOW,
        lives_playlist="UULV" + site["youtube_channel_id"][2:],
        rpm_live=RPM_LIVE,
        counter=COUNTER,
        fb_share=fb_share,
        collab_refs=pick(vdata["collab_refs"]),
        services=SERVICES,
        library=LIBRARY,
        offers=OFFERS,
        offers_reel=OFFERS_REEL,
        crowd=crowd,
        around=around,
        offers_visible=OFFERS_VISIBLE,
        devis_envoi=QUOTES,
        number=number,
        youtube_thumbs=not THUMBS,
        has_actu=bool(ACTU),
        verification=site.get("verification", {}),
        V=VIDEOS,
        v_css=v_css,
        v_js=v_js,
        head_script=Markup(HEAD_SCRIPT),
        wa_link=wa_link,
        wa_contact=wa_contact,
        whatsapp=WHATSAPP,
        whatsapp_label=site.get("whatsapp_label", "").replace(" ", "\u00a0"),  # numéro affiché, insécable
        logo_horiz_markup=svg_inline("horiz_current.svg", "lh"),
        logo_stacked_markup=svg_inline("stacked_current.svg", "ls"),
    )

    for page in PAGES + OFFER_PAGES + VIDEO_PAGES:
        tpl = env.get_template(page["tpl"])
        root = page.get("root", "")
        # Lien vers l'accueil : toujours l'adresse canonique « / », jamais « index.html »
        ctx = dict(page=page, root=root, home=root or "./", jsonld=jsonld(page))
        html = tpl.render(**ctx)
        html = re.sub(r"\n\s*\n+", "\n", html)
        html = french_spacing(html)
        (DIST / page["out"]).parent.mkdir(parents=True, exist_ok=True)
        (DIST / page["out"]).write_text(html, encoding="utf-8")

    (DIST / "sitemap.xml").write_text(sitemap_xml(), encoding="utf-8")
    (DIST / "flux.xml").write_text(rss_xml(), encoding="utf-8")
    (DIST / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /galerie/\n\nSitemap: {site['url']}/sitemap.xml\n", encoding="utf-8")

    # Présentation du média en texte simple, pour les assistants IA qui la lisent (llms.txt)
    (DIST / "llms.txt").write_text(llms_txt(), encoding="utf-8")

    # IndexNow : clé publique qui permet de signaler les pages à Bing et aux moteurs associés
    if site.get("indexnow_key"):
        (DIST / f"{site['indexnow_key']}.txt").write_text(site["indexnow_key"], encoding="utf-8")

    manifest = {
        "name": "Relais Populaire",
        "short_name": "Relais Populaire",
        "description": "Le média indépendant qui raconte la Martinique.",
        "lang": "fr",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#050605",
        "theme_color": "#050605",
        "icons": [
            {"src": "/assets/img/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/assets/img/icon-512.png", "sizes": "512x512", "type": "image/png"},
            {"src": "/assets/img/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    (DIST / "site.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    if (DIST / "assets/img/favicon.ico").exists():
        shutil.move(str(DIST / "assets/img/favicon.ico"), DIST / "favicon.ico")

    htaccess = (SRC / "htaccess.tpl").read_text(encoding="utf-8").replace("{{HEAD_SCRIPT_HASH}}", HEAD_SCRIPT_HASH)
    if RPM_LIVE:  # autorise le lecteur et le statut du serveur de live
        htaccess = htaccess.replace("frame-src ", f"frame-src {RPM_LIVE} ", 1).replace("connect-src 'self'", f"connect-src 'self' {RPM_LIVE}", 1)
    if COUNTER:  # autorise l'envoi au compteur de visites, et rien d'autre
        htaccess = htaccess.replace("connect-src 'self'", f"connect-src 'self' {COUNTER}/count", 1)
    if QUOTES:  # autorise l'envoi des demandes de devis au script Google, qui répond depuis un second domaine
        htaccess = htaccess.replace("connect-src 'self'", "connect-src 'self' https://script.google.com https://script.googleusercontent.com", 1)
    (DIST / ".htaccess").write_text(htaccess, encoding="utf-8")

    # Équivalents pour un hébergement Netlify (ignorés par Apache)
    csp = re.search(r'Content-Security-Policy "([^"]+)"', htaccess).group(1)
    (DIST / "_headers").write_text(
        "/*\n"
        "  X-Content-Type-Options: nosniff\n"
        "  Referrer-Policy: strict-origin-when-cross-origin\n"
        "  X-Frame-Options: SAMEORIGIN\n"
        "  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()\n"
        "  Cross-Origin-Opener-Policy: same-origin\n"
        f"  Content-Security-Policy: {csp}\n"
        "  Strict-Transport-Security: max-age=31536000\n"
        "/assets/css/*\n  Cache-Control: public, max-age=31536000, immutable\n"
        "/assets/js/*\n  Cache-Control: public, max-age=31536000, immutable\n"
        "/assets/fonts/*\n  Cache-Control: public, max-age=31536000, immutable\n"
        "/assets/img/*\n  Cache-Control: public, max-age=2592000\n",
        encoding="utf-8",
    )
    (DIST / "_redirects").write_text(
        "https://www.relaispopulaire.fr/* https://relaispopulaire.fr/:splat 301!\n"
        "http://www.relaispopulaire.fr/* https://relaispopulaire.fr/:splat 301!\n",
        encoding="utf-8",
    )
    print("OK — pages:", ", ".join(p["out"] for p in PAGES), f"+ {len(ACTU)} pages de Shorts, {len(LIBRARY)} de vidéos longues")
    known = {v["id"] for v in ACTU + LIBRARY}
    print(f"Offres : {len(OFFERS)} pages, {'ouvertes au public' if OFFERS_VISIBLE else 'en ligne mais cachées (offres.json, visible : false)'}")
    print(f"Articles : {sum(1 for v in ACTU + LIBRARY if v['article'])} en ligne sur {len(ARTICLES)} fichiers")
    for vid, art in ARTICLES.items():
        if vid not in known:
            print(f"  ATTENTION — {art['file']} : aucune vidéo avec l'identifiant {vid}, article non publié")
        if len(art["description"]) > 165:
            print(f"  ATTENTION — {art['file']} : description de {len(art['description'])} caractères (165 au plus)")
        if not art["photo"]:
            print(f"  ATTENTION — {art['file']} : il manque « photo », ce que montre la photo de la page (voir README)")
    print("CSP hash:", HEAD_SCRIPT_HASH)


if __name__ == "__main__":
    build()
