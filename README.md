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

## Une page par Short (l’actu)

- Chaque Short de la chaîne a sa page : `relaispopulaire.fr/actu/<adresse>.html`, et
  `relaispopulaire.fr/actu/` présente les 14 derniers. Les pages se créent toutes seules, dans
  l’heure qui suit la publication sur YouTube, et restent en ligne ensuite (un lien partagé ne
  casse pas).
- Une page contient le titre, la date, le lecteur et la **description YouTube** du Short. Un Short
  sans description donne une page sans texte : pour qu’elle compte sur Google, écrire deux ou
  trois phrases de description sur YouTube (qui, où, quand, quoi). La page se met à jour dans
  l’heure, tant que le Short fait partie des 15 derniers.
- Google se voit proposer les 14 derniers Shorts, plus tous ceux dont la description fait au
  moins 120 caractères. Les autres pages restent accessibles mais ne lui sont pas proposées.
- L’adresse d’une page ne change plus, même si le titre change sur YouTube (`slug` dans
  `src/data/latest.json`). Le titre affiché suit YouTube, ou `src/data/videos.json`, rubrique
  `titles`, pour un titre retravaillé.
- Un Short supprimé de YouTube parmi les 15 derniers perd sa page automatiquement. Pour un plus
  ancien, retirer son bloc de `src/data/latest.json`, rubrique `shorts`.
- Les vidéos longues peuvent avoir leur page de la même façon (`relaispopulaire.fr/video/…`,
  avec sommaire cliquable) : c’est prêt mais désactivé. Pour l’activer, mettre `"long": true`
  dans `src/data/site.json`, rubrique `video_pages`.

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
