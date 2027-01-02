#!/usr/bin/env python3
"""Vignettes des vidéos : prises chez YouTube, allégées, puis servies par le site.

YouTube ne donne l'image verticale d'un Short qu'en très grand (1080 × 1920, 100 à 450 Ko) :
beaucoup trop lourd pour une vignette de téléphone. À chaque construction du site, on récupère
l'image de chaque vidéo affichée, on la recadre et on l'enregistre en WebP dans plusieurs
largeurs. Le navigateur prend celle qui convient à l'écran. Les fichiers sont publiés dans
/vignettes/, sous le nom <identifiant YouTube>-<format><largeur>.webp.

Si une image ne peut pas être récupérée (réseau), la vidéo garde les adresses de YouTube :
le site se construit toujours. RPM_VIGNETTES=off désactive tout (construction hors ligne).
"""
import io
import os
import shutil
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parent
OUT = ROOT / ".vignettes"  # dossier de travail, ignoré par git ; build.py le copie dans dist/
UA = {"User-Agent": "Mozilla/5.0 (relaispopulaire.fr)"}
QUALITY = 74

# Chaque Short a deux images : « oar2 », un plan de la vidéo (cartes et page du Short), et sa
# couverture, « …default » (orbite de l'accueil et liste de l'actu). Souvent, c'est la même.
COVER = ("maxresdefault", "sddefault", "hqdefault")
# Format : (largeur / hauteur, largeurs produites, largeur par défaut, images YouTube par ordre
#           de préférence, noms des champs remplis pour les gabarits)
FORMATS = {
    "v": (9 / 16, (240, 360, 480, 720), 360, ("oar2", "oardefault", *COVER), ("img", "srcset")),
    "c": (9 / 16, (240, 360), 240, ("oardefault", *COVER), ("cover", "cover_srcset")),
    "h": (16 / 9, (320, 480, 720, 1000, 1280), 720, COVER, ("img", "srcset")),
    # Bande des pages d'offres : chaque image est choisie dans src/data/offres.json (« videos »)
    "o": (9 / 16, (240, 360, 480, 720), 360, ("oar2", "oardefault", *COVER), ("img", "srcset")),
}
SHARE = (1280, 720)  # image de partage : même format que la grande miniature de YouTube
MISSING = object()  # YouTube répond que l'image n'existe pas (404), à distinguer d'une panne


def fetch(video_id, name):
    """L'image, MISSING si elle n'existe pas, ou None si on n'a pas pu savoir."""
    req = urllib.request.Request(f"https://i.ytimg.com/vi/{video_id}/{name}.jpg", headers=UA)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return Image.open(io.BytesIO(resp.read())).convert("RGB")
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return MISSING
        except Exception:  # réseau, image illisible…
            pass
        time.sleep(1.5 * (attempt + 1))
    return None


def crop(im, ratio):
    """Recadre au centre : les images 4:3 de YouTube contiennent la vidéo entre deux bandes noires."""
    w, h = im.size
    if w / h > ratio:
        new = round(h * ratio)
        return im.crop(((w - new) // 2, 0, (w - new) // 2 + new, h))
    new = round(w / ratio)
    return im.crop((0, (h - new) // 2, w, (h - new) // 2 + new))


def make(job):
    """Prépare les vignettes d'une vidéo → adresses à utiliser, MISSING si la vidéo n'est plus sur YouTube."""
    video_id, kind, first = job
    ratio, widths, default, names, (src_key, srcset_key) = FORMATS[kind]
    label = kind
    if first:  # image demandée en priorité ; son nom entre dans celui du fichier
        names = (first, *(n for n in names if n != first))
        label = f"{kind}-{first}-"
    for name in names:
        im = fetch(video_id, name)
        if im is None:
            return None
        if im is MISSING:
            continue
        im = crop(im, ratio)
        # Jamais d'agrandissement : une petite image donne moins de largeurs
        sizes = [w for w in widths if w <= im.width]
        if not sizes or (im.width < widths[-1] and im.width > sizes[-1] * 1.1):
            sizes.append(im.width)
        for w in sizes:
            small = im.resize((w, round(w / ratio)), Image.LANCZOS)
            small.save(OUT / f"{video_id}-{label}{w}.webp", "WEBP", quality=QUALITY, method=6)
        url = f"/vignettes/{video_id}-{label}"
        src = min(sizes, key=lambda w: abs(w - default))
        return {src_key: f"{url}{src}.webp", srcset_key: ", ".join(f"{url}{w}.webp {w}w" for w in sizes)}
    return MISSING  # même la plus petite image a disparu : vidéo supprimée ou passée en privé


def share(video_id):
    """Image de partage (WhatsApp, Facebook, Google) faite avec l'image de la page d'un Short.

    Même présentation que les miniatures de YouTube : l'image verticale au centre et, de chaque
    côté, la même image agrandie, floue et assombrie. À appeler après prepare().
    Renvoie son adresse sur le site, ou None si la vignette du Short n'a pas pu être préparée.
    """
    files = sorted(OUT.glob(f"{video_id}-v*.webp"), key=lambda f: int(f.stem.rsplit("-v", 1)[1]))
    if not files:
        return None
    width, height = SHARE
    im = Image.open(files[-1]).convert("RGB")
    out = crop(im, width / height).resize(SHARE, Image.LANCZOS).filter(ImageFilter.GaussianBlur(22))
    out = ImageEnhance.Brightness(out).enhance(0.4)
    middle = im.resize((round(height * im.width / im.height), height), Image.LANCZOS)
    out.paste(middle, ((width - middle.width) // 2, 0))
    out.save(OUT / f"{video_id}-partage.jpg", "JPEG", quality=86, optimize=True, progressive=True)
    return f"/vignettes/{video_id}-partage.jpg"


def prepare(vertical, horizontal, examples=()):
    """Vignettes de toutes les vidéos données (identifiants YouTube des Shorts, puis des vidéos longues).
    examples : plans montrés sur les pages d'offres, sous la forme (identifiant, nom de l'image voulue).

    Renvoie ({identifiant: champs pour les gabarits}, {identifiants des vidéos retirées de YouTube}).
    Pour ces plans, la clé est le couple (identifiant, nom de l'image).
    """
    if os.environ.get("RPM_VIGNETTES") == "off":
        return {}, set()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    jobs = ([(i, k, None) for i in dict.fromkeys(vertical) for k in "vc"]
            + [(i, "h", None) for i in dict.fromkeys(horizontal)]
            + [(i, "o", image) for i, image in dict.fromkeys(examples)])
    start = time.time()
    with ThreadPoolExecutor(8) as pool:
        results = list(zip((j[0] for j in jobs), pool.map(make, jobs)))
    ready = {}
    for (i, _, image), (_, r) in zip(jobs, results):
        if isinstance(r, dict):
            ready.setdefault((i, image) if image else i, {}).update(r)
    gone = {i for i, r in results if r is MISSING}
    failed = {i for i, r in results if r is None}
    if len(gone) > max(3, len(jobs) // 10):  # trop pour être vrai : YouTube nous répond mal, on ne retire rien
        print(f"::warning::{len(gone)} vidéos introuvables d'un coup : aucune n'est retirée du site.")
        gone = set()
    if failed:
        print(f"::warning::Vignettes non récupérées, adresses YouTube conservées : {', '.join(sorted(failed))}")
    weight = sum(f.stat().st_size for f in OUT.iterdir()) / 1e6
    print(f"Vignettes : {len(ready)} vidéos, {weight:.1f} Mo, {time.time() - start:.0f} s"
          + (f" ; plus sur YouTube : {', '.join(sorted(gone))}" if gone else ""))
    return ready, gone
