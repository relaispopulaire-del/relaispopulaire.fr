# relaispopulaire.fr

Site de Relais Populaire Média, publié sur GitHub Pages.

## Comment ça marche

- Les pages sont générées à partir des sources du dossier `src/` :
  - `src/templates/` : les gabarits des pages ;
  - `src/static/` : styles, scripts, polices et images ;
  - `src/data/site.json` : informations générales, chiffres des réseaux, mentions légales ;
  - `src/data/videos.json` : sélection de vidéos, titres retravaillés ;
  - `src/data/latest.json` : derniers Shorts et vidéos longues (mis à jour automatiquement).
- Le fichier `.github/workflows/site.yml` reconstruit et republie le site :
  - à chaque modification du dépôt ;
  - toutes les heures, en allant chercher les nouveaux Shorts et vidéos de la chaîne
    YouTube @Relaispopulaire (flux publics, aucune clé nécessaire). Le site n'est
    republié que s'il y a du nouveau.

## Modifier quelque chose

- Les chiffres (abonnés, vues) : `src/data/site.json`, rubrique `audience`.
- Les mentions légales : `src/data/site.json`, rubrique `legal`, puis `"declared": true`
  une fois l'association déclarée.
- Le titre d'une vidéo sur le site : `src/data/videos.json`, rubrique `titles`.

## Une page par vidéo longue

- Chaque vidéo longue de la chaîne a sa page : `relaispopulaire.fr/video/<adresse>.html`, et
  `relaispopulaire.fr/video/` les liste toutes. Elles se créent toutes seules, dans l’heure qui
  suit la publication sur YouTube.
- Le texte de la page est la **description YouTube** de la vidéo : pour corriger ou compléter une
  page, modifier la description sur YouTube. Les lignes du type `00:38 Titre` deviennent le
  sommaire cliquable ; les lignes de hashtags ne sont pas reprises.
- Une vidéo dont la description fait moins de 120 caractères n’a pas de page (elle garde son lien
  vers YouTube) : il suffit d’étoffer la description pour qu’elle en ait une.
- L’adresse d’une page ne change plus, même si le titre change sur YouTube (`slug` dans
  `src/data/latest.json`). Le titre affiché, lui, suit YouTube, ou `src/data/videos.json`,
  rubrique `titles`.
- Une vidéo supprimée de YouTube parmi les 15 dernières perd sa page automatiquement. Pour une
  vidéo plus ancienne, retirer son bloc de `src/data/latest.json`, rubrique `long`.

## Référencement (Google, Bing, assistants IA)

- Titre et description de chaque page (ce que Google affiche) : `build.py`, liste `PAGES`.
- Données structurées (schema.org : le média, chaque page, le fil d’Ariane, les services) :
  `build.py`, fonction `jsonld`. Les services de la page Collaborer sont dans `SERVICES`.
- Codes de validation Google Search Console et Bing Webmaster Tools : `src/data/site.json`,
  rubrique `verification`. Coller le code, publier, puis cliquer sur « Valider » chez Google ou Bing.
- `sitemap.xml`, `robots.txt` et `llms.txt` (fiche du média pour les assistants IA) sont
  générés à chaque construction.
- IndexNow : à chaque publication, les pages mises à jour sont signalées à Bing et aux moteurs
  associés (`indexnow.py` ; clé publique `indexnow_key` dans `site.json`).

## Construire en local

```
pip install -r requirements.txt
npm ci
python3 youtube.py      # facultatif : récupère les dernières vidéos
python3 build.py        # génère dist/
python3 flat.py _site   # version publiée sur GitHub Pages
```

## Galeries photo clients

- Chaque galerie est un dossier `src/galerie/<adresse>/` : `index.html` (copie de
  `src/galerie/_modele/index.html`), `data.json` (titre, date, texte, liste des photos),
  `thumb/` et `web/` (aperçus). Les fichiers originaux sont sur la branche
  `galerie-originaux`, dans `<adresse>/`.
- Les galeries ne sont pas listées sur le site ni indexées (`robots.txt` exclut `/galerie/`).
- Gestion (créer une galerie, ajouter ou supprimer des photos) : **relaispopulaire.fr/galerie/admin/**,
  avec une clé d’accès GitHub personnelle (« fine-grained token », dépôt `relaispopulaire.fr`,
  permission Contents : Read and write). Chaque changement est republié en 2 à 3 minutes.
