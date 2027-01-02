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

## Vignettes des vidéos

- `vignettes.py` récupère chez YouTube l’image de chaque vidéo affichée, l’allège (WebP, plusieurs
  largeurs) et la publie dans `relaispopulaire.fr/vignettes/`. Tout se fait à chaque construction
  du site, rien n’est à préparer à la main. Une page d’accueil pèse ainsi environ 0,6 Mo sur
  téléphone, au lieu de 2,6 Mo avec les images de YouTube.
- Si YouTube ne répond pas, la vidéo garde l’image hébergée par YouTube et le site se construit
  quand même.
- Une vidéo de la sélection (`src/data/videos.json`) supprimée ou passée en privé sur YouTube
  n’est plus affichée ; elle revient toute seule si elle redevient publique.

## Nombre de visites

- Le compteur est GoatCounter, sans cookie : **relaispopulaire.goatcounter.com** (compte à l’adresse
  e-mail du média). Il donne les visites par jour, les pages les plus lues et une partie des sources.
- Le nom du compte est dans `src/data/site.json`, `goatcounter`. Vide : plus aucun compteur, et la
  page Confidentialité s’adapte toute seule.
- Pour ne pas compter ses propres visites : page Confidentialité du site, bouton « Ne pas compter
  mes visites », sur chaque appareil. Les galeries clients ne sont pas comptées.

## Modifier quelque chose

- Les chiffres (abonnés, vues) : `src/data/site.json`, rubrique `audience`. Les vues par réseau
  (`views`) sont des chiffres mesurés ; `views_period` dit sur quelle durée. Le total de vues par an
  est une estimation, affichée comme telle : rubrique `stats`, `views_year`.
- Le numéro WhatsApp (boutons des pages Contact et Collaborer, pied de page, envoi du formulaire) :
  `src/data/site.json`, `whatsapp` (format international sans « + » : `596696…`) et
  `whatsapp_label` (le numéro tel qu’il s’affiche). Sans `whatsapp`, les boutons disparaissent.
- Les mentions légales : `src/data/site.json`, rubrique `legal`, puis `"declared": true`
  une fois l'association déclarée.
- Le titre d'une vidéo sur le site : `src/data/videos.json`, rubrique `titles`.

## Une page par Short (l’actu)

- Chaque Short de la chaîne a sa page : `relaispopulaire.fr/actu/<adresse>.html`, et
  `relaispopulaire.fr/actu/` présente les 14 derniers. Les pages se créent toutes seules, dans
  l’heure qui suit la publication sur YouTube, et restent en ligne ensuite (un lien partagé ne
  casse pas).
- Une page contient le titre, la date, le lecteur et un texte : l’**article** du Short s’il en a
  un (voir « Un article par Short, et par enquête »), sinon sa **description YouTube**. Un Short sans article ni
  description donne une page sans texte : pour qu’elle compte sur Google, écrire son article, ou
  au moins deux ou trois phrases de description sur YouTube (qui, où, quand, quoi).
- Google se voit proposer les 14 derniers Shorts, plus tous ceux dont la description fait au
  moins 120 caractères. Les autres pages restent accessibles mais ne lui sont pas proposées.
- L’adresse d’une page ne change plus, même si le titre change sur YouTube (`slug` dans
  `src/data/latest.json`). Le titre affiché suit YouTube, ou `src/data/videos.json`, rubrique
  `titles`, pour un titre retravaillé.
- Un Short supprimé de YouTube parmi les 15 derniers perd sa page automatiquement. Pour un plus
  ancien, retirer son bloc de `src/data/latest.json`, rubrique `shorts`.
- Les vidéos longues ont leur page de la même façon (`relaispopulaire.fr/video/…`, avec sommaire
  cliquable quand la description YouTube contient des repères « 00:38 Titre ») : le texte de la
  page est son article ou, à défaut, la description YouTube sans les hashtags. Une vidéo sans
  article ni description (moins de 120 caractères) n’a pas de page. Sans article, le titre et le
  résumé montrés par Google se règlent dans `src/data/videos.json`, rubriques `titles` et `resumes` :
  y mettre les mots que les gens cherchent (qui, quoi, où). Pour tout désactiver : `"long": false` dans
  `src/data/site.json`, rubrique `video_pages`.
- Pour garder une vidéo longue sans page tant que son texte n’est pas au point (vidéo réalisée
  pour un client à signaler comme partenariat, description à corriger sur YouTube) : ajouter son
  identifiant YouTube à `long_skip`, même rubrique. L’en retirer quand c’est réglé.

## Un article par Short, et par enquête

- Le texte d’une page vient d’un fichier `src/articles/<adresse>.md`, un par vidéo : Short (page
  `/actu/…`) ou vidéo longue (page `/video/…`). Sans fichier, la page affiche la description YouTube.
- En tête du fichier, entre deux lignes `---` : `id` (l’identifiant YouTube de la vidéo), `titre`
  (le titre de la page : il remplace celui de YouTube partout sur le site), `description` (le
  résumé affiché par Google, 160 caractères au plus), `themes` (séparés par des virgules), `photo`
  (ce que montre la photo de la page, en une phrase de 60 à 130 caractères : c’est le texte que
  lisent Google et les personnes aveugles ; ne nommer que les personnes identifiées) et `maj` (date
  de mise à jour, AAAA-MM-JJ). En option, `image: plan` : la liste de l’actu et l’aperçu des
  liens partagés (WhatsApp, Facebook…) montrent alors la même image que la page du Short, au lieu de
  sa couverture YouTube (utile quand la couverture montre quelqu’un d’autre que la personne citée
  dans le titre).
- Ensuite, le texte. Le premier paragraphe est le chapeau. `## ` ouvre un intertitre, `- ` une
  ligne de liste, `> Quand : …` une ligne de l’encadré « en bref ». `**gras**`, `*italique*`,
  `[texte](https://…)` pour un lien, `[texte](@identifiant YouTube)` pour un lien vers l’article
  d’un autre Short. Les espaces avant `: ; ! ?` et dans les guillemets se règlent tout seuls.
- Pour corriger un article : ouvrir le fichier sur GitHub, cliquer sur le crayon, modifier,
  enregistrer. Le site se met à jour en quelques minutes.
- Un Short qui a son article reste proposé à Google quand il n’est plus parmi les 14 derniers, et
  reste listé sur `relaispopulaire.fr/actu/`, rubrique « Les articles précédents ».
- Les noms et fonctions viennent des bandeaux des vidéos ; le reste, de ce qui est dit à l’image.
  Ne rien ajouter qui ne soit ni dans la vidéo ni vérifié ailleurs.

## Les pages d'offres (relaispopulaire.fr/offres/)

- Tout est dans `src/data/offres.json` : textes, vidéos, détails. Une page par offre
  (`/offres/<slug>.html`) et `/offres/` qui les présente toutes.
- **Aucun prix sur le site, ni dans ce dépôt** (il est public) : le visiteur demande un devis, et la
  proposition de prix part par e-mail. Les prix se changent dans l'envoi automatique (voir plus bas).
- Principe : épuré et animé. Un titre, une image forte qui raconte l'offre (la boule verte du logo y fait
  un voyage pendant qu'un nombre monte), deux boutons (« Demander un devis », « Réserver un appel »), puis
  les vidéos qui défilent. Tout le reste est replié dans « Les détails ».
- `"visible": false` : les pages sont en ligne mais cachées (absentes du menu, du plan du site et de
  Google, avec la mention « Page en préparation » en bas). `true` : elles s'ouvrent au public, avec
  l'entrée « Offres » dans le menu, la liste sur la page Collaborer et le bouton sur l'accueil.
- **Envoi automatique des devis** : `devis.envoi` reçoit l'adresse du script Google (elle finit par
  `/exec`). Le script vit dans la feuille Google « Demandes de devis » du compte Gmail de Relais Populaire
  (Extensions > Apps Script) : il envoie la proposition au visiteur, prévient l'équipe et note la demande
  dans la feuille. Tant que `devis.envoi` vaut `null`, la demande part par WhatsApp ou par e-mail.
- **Ouverture animée** : `recit`, une ligne par scène (`[scène, texte]`). Scènes dessinées dans
  `partials/recit.html` : `camera`, `cadrage`, `montage`, `boutique`, `telephone`, `reseaux`, `foule` (un
  point pour mille abonnés), `courbe` et `compteur` (nombre d'abonnés), `annee` (douze mois), `carte` (le
  tour des 34 communes, `partials/martinique.html`). `suite` : l'image continue, seul un texte s'ajoute.
- **Petit dessin** de la liste et de « Nos autres offres » : `dessin` (`boutique`, `camera`, `courbe`,
  `annee` ou `carte`).
- **Téléphone réglé sans animations** (ou en économie de batterie) : tout s'affiche en simple fondu, et un
  bouton « Voir l'animation » apparaît sous les deux autres.
- **Vidéos de la bande** : la liste `videos` donne à chacune son titre, ses images (`oar1`, `oar2`,
  `oar3` : trois plans ; `oardefault` : sa couverture), et si on les connaît :
  `"instagram": "https://www.instagram.com/reel/…/"` (la carte ouvre alors Instagram) et
  `"vues": 82800` (affiché « 82,8 K » sur la carte). Sans lien Instagram, elle s'ouvre dans le lecteur du site.
- **Liens de campagne** : ajouter `?campaign=` et un mot, par exemple
  `relaispopulaire.fr/offres/formation?campaign=linkedin`. Le mot s'ajoute à la demande du client
  (« Vu via : linkedin »). Aucun cookie.
- **Suivre la campagne** : GoatCounter compte les visites de chaque page, par campagne, puis les fiches
  ouvertes et les demandes envoyées (`devis-ouvert/formation`, `devis-envoye/formation`,
  `appel-ouvert/formation`, `appel-envoye/formation`).
- Liens qui ouvrent directement une demande : `#devis` ou `#appel` au bout de l'adresse.

## Référencement (Google, Bing, assistants IA)

- Titre et description de chaque page (ce que Google affiche) : `build.py`, liste `PAGES`.
- Données structurées (schema.org : le média, chaque page, le fil d’Ariane, les services) :
  `build.py`, fonction `jsonld`. Les services de la page Collaborer sont dans `SERVICES`.
- Descriptions des photos (texte alternatif) : `photo` en tête de chaque article de Short, et
  `src/data/videos.json`, rubrique `photos`, pour les vidéos longues (identifiant YouTube : ce que
  montre la miniature). À défaut, c’est le titre. Dans les listes, les vignettes ont une description
  vide exprès : le titre est écrit juste à côté, un lecteur d’écran le lirait deux fois.
- Codes de validation Google Search Console et Bing Webmaster Tools : `src/data/site.json`,
  rubrique `verification`. Coller le code, publier, puis cliquer sur « Valider » chez Google ou Bing.
- `sitemap.xml`, `flux.xml`, `robots.txt` et `llms.txt` (fiche du média pour les assistants IA) sont
  générés à chaque construction. Le plan du site décrit la vidéo de chaque page et signale à Google
  Actualités les articles des deux derniers jours. `flux.xml` est le flux RSS des 30 derniers
  articles et enquêtes.
- IndexNow : à chaque publication, les pages mises à jour sont signalées à Bing et aux moteurs
  associés (`indexnow.py` ; clé publique `indexnow_key` dans `site.json`).

## Construire en local

```
pip install -r requirements.txt
npm ci
python3 youtube.py      # facultatif : récupère les dernières vidéos
python3 build.py        # génère dist/ (RPM_VIGNETTES=off pour construire sans réseau)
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
