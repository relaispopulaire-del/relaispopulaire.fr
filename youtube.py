#!/usr/bin/env python3
"""Récupère les derniers Shorts et vidéos longues de la chaîne YouTube.

Lit les flux publics de la chaîne (aucune clé d'API nécessaire) :
- Shorts uniquement : playlist UUSH…
- Vidéos longues uniquement : playlist UULF…

Met à jour src/data/latest.json seulement si quelque chose a changé.
En cas de souci réseau, les données précédentes sont conservées : le site
se construit toujours.

Le flux donne aussi la description de chaque vidéo : elle sert de texte à la
page de la vidéo sur le site (relaispopulaire.fr/actu/… pour les Shorts,
relaispopulaire.fr/video/… pour les vidéos longues).
Les vidéos déjà vues sont conservées, pour que leurs pages restent en ligne ;
chacune garde la même adresse (« slug ») même si son titre change ensuite
sur YouTube.
"""
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE = json.loads((ROOT / "src" / "data" / "site.json").read_text(encoding="utf-8"))
OUT = ROOT / "src" / "data" / "latest.json"

FEED = "https://www.youtube.com/feeds/videos.xml?playlist_id={}"
NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}
# On garde les vidéos déjà vues : chacune a sa page sur le site, et un lien partagé ne doit pas casser.
KEEP = {"shorts": 1000, "long": 500}
UA = {"User-Agent": "Mozilla/5.0 (relaispopulaire.fr)"}


def fetch(playlist_id: str, with_description: bool = False):
    """Renvoie la liste des vidéos du flux, ou None si le flux est indisponible."""
    url = FEED.format(playlist_id)
    req = urllib.request.Request(url, headers=UA)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                root = ET.fromstring(resp.read())
            items = []
            for entry in root.findall("atom:entry", NS):
                vid = entry.findtext("yt:videoId", default="", namespaces=NS).strip()
                title = entry.findtext("atom:title", default="", namespaces=NS).strip()
                published = entry.findtext("atom:published", default="", namespaces=NS).strip()
                if vid and title and published:
                    item = {"id": vid, "title": title, "published": published}
                    if with_description:
                        desc = entry.findtext("media:group/media:description", default="", namespaces=NS)
                        item["description"] = desc.replace("\r\n", "\n").strip()
                    items.append(item)
            return items
        except Exception as exc:  # réseau, XML invalide…
            print(f"::warning::Flux {playlist_id} indisponible (essai {attempt + 1}) : {exc}")
            time.sleep(4 * (attempt + 1))
    return None


def merge(fresh, previous, keep):
    """Le flux ne donne que les 15 dernières vidéos : on garde aussi les plus
    anciennes déjà connues, sans réintroduire celles retirées de la chaîne."""
    if not fresh:
        return previous
    ids = {v["id"] for v in fresh}
    oldest = min(v["published"] for v in fresh)
    older = [v for v in previous if v["id"] not in ids and v["published"] < oldest]
    items = sorted(fresh + older, key=lambda v: v["published"], reverse=True)
    return items[:keep]


def unglue(text: str) -> str:
    """YouTube colle les lignes d'une légende : « l'A2PAEMSamedi » → « l'A2PAEM Samedi »."""
    t = re.sub(r"([.!?…])(?=[A-ZÀ-Ý])", r"\1 ", text)
    return re.sub(r"([A-ZÀ-Ý0-9]{2,})(?=[A-ZÀ-Ý][a-zà-ÿ])", r"\1 ", t)


def slugify(text: str) -> str:
    """« VIOLENCE en Martinique : POURQUOI ? » → « violence-en-martinique-pourquoi »."""
    t = unglue(text).lower()
    for a, b in (("œ", "oe"), ("æ", "ae"), ("ß", "ss"), ("’", "'"), ("&", " et ")):
        t = t.replace(a, b)
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode("ascii")
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    if len(t) > 70:  # coupe sur un mot entier, sans finir sur « de », « au », « l »…
        t = t[:70].rsplit("-", 1)[0]
        while "-" in t and len(t.rsplit("-", 1)[1]) <= 2:
            t = t.rsplit("-", 1)[0]
    return t or "video"


def has_maxres(video_id: str):
    """La grande miniature (1280×720) existe-t-elle ? None si on n'a pas pu vérifier."""
    req = urllib.request.Request(f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg", headers=UA, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status == 200
    except urllib.error.HTTPError as exc:
        return False if exc.code == 404 else None
    except Exception:
        return None


def complete(items, previous, fresh):
    """Adresse stable (slug) et taille de miniature pour chaque vidéo présente dans le flux.
    Les vidéos plus anciennes, connues avant la création des pages, restent sans page."""
    known = {v["id"]: v for v in previous}
    in_feed = {v["id"] for v in fresh or []}
    for v in items:
        for key in ("slug", "maxres"):
            if key not in v and key in known.get(v["id"], {}):
                v[key] = known[v["id"]][key]
    used = {v["slug"] for v in items if v.get("slug")}
    for v in sorted(items, key=lambda v: v["published"]):  # les plus anciennes d'abord
        if v["id"] not in in_feed and not v.get("slug"):
            continue
        if not v.get("slug"):
            base = slug = slugify(v["title"])
            n = 2
            while slug in used:
                slug = f"{base}-{n}"
                n += 1
            v["slug"] = slug
            used.add(slug)
        # Revérifié tant que la vidéo est dans le flux : la grande miniature arrive parfois après la
        # vidéo, et elle peut changer. Une adresse périmée donnerait un lien partagé sans image.
        if "maxres" not in v or v["id"] in in_feed:
            found = has_maxres(v["id"])
            if found is not None:
                v["maxres"] = found
    return items


def main():
    previous = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    suffix = SITE["youtube_channel_id"][2:]
    fresh = {
        "shorts": fetch("UUSH" + suffix, with_description=True),
        "long": fetch("UULF" + suffix, with_description=True),
    }
    data = {}
    for kind in ("shorts", "long"):
        before = previous.get(kind, [])
        data[kind] = complete(merge(fresh[kind], before, KEEP[kind]), before, fresh[kind])
    changed = any(data[k] != previous.get(k) for k in data)
    if changed:
        data = {"updated": datetime.now(timezone.utc).replace(microsecond=0).isoformat(), **data}
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Nouvelles données : {len(data['shorts'])} Shorts, {len(data['long'])} vidéos longues.")
    else:
        print("Aucune nouvelle vidéo.")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write(f"changed={'true' if changed else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
