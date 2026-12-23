#!/usr/bin/env python3
"""Prépare la liste des pages à signaler aux moteurs de recherche (IndexNow).

IndexNow prévient Bing (et les moteurs qui s'appuient sur lui) dès qu'une page
change, au lieu d'attendre leur prochain passage. La clé est publique : elle est
dans src/data/site.json et publiée à la racine du site (<clé>.txt).

Usage : python indexnow.py <dossier du site construit> [--all]
- sans option : seulement les pages modifiées ces deux derniers jours d'après le
  sitemap (nouvelles vidéos) ;
- --all : toutes les pages du sitemap (après une modification du site).

Écrit « key » et « urls » dans $GITHUB_OUTPUT ; l'envoi se fait dans
.github/workflows/site.yml, une fois le site en ligne.
"""
import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE = json.loads((ROOT / "src" / "data" / "site.json").read_text(encoding="utf-8"))


def main():
    out_dir = Path(sys.argv[1])
    everything = "--all" in sys.argv[2:]
    key = SITE.get("indexnow_key", "")
    xml = (out_dir / "sitemap.xml").read_text(encoding="utf-8")
    pages = re.findall(r"<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>", xml)
    newest = max((d for _, d in pages), default="")
    since = (date.fromisoformat(newest) - timedelta(days=1)).isoformat() if newest else ""
    urls = [u for u, d in pages if everything or d >= since]
    if not (out_dir / f"{key}.txt").exists():
        key, urls = "", []  # pas de clé publiée : rien à signaler
    print(f"IndexNow : {len(urls)} page(s) à signaler.")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write(f"key={key}\n")
            fh.write(f"urls={json.dumps(urls[:500], separators=(',', ':'))}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
