# Dashboard Running - Consignes de projet

## Méthode primordiale — Scraping pages de résultats

### RÈGLE ABSOLUE pour toute recherche de données :
Quand une URL de page de résultats est disponible (API ou page web), TOUJOURS scraper directement pour calculer les 4D :

1. **FINISHERS** : compter le nombre total de lignes dans le classement général (hors virtual, hors distances > 42.195km)
2. **TEMPS MOYEN** : calculer la moyenne des temps officiels de TOUS les finishers
3. **CHRONO VAINQUEUR HOMME** : premier temps homme dans le classement
4. **CHRONO VAINQUEUR FEMME** : premier temps femme dans le classement

### Priorité des sources (dans l'ordre) :
1. API JSON directe (Sporthive, Tracx, TimeTo...) → extraire classificationsCount + résultats
2. URL page de résultats fournie par l'utilisateur → scraper avec requests + BeautifulSoup/regex
3. web_search "{nom événement} résultats {année}" → premier lien = page officielle → scraper
4. Wikipedia / presse → en dernier recours seulement

### Pattern de scraping standard :
```python
import requests, re
from bs4 import BeautifulSoup

def scrape_results(url):
    resp = requests.get(url, headers={
        "User-Agent": "Mozilla/5.0",
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8"
    }, timeout=30)

    # Chercher le total dans la page
    patterns = [
        r'(\d[\d\s,\.]+)\s*(finishers|participants|classés|arrivants|coureurs)',
        r'total[^\d]*(\d[\d\s,\.]+)',
        r'"total"\s*:\s*(\d+)',
        r'"count"\s*:\s*(\d+)',
        r'(\d+)\s*résultats',
        r'classificationsCount["\s:]+(\d+)',
    ]
    for p in patterns:
        m = re.search(p, resp.text, re.IGNORECASE)
        if m:
            val = int(re.sub(r'[\s,\.]', '', m.group(1)))
            if val > 100:
                return val

    # Si pas de total → compter les lignes résultats
    soup = BeautifulSoup(resp.text, 'html.parser')
    rows = soup.select('table tbody tr, .result-row, .runner-row')
    if len(rows) > 100:
        return len(rows)
    return None
```

### Pour les APIs JSON (pattern standard) :
```python
# Chercher l'API sous-jacente dans le HTML
api_patterns = [
    r'"apiUrl"\s*:\s*"([^"]+)"',
    r'fetch\(["\']([^"\']+/results[^"\']*)["\']',
    r'axios\.get\(["\']([^"\']+)["\']',
]
# Puis appeler l'API directement
```

### Règle anti-estimation :
- Jamais utiliser un chiffre mentionné dans un article de presse sans vérifier la source officielle
- Toujours préférer le compte exact des lignes du classement officiel
- Rejeter tout chiffre rond (% 500 == 0)

### Ordre de fallback OBLIGATOIRE pour scraping :

1. **requests + BeautifulSoup** (HTML statique)
   → Si échec ou page vide :

2. **Chercher l'API JSON sous-jacente dans le HTML**
   (Network calls, fetch(), axios, XHR patterns)
   → appeler l'API directement avec requests
   → Si échec :

3. **Playwright (OBLIGATOIRE si JS-rendered)**
   NE JAMAIS demander la permission — lancer directement :
   ```python
   from playwright.sync_api import sync_playwright
   with sync_playwright() as p:
       browser = p.chromium.launch(headless=True)
       page = browser.new_page()
       # Intercepter les appels réseau pour trouver l'API
       page.on("request", lambda req: print(req.url) if "api" in req.url.lower() else None)
       page.goto(url, wait_until="networkidle")
       content = page.content()
       browser.close()
   ```
   Installer si nécessaire :
   ```bash
   pip install playwright --break-system-packages
   playwright install chromium
   ```

4. **Si Playwright échoue** → web_search + web_fetch sur page officielle alternative

5. **En dernier recours seulement** → presse/articles

**RÈGLE** : Ne jamais s'arrêter sur un échec de scraping sans avoir essayé TOUTES les méthodes dans l'ordre. Ne jamais demander la permission pour utiliser Playwright.

## Architecture des donnees

### Source de verite pour le dashboard
`generate_dashboard.py` utilise **SQLite en priorite** si `datapace.db` existe, sinon les fichiers Excel.
- Si `datapace.db` existe → lit depuis SQLite (tables `events`, `finishers`, `winners`, `avg_times`)
- Sinon → lit depuis les fichiers Excel

### Ou sont stockes les noms d'evenements (TOUS a modifier lors d'un renommage)
1. **`datapace.db`** (SQLite) : table `events` colonne `name` — **SOURCE PRIMAIRE du dashboard**. Les tables `finishers`, `winners`, `avg_times` referencent par `event_id` (FK).
2. **`Suivi_Finishers_Monde_10k_-_21k_-_42k_HISTORIQUE.xlsx`** : onglet ALL, colonne D (Race)
3. **`Chronos_Vainqueurs.xlsx`** : colonne Race (genere par `create_chronos.py`, verifier aussi le .py)
4. **`_event_list.json`** : liste plate des noms d'evenements
5. **`event_websites.json`** : cles = noms d'evenements
6. **`sponsoring_data.json`** : champ `event` dans chaque entree
7. **`scraped_partners.json`** : champ `event`
8. **`compile_websites.py`** : appels `add("NomEvenement", ...)`
9. **`_scrape_queue.json`** : champ `event`

### Ou sont stockees les donnees de finishers
1. **`datapace.db`** : table `finishers` (event_id, year, count, source)
2. **`Suivi_Finishers_Monde_10k_-_21k_-_42k_HISTORIQUE.xlsx`** : onglet ALL (colonnes annees 2000-2026), onglet BIGGEST EVENTS
3. **`avg_times_sporthive.json`** : temps moyens calcules depuis APIs

### Ou sont stockes les temps vainqueurs
1. **`datapace.db`** : table `winners` (event_id, year, men_time, women_time)
2. **`Chronos_Vainqueurs.xlsx`** : genere par `create_chronos.py` (donnees en dur dans le script)

### Ou sont stockes les temps moyens
1. **`datapace.db`** : table `avg_times`
2. **`Temps_moyen_semi-marathon.xlsx`** : multi-feuilles par annee
3. **`Temps_moyen_par_marathon_{2024,2025,2026}.xlsx`** : une feuille par annee
4. **`avg_times_sporthive.json`** : temps moyens calcules depuis APIs (Sporthive + Tracx)

### Fichiers principaux

- `generate_dashboard.py` : Generateur du dashboard HTML (lit SQLite ou Excel + JSON)
- `datapace.db` : Base SQLite (source primaire si presente)
- `Suivi_Finishers_Monde_10k_-_21k_-_42k_HISTORIQUE.xlsx` : Donnees finishers (onglet ALL + BIGGEST EVENTS)
- `Chronos_Vainqueurs.xlsx` : Temps vainqueurs H/F (genere par `create_chronos.py`)
- `Temps_moyen_semi-marathon.xlsx` : Temps moyens semi (multi-feuilles par annee)
- `Temps_moyen_par_marathon_{2024,2025,2026}.xlsx` : Temps moyens marathon
- `avg_times_sporthive.json` : Temps moyens calcules depuis APIs (Sporthive + Tracx)
- `datapace_dashboard.html` : Dashboard genere (ouvrir dans navigateur)

## L'onglet BIGGEST EVENTS n'est PLUS lu

`BIGGEST EVENTS` agrege par **evenement** — la somme de toutes ses distances —
alors que le dashboard raisonne par couple **(epreuve, distance)**. Les deux
onglets ne sont donc pas comparables, et leurs ecarts ne sont pas des erreurs :
Amsterdam 2025 y valait 44 578 contre 23 326 dans ALL, Run in Lyon 32 767
(= 2^15 - 1, un artefact) contre 5 145.

`load_biggest()` n'est plus appele : `biggest` vaut `[]`. Aucune regression, la
constante `BIGGEST` etait injectee dans le HTML mais **jamais lue cote JS** —
l'onglet Top Evenements filtre `RAW`, donc `ALL`. **ALL est la source unique.**

**Piege lors d'une recuperation depuis BIGGEST EVENTS** : ne pas se fier au
nombre de distances portees par un nom. Un meme evenement peut exister sous
plusieurs noms dans ALL (« NN CPC Loop Den Haag - Half Marathon »,
« ... - 10 KM Loop », « NN CPC Loop Den Haag »), si bien qu'un nom parait
mono-distance alors que la valeur de BIGGEST est un total d'evenement. C'est
ainsi que 47 641 a failli etre ecrit sur un 5 km.

### Onglets 10K / 21K / 42K : miroirs de ALL, jamais une source
Aucun script ne les lit (`generate_dashboard.py` et `migrate_to_db.py` ne lisent
que ALL). Ils sont conserves pour offrir une vue par distance quand on ouvre le
fichier a la main, **mais ne font jamais autorite**.

Livres a eux-memes ils derivent : 49 divergences avec ALL et 768 cellules
manquantes avaient ete constatees. Ils sont desormais regeneres depuis ALL :

    python sync_onglets_distance.py

**A relancer apres toute modification des finishers.** Ne jamais y ecrire
directement, ne jamais y lire une valeur pour la reinjecter ailleurs.

## Onglet Tableau : « A venir » vs tiret

Une cellule vide de l'annee en cours a deux sens tres differents, que le tiret
confondait :
- **l'epreuve n'a pas encore eu lieu** -> « A venir », en bleu italique
  (#3B82F6), avec le mois de l'edition en infobulle ;
- **la donnee manque** -> tiret, comme avant.

Le depart se fait sur la colonne « Période » de l'Excel : `aVenir(r, y)` rend le
mois si l'annee est l'annee courante et que le mois est **posterieur** au mois
en cours. Le mois courant est volontairement traite comme deja passe : mieux
vaut afficher un tiret sur une course a venir que masquer un trou de collecte
derriere un « A venir ».

**Date exacte quand elle est connue** (`event_dates.json`, genere par
`maj_dates_editions.py`, rafraichi chaque semaine par le cron) : la cellule
affiche « 29 nov. » au lieu de « A venir », et la date tranche le mois en
cours. Une edition deja courue sans donnee garde son tiret, avec l'infobulle
« Courue le … — donnees a collecter ». Sans date, retour a la regle du mois.
Sources : calendrier World Athletics (route, annee entiere), puis flux AIMS
(seuil 0,70), rapproches par `rapprochement.py`. **Garde-fou** : une date a
plus d'un mois de la Periode est refusee (liste `rejets` du fichier : c'est
la que se lisent les faux rapprochements). Une course non rapprochee herite de
la date d'une autre course de son evenement si le mois coincide
(`source: evenement`). 13 novembre : 500 lignes datees sur 1 938 (299 WA,
7 AIMS, 194 par heritage), 43 rejets. Une date fausse se corrige dans
`event_aliases.json` — un alias `{"evenement": null}` declare une course
exterieure **non suivie** (JTBC Seoul Marathon, adidas Stockholm Half...).

## Onglet Sponsoring : categorisation des marques

`sponsoring_data.json` porte un `sector` libre par marque ; `_spSectorMap` dans
`generate_dashboard.py` le traduit en categorie affichee. **Tout secteur absent
du map tombe silencieusement dans « Services »** — c'est la source de presque
toutes les mauvaises categorisations. Verifier le seau Services apres chaque
ajout de marque.

**Normalisation des accents** : `_spNormSec()` utilise `normalize('NFD')`, qui
retire tous les diacritiques. L'ancienne version ne remplacait que `é è ê à â`,
si bien que « Énergie/Pétrole », « Hygiène/Santé » ou « Médias » n'etaient pas
reconnus et finissaient en Services.

**Rangs** : Title partner = `title` ; Main / Hoofd / Haupt partner = `major`
(Copenhague, Bruggenloop) ; Official = `official` ; le reste = `partner`. Un
nom d'epreuve qui contient la marque vaut `title`. Le champ facultatif `source`
porte l'URL qui prouve le partenariat.

**Annees : ne jamais recopier une page « partenaires » sans la dater.** Apres
une edition, le site passe a l'edition suivante. Verifier que le logo etait en
ligne avant la course (date dans l'URL ou `Last-Modified`) ou trouver une
annonce ; sinon ne pas ecrire. Releve du 17 decembre 2026 : 87 partenaires
restent ecartes faute de preuve.

**Doublons de casse** : une marque ecrite differemment dans `partnerships` et
dans `brands` (« HOKA » vs « Hoka ») apparait deux fois, et la variante absente
de `brands` n'a pas de secteur, donc atterrit en Services. `generate_dashboard.py`
les signale au generation : **VALIDATION Sponsors doit afficher OK**.

**Doublons de partenariat** : un meme triplet (marque, evenement, type) ne doit
apparaitre qu'une fois dans `partnerships`, sinon la fiche de marque affiche la
ligne deux fois. Controle :

    (brand, event, type) en double -> fusionner en une entree, annees unies

**Espaces parasites dans les noms d'epreuve** : tabulation en tete, espace en
fin, espace insecable `\xa0`. Ils cassent les rapprochements entre l'Excel,
`sponsoring_data.json`, `avg_times_sporthive.json`, `event_countries.json` et
`create_chronos.py`. Toujours `.replace('\xa0',' ').strip()` a l'ecriture, et
verifier les cinq fichiers ensemble — nettoyer un seul cote **casse** le
rapprochement au lieu de le reparer.

**Categorie Collectivites** (#A78BFA) : villes, communes, regions et entites
publiques. Secteurs rattaches : `Collectivite`, `Transport public`,
`Energie/Services publics`. Ne pas y mettre `Institutionnel`, qui couvre des
associations professionnelles et non des collectivites.

## Notifications du dashboard

`update_log.json` alimente les notifications affichees sur le dashboard. Il est
alimente par **`update_log.py`**, source unique : `auto_update_4d.py` l'importe,
et `update_finishers.py` l'appelle a chaque cellule ecrite.

**Regle** : tout ajout de donnee doit produire une notification, qu'il vienne de
l'Update 4D ou d'un ajout manuel. Pour un ajout manuel de chronos ou de temps
moyen (que `update_finishers.py` ne couvre pas) :

    python update_log.py "Nom de l'epreuve" --date 2026-08-30 \
        --finishers 36259 --men 2:04:42 --women 2:18:31 --avg 4:13:24

**Regroupement en lots** : les entrees d'un meme run partagent un horodatage
proche (fenetre de 10 min). Au-dela de **10 entrees**, le dashboard affiche un
resume unique — « N courses mises a jour » avec le nombre de courses par type de
donnee — au lieu d'une notification par epreuve, qui serait illisible sur un gros
rattrapage. En dessous du seuil, une notification par epreuve comme avant.
`MAX_ENTREES` vaut 200 dans `update_log.py` : un gros rattrapage doit tenir
entier dans le journal, sinon les comptes du resume sont faux.

La notification a une **taille fixe** (320 px de large, hauteurs reservees pour
le titre et la zone de donnees, barre de navigation toujours rendue). Ne pas
reintroduire de `max-width` ni de bloc conditionnel : la boite changeait de
taille selon le nombre de donnees et la longueur du nom.

## Style de reponse

Reponses courtes, a l'essentiel. Trois choses seulement :
1. **ce qui est commite** (valeurs ecrites, correctifs)
2. **ce qui est rejete** et pourquoi (source non fiable, chiffre rond, doublon)
3. **ce qui demande un arbitrage** de l'utilisateur

Pas de recapitulatif de contexte, pas de reformulation de ce qui vient d'etre
dit, pas de tableau quand une ligne suffit. Economiser les tokens : la session
a une limite de 5 h.

## PRIORITE DE COLLECTE : les courses labellisees World Athletics

Demande de l'utilisateur (13 novembre 2026), a garder en tete : le reglement
des labels (C1.6, regle 17.2) **oblige chaque course labellisee a publier ses
resultats officiels sur son site**, en anglais pour les Gold et Platinum.
Leurs resultats sont donc publics par principe : ce sont les cibles
prioritaires de l'Update 4D, du backfill et des fetchers a ecrire, et la
liste de reference pour choisir les evenements a ajouter
(`labellisees_non_suivies` dans `event_labels.json`). Un echec de collecte
sur une course labellisee merite d'etre creuse plus loin qu'ailleurs.

## PRIORITE ABSOLUE : les finishers

Le nombre de finishers est **la donnee principale du dashboard**. Les trois
autres dimensions du 4D (temps moyen, chrono vainqueur H, chrono vainqueur F)
sont des complements.

**Regle** : un fetcher ne doit JAMAIS renvoyer `None` parce qu'une donnee
secondaire manque. Si le nombre de finishers est connu, il doit remonter, avec
`avg_time` / `winner_men` / `winner_women` a `None` et `confidence: "medium"`.

Cette regle n'etait respectee par aucun des quatre fetchers concernes :

| Fetcher | Ce qui faisait tout perdre | Etat |
|---|---|---|
| sporthive | absence de `raceStatistics.averageSpeedInKmh` | corrige |
| chronorace | chronos illisibles, alors que `Count` donnait le total | corrige |
| timeto (`compute_4d_from_results`) | aucun temps parsable dans les resultats | corrige |
| mikatiming | (deja tolerant : renvoie des que l'un des trois existe) | OK |

**Seule exception legitime** : quand le nombre disponible n'est pas attribuable
a la distance demandee — cas RTRT, ou `/events/{code}` ne donne qu'un total
d'epreuve melangeant semi et 10K. La, renvoyer `None` est correct : ce n'est pas
une donnee secondaire manquante, c'est une donnee fausse pour la cellule visee.
Voir la section suivante.

## Distinction EVENEMENT vs COURSE (piege structurel n°1)

Le dashboard tient **une ligne par couple (epreuve, distance)**. Les APIs, elles,
raisonnent par **evenement** : un seul `event_id` heberge le 10K ET le semi.
Exemple : Great Bristol Run = `GR-BRISTOL-2026`, qui contient un semi (10 768
finishers en 2025) et un 10K (8 486). Ce sont deux epreuves du dashboard.

**Consequence** : tout fetcher qui renvoie un total d'evenement, ou qui choisit
`max(races, key=participants)` (« la plus grosse course »), ecrit le meme
chiffre dans toutes les lignes de la famille. C'est ce qui a corrompu 6
cellules au run #130 : `Great Manchester Run 10KM = 31340` alors que le 10K
faisait 16 778 en 2025, `Great North 10K = 48705` alors qu'il faisait 6 962.

**Regle** : un fetcher ne doit JAMAIS renvoyer un nombre sans avoir identifie la
course correspondant a la distance demandee. En cas d'ambiguite, renvoyer None.

**Outil** : `pick_race_for_distance(races, dist_code, get_distance_m, get_title)`
choisit la course visee — d'abord par la distance chiffree (42195 ±1200,
21097 ±700, 10000 ±450 m), sinon par mots-cles du titre — et renvoie None si
zero ou plusieurs candidats. La distance est transmise aux fetchers qui
declarent un parametre `dist_code` (detection par inspection de signature).

| Fetcher | Recoit la distance | Comment il cible la course |
|---|---|---|
| timeto | oui | `pick_race_for_distance` sur `/events/{id}/races` |
| sporthive | oui | idem, sur `classificationsCount` + `distance` |
| tracx | oui | idem, sur `participant_count` |
| athlinks | oui | parse ligne a ligne la `description` (« 10Km Run -43337 ») |
| rtrt | oui | `/events/{code}/stats`, ventile par tag de course |
| chronorace | non | un contexte `db` par course, pas de melange |
| mikatiming | non | un `event_code` par course (MAL / HML) |
| nyrr | non | un `eventCode` par course |
| baa | non | marathon uniquement |

**Filet de securite** : un meme nombre de finishers attribue a deux couples
(course, distance) dans un meme run est refuse et logge en
`duplicate_count_across_events`.

## Distinction participants vs finishers

### Regle absolue : participants/inscrits ≠ finishers
- **Rejeter systematiquement** les chiffres issus de sources mentionnant "participants", "inscrits", "registered", "entries", "runners took part" SANS confirmer que ce sont des finishers reels ayant franchi la ligne d'arrivee.
- **Accepter uniquement** : "finishers", "classés", "arrivants", "completers", "classified", "ranked", count de lignes dans un classement officiel, `classificationsCount` API.
- **En cas de doute** : ne PAS ecrire la valeur. Laisser la cellule vide est toujours preferable a un chiffre faux.
- **Sources fiables** : pages de resultats officiels (chronometrage), APIs de timing (Sporthive, ChronoRace, NYRR), `services.datasport.com/{year}/lauf/{event}/` (somme des "classés" par categorie).
- **Sources NON fiables pour finishers** : articles de presse ("40 000 participants"), communiques d'inscription, Wikipedia (souvent imprecis sur les counts).

## Epreuves a categories multiples : sommer sans compter deux fois

Quelques epreuves n'ont **pas de classement general unique** : elles publient
une liste par categorie de course. Le dashboard tient une ligne par couple
(epreuve, distance), et pour ces cas-la **le total de l'epreuve est la somme
de ses categories** — c'est une exception assumee, a n'appliquer que sur
arbitrage explicite de l'utilisateur, jamais par defaut.

**Methode, dans cet ordre :**
1. Categorie qui publie un **classement general** (`type: overall` chez
   datasport) -> prendre ce total, et lui seul.
2. Categorie qui n'en publie pas -> sommer ses **classements par categorie
   d'age** (`type: agegroup`), qui partitionnent la categorie sans
   recouvrement.
3. **Ne jamais additionner les classements par genre** (`type: gender`) d'une
   categorie qui a deja un classement general : ce sont les memes coureurs.

**Ce qu'on retire :** les **relais**, qui comptent des equipes et non des
coureurs, comme partout ailleurs dans le dashboard.
**Ce qu'on garde :** les courses enfants, quand l'epreuve les integre a son
programme — a confirmer au cas par cas, leur poids peut etre considerable.

**Cas traite : Course de l'escalade 2025 (Geneve, AUTRE 7,3 km)**
`datasport.com/fr/course/escalade-2025/ranking` — 15 categories. Tout le
decompte est dans le JSON `__NEXT_DATA__` de la page, en une seule requete :
`props.pageProps.response.contests[].lists[]` porte `count.started` et
`count.finished`. Resultat : 50 371 toutes categories, **50 103 hors relais**,
dont 15 380 de courses enfants (31 %).

**Deux pieges, decouverts en traitant l'edition 2023 :**

1. **La liste de categories du leaderboard est incomplete.** Elle n'affiche
   que celles ayant un podium : 69 categories sur les 84 reelles pour
   l'escalade 2023. Manquaient la Marmite, le Walking, les Parents-Enfants et
   le FlexiMix, soit 15 577 arrivants — le premier total calcule, 30 602,
   etait faux de 34 %. **Toujours prendre la liste officielle** :
   `POST /live/ajax/getKatlist` avec `{q:"", racenr:N}` sur l'ancien site,
   ou `response.contests[]` sur le nouveau.
2. **Les classements par affiliation** — Inter-Ecoles, Inter-Clubs,
   Inter-Entreprises, Inter-Familles, Sante Escalade, Groupements divers —
   reclassent des coureurs deja comptes dans leur course. L'API les marque
   `isTeam: true` : **ecarter sur ce drapeau**, pas au jugé. Pour l'escalade
   2023 ils renvoyaient zero ligne, mais le drapeau reste le bon critere.

**Controle de coherence systematique** : pour chaque course ayant a la fois un
classement overall et des categories d'age, verifier que les deux sommes
coincident. Sur l'escalade 2023 les trois courses tombent a zero d'ecart
(7,3 km 7031, 4,8 km 4634, Course du Duc 6278), ce qui a permis d'etablir que
les 184 « Hors categorie » formaient une classification autonome et devaient
donc etre ajoutes.

**Serie reconstituee** : 2023 = 46 369, 2024 = 47 476, 2025 = 50 103, hors
relais dans les trois cas. Le programme change d'une annee a l'autre (le 4,8 km
et la Course du Duc de 2023 disparaissent ensuite), les totaux restent
comparables mais pas leur composition.

**Ancien site datasport (editions anterieures a 2024)** : les editions plus
anciennes ne sont pas sur `/fr/course/{slug}/ranking` mais sur
`/live/ranking/?racenr=N`. Les donnees y transitent par
`POST /live/ajax/ranking` avec un payload chiffre en AES-CBC ; la cle, l'IV,
le token et le mappID sont publies en clair dans le HTML de la page
(`CryptoJS.enc.Base64.parse(...)`). C'est de l'obscurcissement, pas une
authentification. `maxrows=9999` rend toute une categorie en une requete,
`len(data)` donne son nombre d'arrivants.

**robots.txt** : datasport autorise explicitement ClaudeBot, interdit `/api/`
et demande `Crawl-delay: 10`. Les pages de classement et `/live/ajax/` ne sont
pas sous `/api/`, mais espacer les requetes de 10 s.

La valeur precedente, 50 702, venait de `Benchmark_Courses_Monde.xlsx`
(import du 15 avril) dont la colonne « Finisher » ne documente aucune source
primaire. **Un chiffre de ce fichier n'est pas verifie** : il distingue bien
« Part. » de « Finisher », donc il ne confond pas inscrits et arrivants, mais
il ne dit pas d'ou il tient ses comptes.

## Benchmark_Courses_Monde.xlsx : le motif « participants moins 17 % »

**Une partie de la colonne « Finisher » n'est pas un comptage mais une
estimation.** La cellule contient alors une formule de la forme
`=O{n}-O{n}*0.17` : le nombre d'INSCRITS diminue d'un taux d'abandon
forfaitaire de 17 %. Exemple : Great Ethiopan Run, 55 000 inscrits annonces,
« finishers » = 45 650. Aucune source de resultats derriere.

Trois raisons de refuser ces valeurs : le point de depart est un nombre
d'inscrits, c'est presque toujours un chiffre rond (55 000, 20 000, 10 000...),
et le taux de 17 % est applique en bloc sans rapport avec l'epreuve. Le
doublon le plus parlant : Kobe Marathon et Hokkaido Marathon portaient tous
deux 16 600, parce que tous deux partaient de 20 000 inscrits.

**Audit du 23 octobre** : 248 lignes du fichier utilisent ce motif, dont 26
avaient atterri dans le dashboard. Les 26 cellules ont ete videes (Great
Ethiopan Run 45 650, Beijing Marathon 26 560, Guangzhou 21 580, Nocturna del
Guadalquivir 19 090, Kobe et Hokkaido 16 600, The Music Run 14 110, et 19
autres de 12 450 a 830).

**A ne PAS confondre avec les autres formules du fichier**, qui sont
legitimes : ce sont des **sommes de comptes reels** par distance, du type
`=23328+13341+272+2161+7969` pour Amsterdam ou `=SUM(J8:M8)` pour Rio. Seul
le motif `*0.17` est une invention.

**Second defaut de l'import du 15 avril : le total d'evenement ecrit dans
une cellule de distance.** `_benchmark_candidates.json` porte par epreuve un
`finishers_2025` qui est un **total d'evenement**, et une liste `distances`
dont la valeur est tantot un compte, tantot une distance en km (`AUTRE: 2`
pour un 2 km, `15` pour un 15 km), tantot une jauge ronde (`5000`). L'import
a ecrit ce total dans une cellule de distance, la ou la distance n'avait pas
de compte. Signature : la valeur egale `finishers_2025` et depasse la somme
des autres distances de la famille. Kolkata Full Marathon (2377 = 304 + 604 +
1469) et Agra Taj (1343 = 251 + 532 + 560) en sont la preuve arithmetique.

**Audit du 13 novembre** : 46 cellules 2025 portent encore ce total. Les
**15 dont la famille a d'autres distances renseignees** ont ete videes
(lignes AUTRE devenues vides supprimees), journal dans
`logs/fix_totaux_evenement_2026-11-13.json` : Tamarack Ottawa 29 641,
World 25K Kolkata 23 326, Rimi Riga 21 252, City-Bay 16 841, Runaway
Auckland 15 122, Saitama 13 732, Brussels Airport 13 313, Dresden 10KM
11 963, Route du Louvre MARATHON 7 597, Valenciennoises 5KM 6 178, Marathon
de la mer 10KM 5 085, Great 10K 4 566, Bengaluru Midnight MARATHON 2 659,
Kolkata Full 2 377, Agra Taj 1 343. Elles doublaient le total de l'evenement
dans la vue par evenement (Tamarack 56 052 au lieu de 26 411, 4e du top 2025).
Les **31 restantes sont seules dans leur famille** (30 apres l'arbitrage de
Liverpool : SEMI 2025 = 9 959 et non 10 393, le total incluait le 10 Mile) : le total y est la seule
donnee, impossible de prouver qu'il deborde la distance — en attente
d'arbitrage (cf. ARBITRAGES EN ATTENTE).

**Controle avant toute reprise de ce fichier** : ouvrir avec
`openpyxl.load_workbook(..., read_only=True)` — les valeurs lues sont alors
les formules, pas leur resultat — et rejeter toute cellule « Finisher » dont
la formule contient `*0.17`.

## Regles strictes

### Validation permanente (onglet Temps moyen)
- `generate_dashboard.py` execute `validate_data()` apres chaque `load_marathon()`, `load_semi()` et `load_sporthive_avg()`
- La validation detecte : encodage casse (Ã), noms generiques (Marathon, 42.2 KM...), annees residuelles dans les noms, chronos sans zero initial
- **Regle** : apres chaque ajout de donnees dans les fichiers Excel Temps_moyen_*, relancer `python generate_dashboard.py` et verifier qu'aucun avertissement VALIDATION n'apparait avant de pusher
- Les noms invalides sont filtres par `is_invalid_race_name()` et `INVALID_RACE_NAMES`
- L'encodage est corrige iterativement par `fix_encoding()` (cp1252→UTF-8, latin-1→UTF-8, jusqu'a 5 passes)

### Donnees finishers
- **JAMAIS ecraser une cellule deja remplie** dans le fichier Excel finishers. Le script `update_finishers.py` a une protection [SKIP].
- **ZERO tolerance pour les chiffres ronds** (10000, 20000, 30000...). Ce sont des estimations ou des caps d'inscription, pas des finishers exacts.
- **Exclure les finishers VIRTUAL** des comptages. Toujours filtrer "virtual" dans les APIs.
- **Exclure les courses de plus de 42.195km** (pas d'ultras, pas de trail).
- Cellules speciales dans le Excel : `-` = edition annulee, `Elite` = edition elite uniquement, `x` = evenement n'existait pas encore.

### Distances
- `MARATHON` : 42.195km
- `SEMI` : ~21.1km (half marathon)
- `10KM` : 10km
- `AUTRE` : distances non-standard (10 miles, 12K, 15K, etc.)

### Distances non-standard connues (toujours classer en AUTRE)
- Course de l'escalade (Geneve) : 7.3km -> AUTRE (jamais 10KM)
- 20KM de Bruxelles : 20km -> AUTRE
- Baloise Antwerp 10 miles : 10 miles (16.09km) -> AUTRE
- Dam tot Damloop : 10 miles -> AUTRE
- AJ Bell Great South Run : 10 miles -> AUTRE
- Lilac Bloomsday Run : 12km -> AUTRE
- Bay to Breakers : 12km -> AUTRE
- Bolder Boulder 10K : 10km -> 10KM
- Bank of America Shamrock Shuffle (Chicago) : 8km -> AUTRE
- Paris-Versailles La Grande Classique : 16.2km -> AUTRE
- City-Bay Fun Run (Adelaide) : 12km -> AUTRE

Regle : toujours classer ces events dans `AUTRE` meme si le nom
contient un nombre (ex: "10 miles", "20KM") qui pourrait preter
a confusion avec 10KM/SEMI. Le critere est la distance reelle en km.

### Badges evenements
- `WMM` (bleu #38BDF8) : World Marathon Majors (NYC, London, Boston, Sydney, Berlin, Chicago, Tokyo)
- `ASO` (jaune #FCDB00) : Evenements ASO (Paris, Lyon, 10K Paris, Montmartre, Manchester, London Winter Run, ASICS LDNX)
  **Attribution automatique** : `compute_circuits()` donne le badge a toute
  epreuve dont l'organisateur, dans `event_organizers.json`, vaut exactement
  `Amaury Sport Organisation` — en plus des mots-cles de `ASO_KEYWORDS`,
  conserves pour ne rien retirer. Ajouter une epreuve ASO revient donc a
  renseigner son organisateur — **le bon** : le 20km de Paris portait a tort
  « Amaury Sport Organisation » et a recu le badge a la mise en place, retire
  depuis. Seul gain legitime : le Marathon de Bordeaux AG2R LA MONDIALE
  (3 distances).
- `Autre` (violet #9B6FFF) : Tous les autres
- **Labels World Athletics** (`WA PLATINUM` #9AA8BA, `WA GOLD` #D4A017,
  `WA ELITE` #B87333, `WA LABEL` #7C8A9E) : niveau du programme « Label Road
  Races » de la course, par ligne (evenement, distance). Lu dans
  `event_labels.json`, genere par `maj_labels_wa.py` depuis le calendrier
  World Athletics (champ `competitionGroup`) et `rapprochement.py`, rafraichi
  chaque semaine par le cron. Filtre « Circuit » : « Tous les labels WA » ou un
  niveau. « Sans circuit » ignore les labels. 13 novembre 2026 : 339 courses
  labellisees, 188 lignes du dashboard (18 Platinum, 37 Gold, 56 Elite, 77
  Label), 146 labellisees non suivies (liste dans `event_labels.json`).
  Un label errone se corrige dans `event_aliases.json`, jamais a la main
  dans `event_labels.json`.

### Premiere edition
- Marquer `x` dans le Excel pour toutes les annees AVANT la premiere edition d'un evenement
- Dashboard : petite etoile dans la couleur de l'evenement sur la cellule de la premiere edition (uniquement si >= 2000)
- Pas d'etoile pour les evenements crees avant 2000

## APIs decouvertes et exploitees

### 1. Sporthive/MYLAPS (MEILLEURE SOURCE)
**Piege corrige** : le fetcher ne renvoyait un resultat que si
`raceStatistics.averageSpeedInKmh` etait presente. Sans vitesse moyenne il
tombait jusqu'au `return None` final et **perdait aussi les finishers**, pourtant
deja lus dans `classificationsCount`. Les finishers sont la donnee principale :
ils sont desormais renvoyes meme sans temps moyen.

- **API** : `https://eventresults-api.speedhive.com/sporthive/events/{eventId}/races`
- **Auth** : Aucune
- **Donnees** : `classificationsCount` = finishers, `raceStatistics.averageSpeedInKmh` = vitesse moyenne reelle
- **Calcul temps moyen** : `temps = distance / vitesse`

**Le schema a change en 2026, et le fetcher ne le voyait pas.** Les
identifiants d'evenement sont passes des entiers de 19 chiffres
(`7383449171605338624`) aux **UUID** (`e5066f0f-f66c-...`), et les champs des
courses ont ete renommes : `distanceInMeter` et `raceName` au lieu de
`distance` et `name`. Le fetcher ne lisait que les anciens noms et rendait
« aucune course identifiable » sur **toutes** les editions 2026 — Amsterdam,
Mizuno, les deux Lisbonne. Il lit desormais les deux ecritures. Les deux
formats d'identifiant restent acceptes par l'API.

**Decouverte des identifiants : par organisateur.**
`GET /sporthive/organizations/{organizationId}/events?count=100` liste
**toutes les editions d'un organisateur**, et `organizationId` se lit dans le
payload de n'importe quelle edition deja connue
(`GET /sporthive/events/{id}`). C'est le mecanisme qui manquait : une seule
edition connue suffit desormais a retrouver toutes les suivantes, au lieu de
devoir fournir un identifiant par an. Le payload porte aussi `organization`,
le **nom** de l'organisateur — source directe pour `event_organizers.json`.
Attention : certains organisateurs ont `organizationId: null` (Golazo), leur
catalogue est alors inaccessible.

**Courses annexes a ecarter** : « (Elites) », « Business Run » et les
championnats nationaux courent la **meme distance** que l'epreuve principale
et rendaient le ciblage ambigu, donc abandonne. Ils sont dans
`COURSES_ANNEXES`.

### 1b. Datasport (Suisse) — epreuves a categories multiples
- **URL** : `https://datasport.com/fr/course/{slug}/ranking`
- **Auth** : Aucune
- **Donnees** : tout est dans le JSON `__NEXT_DATA__` de la page, en **une
  seule requete**, sans pagination :
  `props.pageProps.response.contests[].lists[]` porte `type`
  (`overall` / `gender` / `agegroup`), `count.started` et `count.finished`.
- **Usage** : cf. « Epreuves a categories multiples » plus haut. Course de
  l'escalade 2025 = 15 categories, 50 103 arrivants hors relais.
- **Couverture potentielle** : les epreuves suisses du dashboard
  (Greifenseelauf, Lausanne, Swiss City Marathon, Grand Prix von Bern).

### 2. Tracx Events
**L'identifiant se resout tout seul.** Sans `platform_id`, `discover_platform`
retombe sur le NOM de l'epreuve, qui partait tel quel dans l'URL — meme defaut
qu'athlinks : `events/TCS Sydney Marathon presented by ASICS/races` -> 404
(run #139). Mais Tracx expose un catalogue, donc `_tracx_id_par_nom()` resout
l'id par le nom au lieu d'exiger qu'il figure dans le map : catalogue pagine mis
en cache pour le run, tous les mots significatifs du nom doivent etre presents,
et l'edition de l'annee ciblee est prioritaire. Abandon si plusieurs
correspondances sans millesime identifiable.
- **API** : `https://api.tracx.events/v1/`
- **Auth** : `Authorization: Bearer 40496C26-9BEF-4266-8A27-43C78540F669`
- **Events** : `GET /events?page=1&per_page=100` (860 events total)
- **Races** : `GET /events/{id}/races` → `participant_count` direct
- **Results** : `GET /events/{id}/races/{raceId}/rankings/{rankingId}/results?page=1` → resultats individuels avec temps
- **Temps vainqueur** : premier resultat male + premier resultat female dans les rankings

### 3. Athlinks (US races)
- **Metadata** : `https://reignite-api.athlinks.com/master/{masterEventId}/metadata`
- **Course** : `https://alaska.athlinks.com/Events/Race/Api/{eventId}/Course/0`
- **Finishers** : `EventCoursesDropDown[].Value` = `courseId:raceId:FINISHER_COUNT:??` (3eme champ)
- **Auth** : Aucune
- **Decouverte IDs** : `site:athlinks.com/event "Event Name"`

### 3b. Athlinks — le master_id est OBLIGATOIRE
Sans `master_id` dans `event_platform_map.json`, `discover_platform` retombe sur
le **nom** de l'epreuve, qui part tel quel dans l'URL :
`/master/Gasparilla Distance Classic/metadata` -> **403 garanti**. C'etait la
cause des 8 echecs athlinks du run #132 (9 entrees sur 12 n'avaient pas d'ID).
Le fetcher refuse desormais tout master_id non numerique.

**Cle a utiliser** : `platform_id` dans `event_platform_map.json`. C'est la
seule que `discover_platform` lisait ; ecrire l'ID sous `master_id`
n'avait aucun effet et faisait retomber sur le nom de l'epreuve (run #134,
les 7 IDs ajoutes etaient ignores). `master_id` est desormais accepte en
synonyme, mais preferer `platform_id` pour rester homogene.

**Trouver un ID** : chercher `athlinks.com/event "<nom>"` — l'ID est le
nombre dans `athlinks.com/event/{id}`. IDs etablis :

| Epreuve | master_id |
|---|---|
| Peachtree Road Race | 115192 |
| Broad Street Run | 168976 |
| Flying Pig Marathon | 137505 |
| Gasparilla Distance Classic | 20493 |
| Bay to Breakers | 18246 |
| Cooper River Bridge Run | 9036 |
| Lilac Bloomsday Run | 8432 |
| Dick's Pittsburgh Marathon | 6620 |
| BOLDERBoulder 10K | 6172 |
| Marine Corps Marathon | 3281 |
| Statesman Capitol 10K | introuvable (pas de page event moderne) |

**403 = limitation de debit, pas un mauvais ID.** Confirme au run #137 : apres
8 lancements du workflow en 20 minutes (~80 requetes), les 6 epreuves qui
avaient repondu au run precedent sont toutes passees en 403. Le fetcher espace
desormais chaque appel de 2 s et reprend a 5 s, 15 s puis 40 s.
**Ne pas enchainer les lancements** : laisser au moins 15-30 minutes entre deux
backfills, sinon Athlinks bloque et les epreuves ressortent en
`fetch_returned_nothing` sans que rien ne soit casse.

**Ukrop's Monument Avenue 10K n'est PAS sur Athlinks** : ses resultats sont sur
RunSignup (`runsignup.com/Race/Results/53948`). L'entree a ete rebasculee sur
`platform: runsignup` (fetcher non implemente, donc logge proprement en
`no_fetcher_implemented` au lieu de produire un 403 trompeur).

### 4. RTRT.me (Great Run events)
- **API** : `https://api.rtrt.me/`
- **Auth** : `appid=623f2dd5e7847810bb1f0a07&token=9FA560A93CFC014488AB`
- **Total** : `GET /events/{code}` → `finishers` = total
- **Par course** : `GET /events/{code}/stats` → `stats.tags.{course}.FINISH-*.valid_count`
- **Codes** : `GR-NORTH-{YYYY}`, `GR-SCOTTISH-{YYYY}`, `GR-MANCHESTER-{YYYY}`, `GR-BRISTOL-{YYYY}`, `GR-BIRMINGHAM-{YYYY}`, `GR-SOUTH-{YYYY}`
- **Couverture** : 2022-2025 uniquement — **confirme pour 2026** : les codes
  `GR-*-2026` existent et `GET /events/{code}` renvoie bien un total (ex.
  `GR-BIRMINGHAM-2026` -> `finishers: 13613`), mais `GET /events/{code}/stats`
  renvoie `stats.tags` **vide** : aucune ventilation par course. Impossible donc
  de separer le semi du 10K, et le total d'epreuve ne doit surtout pas etre
  ecrit dans une cellule de distance (c'est ce qui a corrompu le run #130).
  Le fetcher renvoie None dans ce cas. **Pour debloquer les 6 Great Run il faut
  une autre source** (results.greatrun.org, ou le chronometreur 2026).

### 5. TimeTo / SportInnovation (ASO France + resultats individuels)
- **Events** : `https://sportinnovation.fr/api/events`
- **Races** : `https://sportinnovation.fr/api/events/{id}/races`
- **Resultats individuels** : `GET https://sportinnovation.fr/api/races/{raceId}/results` → tableau complet (jusqu'a 57000+ resultats en une requete)
- **Champs** : `sex`, `nationality`, `firstName`, `realTime`, `officialTime`, `generalRanking`, `sexRanking`
- **Finishers** : `totals.maxGeneralRanking` (ou compter les resultats)
- **Auth** : Aucune
- **Couverture** : Marathon de Paris, Semi de Paris, 10K Paris, Run in Lyon, Run in Marseille

### 5b. ACN Timing / ChronoRace (Rotterdam, etc.)
- **Event view** : `GET https://prod.chronorace.be/api/Event/view/{eventId}`
- **Resultats** : `GET https://results.chronorace.be/api/results/table/search/{db}/{tableName}?fromRecord={offset}&pageSize={limit}`
- **Parametres** : `db` = contexte (ex: `20260411_rotterdam`), `tableName` = `LIVE{n}` (scanner LIVE1..LIVE60 pour trouver la bonne table)
- **Structure** : reponse paginee, `Groups[].SlaveRows[]` = tableau de tableaux, colonnes definies dans `TableDefinition.Columns`
- **Colonnes marathon** : Col2=Gender, Col3=Name(HTML), Col14=Location(Finish-), Col15=NetTime(HTML), Col16=GrossTime
- **Astuce** : la table avec le plus de resultats est generalement la table complete (ex: LIVE9=16542 pour Rotterdam vs LIVE31=941 elites)
- **Auth** : Aucune
- **Couverture** : NN Marathon Rotterdam, et potentiellement d'autres evenements ChronoRace

### 6. Active.com (ASO events anciens)
- **Events** : `https://resultscui.active.com/api/results/events/{appName}`
- **Count** : `GET /events/{appName}/participants?groupId={overallId}&routeId={id}&offset=0&limit=1` → `meta.totalCount`
- **Auth** : Aucune
- **Noms d'app** : `{Sponsor}{EventName}{Year}` (ex: `SchneiderElectricMarathondeParis2019`, `RunInLyon2018`, `Adidas10KParis2022`)

### 7. Mikatiming (scraping) — comptage exact obligatoire
**Piege** : l'ancien fetcher calculait `finishers = max_page * 25`, une
ESTIMATION a ±24 pres, et toujours un multiple de 25 — donc un chiffre rond, ce
que la regle « zero tolerance » interdit. Il ecrivait par exemple 25 000 la ou
la vraie valeur etait 24 982. Le comptage est desormais exact :
`(max_page - 1) * 25 + lignes de la derniere page`, et renvoie None si la
derniere page est illisible. Les chronos vainqueurs, eux, ont toujours ete
extraits correctement : mikatiming reste une bonne source pour 2 des 4D
(Berlin, Chicago, Hambourg, Stockholm, Francfort, Vienne, Brighton, Athenes).

**Second piege, introduit puis corrige** : quand la page de liste ne contient
aucun lien de pagination, j'avais ajoute un repli comptant les temps de la
page 1. Or la liste est paginee a 25 : une page pleine rend 25, qui a ete ecrit
tel quel dans Stockholm Marathon 2026 et Brighton 10KM 2026. Le repli n'accepte
desormais un comptage que si la page contient **moins de 25** temps, c'est-a-dire
une liste reellement courte. Une page pleine sans pagination = total inconnu.

### 7. Mikatiming (scraping)
- **URL pattern** : `https://{subdomain}.r.mikatiming.{de|com}/{year}/?pid=list&event={code}`
- **Subdomains** : `berlin-marathon`, `tcslondonmarathon`, `hamburg`, `stockholm`, `athens`, `vienna`, `brighton`, `live.frankfurt-marathon.com`, `results.chicagomarathon.com`
- **Codes evenement** : `MAL`=Marathon, `HML`=Half Marathon, ou code annuel `{yyyy}_` (Vienna, Chicago)
- **Extraction winners** : `pid=list&search%5Bsex%5D=M` (ou `W`), regex `type-time[^>]*>(?:<div[^>]*>[^<]*(?:Finish|Netto|Net)[^<]*</div>)?(\d{2}:\d{2}:\d{2})`
- **Extraction finishers** : `pid=list&num_results=999999` puis compter les temps (limite 25 par defaut, plusieurs requetes peuvent etre necessaires)
- **Auth** : Aucune
- **Couverture** : Berlin Marathon + Half, London Marathon, Hamburg, Stockholm, Athens, Vienna, Brighton, Frankfurt, Chicago Marathon

**« La meme page pour 2026 et 2025 » n'est pas une raison d'abandonner.**
Certains hotes (athens, frankfurt) ignorent l'annee de l'URL et servent
**toujours la derniere edition**. Le fetcher y voyait une ambiguite et
renoncait, alors que la page contenait bien les resultats frais. L'annee ne se
lit pas dans l'URL : elle se tranche en comparant le chrono vainqueur a la
cellule de l'annee precedente. Athenes 2026 affichait 2:10:03 contre 2:20:10
en 2025 — donc 2026. Si le vainqueur coincide avec l'annee precedente, et
seulement alors, l'edition demandee n'est pas servie.

**Pagination des listes** (etabli sur Athenes 2026) : la liste ne pagine
qu'avec `search%5Bage_class%5D=%25` **et** `num_results=100` ; sans le filtre
par categorie la page rend 25 lignes et aucun lien de pagination, et
`num_results=1000` est ignore. Les codes d'epreuve se lisent dans
`?pid=startlist`. Total = `(derniere page - 1) x 100 + lignes de la derniere`,
en comptant les `idp=` distincts, et **en verifiant la borne des deux cotes**.
Un code inexistant ne renvoie pas d'erreur mais la vue **« All »**, c'est-a-dire
le total de l'epreuve toutes distances : de quoi ecrire un total d'evenement
dans une cellule de distance. Toujours lire le `<h2>Results: ...</h2>` pour
confirmer la course servie. Les suffixes `H` (`42KH`, `10KH`) sont les
**championnats nationaux** : des coureurs deja comptes, a ecarter.

### 8. MarathonView.net (scraping)
- **URL** : `https://marathonview.net/series/{id}`
- **Donnees** : finishers par annee dans le JSON embarque
- **WebFetch** fonctionne
- **Couverture** : 500+ series de marathons mondiaux

### 8a. Sportstats (sportstats.one) — Ho Chi Minh, St. Jude Memphis
- **Page** : `https://sportstats.one/event/{slug}/leaderboard/{raceId}`
  (une page par distance). robots.txt : `/api/` et `/_next/` interdits, le
  reste autorise.
- **Donnees** : le HTML embarque un bloc `raceStats.genders[]` avec
  `finished` / `starters` par sexe (`m`, `f`, `u`) et le temps du premier
  (`leader.rt`, en millisecondes, temps puce). **Finishers = somme des
  `finished`**, jamais `starters`. Lu dans la page, pas via l'API.
- **Temps moyen** : non disponible sans l'API (interdite).

### 8c. PDF officiels japonais (Hofu Yomiuri)
- `kry.co.jp/tv/marathon_{yyyy}/pdf/{n}_hofu_42_man.pdf` et `_woman.pdf`
  (« 【Result】 »). Compter les lignes classees (rang + dossard), verifier la
  continuite des rangs ; un meneur d'allure classe (« Pace6 ») compte. Le PDF
  femmes 2026 portait par erreur l'en-tete « Dec. 7, 2025 » : trancher par le
  numero d'edition et le chrono vainqueur.

### 8b. MultiSport Australia / SportSplits (City2Surf, Sydney Marathon...)
- **URL** : `https://www.multisportaustralia.com.au/races/{slug}-{year}/events/{n}/results/individuals/{bib}`
- **Astuce de comptage** : la page d'un athlete affiche son rang sous la forme
  « 1 DE 36259 » — le second nombre est le **total d'arrivants** de la course.
  C'est le moyen le plus simple d'obtenir un compte exact sans paginer le
  classement entier. Fonctionne aussi sur sportsplits.com (meme plateforme).
- **Couverture** : TCS Sydney Marathon, City2Surf, Runaway Sydney Half,
  Bridge to Brisbane et les autres epreuves australiennes.
- **Attention** : la page liste plusieurs totaux (general, par sexe, par
  tranche d'age). Ne retenir que le premier, le classement general.

- **Fetcher** : `fetch_multisport_4d()`, plateforme `multisport` dans
  `event_platform_map.json` avec les cles `slug` et `event`. Il essaie quelques
  dossards d'elite (1, 2, 3, 5, 7, 10, 11, 21, 101) jusqu'a en trouver un qui a
  fini, lit les totaux et retient le plus grand (le general). Epreuves mappees :
  sydney-marathon, city2surf, runaway-sydney-half-marathon, bridge-to-brisbane.

### 9. World Athletics GraphQL (catalogue) — retabli le 13 novembre 2026
- **Endpoint** : `https://graphql-prod-4897.edge.aws.worldathletics.org/graphql`
  (etait `4860` jusqu'a juin 2026). **L'identifiant numerique de l'hote
  tourne sans preavis**, et la cle avec : c'est ce qui a tue le catalogue en
  juin.
- **Redecouverte automatique** (`_wa_config()` dans `auto_update_4d.py`) :
  cache `wa_endpoint.json`, puis valeurs par defaut, puis lecture des scripts
  Next.js de `worldathletics.org/competition/calendar-results`, qui portent
  l'URL `graphql-prod-NNNN...` et 8 cles `da2-...` (une seule sert le
  calendrier : `da2-rg637liqmjat5azoaaxfbpd7iq` au 13 novembre). Le couple
  qui repond est ecrit dans `wa_endpoint.json`, commite par le cron.
- **Piege du test de cle** : CloudFront met les reponses en cache **sans
  tenir compte de la cle**. Une requete deja servie « marche » avec n'importe
  quelle cle, alors qu'une vraie requete avec une mauvaise cle rend 503.
  `_wa_essai()` tire donc une plage de dates et une taille au hasard pour
  forcer un appel reel.
- **Operation** : `getCalendarEvents` (startDate, endDate, regionType,
  limit, offset). Champs utiles : `id name venue area startDate dateRange
  disciplines rankingCategory hasResults`.
- **Contenu** : 9 291 evenements en 2026, dont **1 255 sur route** (le reste :
  piste, cross, marche). Seule la route nous concerne : `match_wa_to_ours()`
  ecarte le reste (le « Cardiff Cross Challenge » se rapprochait du Cardiff
  Half Marathon). Rapprochement grossier mesure : ~35 % des noms d'epreuve
  du dashboard se retrouvent dans le catalogue route 2026.
- **Faux positifs de distance** : un nom WA qui annonce un semi (half, semi,
  meia, medio, mezza, halb, 21k) prend -15 contre une ligne MARATHON
  (« Boston Half » n'est pas le Boston Marathon).
- **Calendrier ET balayage par mois, cumules.** Le balayage
  (`events_due_without_calendar`) ne tournait qu'en cas de panne du
  catalogue : reparer World Athletics aurait fait perdre les rattrapages
  (New York 2026, chronos et moyennes repris au passage suivant). Les deux
  sont desormais cumules, sans doublon (epreuve, distance) ; log
  `mode: calendar+fallback`. En backfill, le balayage ne tourne que sur le
  dernier jour de la plage.

### 9b. Autres catalogues evalues le 13 novembre 2026
- **AIMS** (`https://aims-worldrunning.org/events.ics`) : flux iCalendar
  public, ~430 courses membres (marathons et courses sur route du monde
  entier), **a venir uniquement** (de M a M+15). Chaque entree porte date,
  pays, URL du site et **nom du directeur de course**. Source candidate pour
  les dates « A venir » et les organisateurs.
- **RunSignup** (`https://runsignup.com/Rest/races?format=json`) : API
  publique sans cle, epreuves americaines, catalogue enorme mais domine par
  de petites courses.
- **ahotu.com, worldsmarathons.com** : 403 (protection anti-robot).
- **marathon-index.com** : chiffres affiches comme estimations (« ≈ »),
  inutilisables.

### 10. SportTimingSolutions (Inde)
- **API** : `https://sportstimingsolutions.in/frontend/api/`
- **Races** : `GET /event-races?event_id={id}` (base64-encoded)
- **Finishers** : `GET /event/bib/result?event_id={id}&bibNo={bib}` → `brackets[].bracket_participants`
- **Necessite** un bib valide

### 11. Njuko (inscription uniquement)
- **API** : `https://front-api.njuko.com/`
- **Donnees** : Details evenement, competitions, places restantes
- **PAS de resultats** — renvoie vers les plateformes de chronometrage

### 12. Sportmaniacs (Sevilla, Barcelona, Madrid Medio Maraton)
- **URL** : `https://sportmaniacs.com/en/races/{slug}/{UUID}/results`
- **Donnees** : compressees en base64 dans `window.config_data`, IDs dans `window.SMRequest`
- **Auth** : Aucune (mais necessite Playwright pour decoder/rendre la page)
- **UUID** : varie chaque annee (ex: 2024 Sevilla = `65d2100e-724c-4d5c-9a49-9237ac1f19ee`)
- **Couverture** : Zurich Maraton de Sevilla, Zurich Marato de Barcelona, Mitja Marato Barcelona, Movistar Madrid Medio Maraton

### 13. ENDU.net (Rome, Milano)
- **URL** : `https://endu.net/en/events/{slug}/`
- **API cachee** : `https://apiah.endu.net` (endpoints non documentes publiquement)
- **Auth** : Inconnu
- **Couverture** : Acea Run Rome The Marathon, Wizz Air Milano Marathon
- **Note** : reverse-engineering via devtools recommande

### 14. NYRR (TCS New York City Marathon)
- **API** : `POST https://rmsprodapi.nyrr.org/api/v2/runners/finishers-filter`
- **Body** : `{"pageIndex": 1, "pageSize": N, "raceIds": ["M2026"]}`
- **Reponse** : `{"totalItems": N, "items": [{runnerId, firstName, lastName, bib, age, gender, overallPlace, overallTime, ...}]}`
- **Auth** : Aucune en lecture, mais filtre `eventId`/`raceIds` necessite decouverte du bon code event
- **Couverture** : TCS New York City Marathon, NYRR RBC Brooklyn Half, et autres courses NYRR

### 15. BAA (Boston Marathon)
- **URL** : `https://results.baa.org/{yyyy}/`
- **Format** : HTML statique, pas d'API publique
- **Auth** : Aucune
- **Couverture** : Boston Marathon uniquement (redirige vers la derniere annee si l'annee n'existe pas encore)
- **Note** : scraping HTML dedie requis

### 16. RunCzech (Prague)
- **URL** : `https://runczech.com/en/results/orlen-prague-marathon-{year}`
- **Pagination** : `?current_page=N`, filtres group/gender/age/nationality
- **Auth** : Aucune
- **Couverture** : Prague International Marathon

### 17. STS-Timing (Warsaw)
- **URL** : `https://live.sts-timing.pl/mw{year}/`
- **Endpoints PHP** : `tabela.php`, `dsq.php`, `dnf.php`, params `?dystans=1&punkt=1-9`
- **Pagination** : 200 par page, export PDF disponible
- **Auth** : Aucune
- **Couverture** : NN Maraton Warszawski, Warsaw Half Marathon

### 18. Ultimate Sport Service (Copenhagen)
- **URL** : `https://live.ultimate.dk/desktop/front/?eventid={id}`
- **Format** : HTML + PDF via `results.ultimate.dk`
- **Auth** : Aucune
- **Couverture** : Copenhagen Marathon, Copenhagen Half Marathon
- **Note** : 2025 Copenhagen Marathon = `eventid=5715`

### 19. MyRunResults (Dublin)
- **URL** : `https://myrunresults.com/events/{slug}/{id}/results`
- **Alternatives** : `raceresults.dublinmarathon.ie`, `tdleventservices.co.uk` (TDL = officiel ChronoTrack/RaceResult)
- **Auth** : Aucune
- **Couverture** : Irish Life Dublin Marathon

### 20. PSE (Honolulu)
- **URL** : `https://live.pseresults.com/e/{id}` (ex: `e/291`=marathon)
- **Lookup bib** : `pseresults.live`
- **Auth** : Aucune
- **Couverture** : Honolulu Marathon

### 21. Splittime.nl (Istanbul)
- **URL** : `https://splittime.nl/...` (sourcing depuis maraton.istanbul)
- **Auth** : Inconnu, pas d'API documentee
- **Couverture** : Istanbul Marathon
- **Alternative** : MarathonView (4097 finishers 2024) ou MYLAPS Sporthive

### 22. Smartchip (Seoul)
- **URL** : `https://smartchip.co.kr/dongma.html`
- **Format** : HTML coreen, pas d'API anglaise
- **Auth** : Aucune
- **Couverture** : Seoul Marathon
- **Alternative** : World Athletics pour les elites

### 23. Mararun (Beijing)
- **API** : `https://saas-user-gw.mararun.com/v1`
- **Auth** : Inconnu (plateforme officielle Beijing Marathon + autres marathons chinois)
- **Couverture** : Beijing Marathon, potentiellement d'autres marathons chinois
- **Reference** : `chinese_apis_discovered.json` dans le repo

### 24. RunSignup (US events)
- **URL** : `https://runsignup.com/`
- **Auth** : Inconnu pour API publique
- **Couverture** : NYCRUNS Brooklyn Experience Half Marathon, et autres petits events US
- **Reference** : `runsignup_crawl_results.json` dans le repo

### 25. NYRR Brooklyn Half + autres events NYRR (payload confirme)
- **API** : `POST https://rmsprodapi.nyrr.org/api/v2/runners/finishers-filter`
- **Body** : `{"eventCode": "24BKH", "pageNum": 1, "pageSize": 1}`
- **Headers** : `Origin: https://results.nyrr.org` + `Referer: https://results.nyrr.org/` requis
- **Donnees** : `totalItems` = total finishers ; `items[]` avec `gender` ("M"/"W"), `overallPlace`, `overallTime`, `firstName`, `lastName`
- **Filtre F/M** : ajouter `"gender":"M"` ou `"W"` dans body pour winner par sexe
- **Sort** : `"sortColumn":"overallPlace","sortDescending":false` pour ordre officiel
- **Catalogue** : `POST /api/v2/events/search` avec `{"pageNum":1,"pageSize":100}`
  → 500 entrees (chacune repetee 5 fois), champs `eventCode`, `eventName`,
  `startDateTime`, `distanceName`. **Il ne couvre que 2025-2026** : les codes
  des annees anterieures se devinent, ils n'y figurent pas.
- **Deux familles de codes, et il faut essayer les deux** :
  `{LETTRE}{YYYY}` (`M2025` marathon, `B2025` Brooklyn, `H2025` NYC Half) et
  `{YY}{CODE}` (`24BKH`). Brooklyn bascule d'une forme a l'autre selon
  l'annee : `B2014`-`B2017`, puis `19BKH`, `22BKH`, `23BKH`, `24BKH`, puis
  `B2025`, `B2026`. Un code inexistant renvoie **200 avec `totalItems: 0`**,
  pas une erreur.
- **Couverture reelle : 2014 et apres.** Aucun code ne repond avant 2014
  (teste sur 2006-2013, huit motifs par annee). Manquent aussi Brooklyn 2018
  et 2021, et les editions annulees (2020).
- **`pageSize` plafonne a 100** — et vaut 100 meme quand on demande plus :
  5000 renvoie 100 items sans erreur. 500 et 1000 renvoient 400. Un temps
  moyen coute donc `totalItems / 100` requetes (285 pour Brooklyn 2024).
- **Le tri n'est pas fiable sur les anciens contextes** : `sortColumn` est
  ignore par `19BKH`, dont la premiere femme renvoyee courait en 4:32:42.
  **Toujours prendre le minimum sur une page de 100**, jamais le premier
  element.
- **Ecarts avec nos cellules deja remplies** : l'API rend systematiquement
  50 a 150 finishers de moins que nos valeurs sur le marathon (2025 : 59 122
  contre 59 124 ; 2015 : 49 460 contre 49 330). Sur le NYC Half en revanche
  les onze annees coincident au coureur pres, signe que ces cellules
  viennent deja de cette API. Ne pas ecraser l'existant pour si peu.
- **Couverture** : tous les events NYRR (Brooklyn Half, NYC Half United Airlines, etc.)

**L'echec muet du 3 novembre 2026, a ne pas reproduire.** Le marathon de
New York 2026 n'a pas ete collecte par le cron alors que celui-ci tournait
et reussissait chaque jour : l'epreuve etait bien selectionnee par le mode
repli, mais ressortait en `fetch_returned_nothing` **sans une ligne de
diagnostic**. Trois causes cumulees :

1. `platform_id` valait `'54'` dans `event_platform_map.json` — c'est
   l'identifiant **MarathonView**, pas un code NYRR. `discover_platform` le
   passait comme code d'epreuve et le repli `M{yyyy}` du fetcher ne
   s'appliquait jamais, la valeur n'etant pas vide. **Ne jamais mettre un
   identifiant d'une autre plateforme sous `platform_id`.**
2. Les en-tetes `Origin` et `Referer` manquaient : sans elles l'API repond
   **200 avec `totalItems: 0`**, indiscernable d'une epreuve inconnue.
3. Le payload envoyait `raceIds` / `eventId` au lieu de `eventCode`, et
   `sortBy` au lieu de `sortColumn`.

`discover_platform` passe desormais la config nyrr au fetcher (comme pour
multisport et mikatiming), les codes sont decrits par `code_patterns` dans
la carte, et **chaque sortie du fetcher est journalisee**. Lecon generale :
un fetcher qui renvoie `None` sans rien ecrire rend la panne invisible dans
les logs du cron.

**Temps moyen : le plafond de 500 se contourne a trois niveaux.** Les
cellules (age, sexe) partitionnent le classement, les deux sens de tri en
couvrent 1000, et au-dela — une vingtaine de cellules sur le marathon, dont
1256 hommes de 30 ans — `searchString` (filtre sur le nom, une lettre a la
fois) decoupe le reste. Couverture du marathon 2026 : 84,3 % sans ce
troisieme niveau, **99,7 % avec**, en 250 s. Une moyenne n'est ecrite
qu'au-dela de 99,5 % : les coureurs manquants ne sont pas repartis au
hasard, ce sont les tranches d'age les plus peuplees.

**Le mode repli est auto-reparateur** : une epreuve reste eligible tant que
l'une des quatre donnees manque. Un temps moyen ou un chrono absent est
donc repris au passage suivant du cron, sans intervention.

### 26. ChronoRace moderne (table/search API)
- **API** : `GET https://results.chronorace.be/api/results/table/search/{ctx}/{report}?srch=&pageSize=1&fromRecord=0`
- **ctx** : format `{YYYYMMDD}_{eventslug}` (ex: `20240421_10miles` pour Baloise Antwerp 2024)
- **report** : `LIVE1` (course principale) ou `LIVE2` (short run / course secondaire)
- **Donnees** : `Count` = total finishers, `Groups[0].SlaveRows` = rangs (premier = vainqueur)
- **Extraction vainqueur** : `SlaveRows[0]` → `[pos, bib, nom, team, status, time, ...]`
- **Couverture** : Baloise Antwerp 10 miles + short run, tous les events ChronoRace recents (hors Bruxelles qui a son propre endpoint)

### 27. 20km Bruxelles (ChronoRace custom endpoint)
- **API** : `GET https://prod.chronorace.be/api/Results/20km/Search?eventId={id}&year={yyyy}&search=&race=1&gender=&yearOfBirth=&category=&nationality=&province=&postalCode=&team=&isInitial=1&maxEntries=25&fromEntry=0`
- **eventId** : decouvert via page HTML principale (ex: `2159234678608985` pour 2024)
- **race=1** : course principale ; autres groupes (Handisport, Company) = race=2, 3, ...
- **gender=M/F** : filtre par sexe pour vainqueur
- **Donnees** : `Count` = total ; `Matches[]` avec `nom`, `prenom`, `x_time`, `x_sexe`, `x_pos`
- **Couverture** : 20km de Bruxelles uniquement (pas de cross-over avec autres events ChronoRace)

### 28. Playwright fallback (pages JS-rendered)
- **Outil** : `playwright` Python + `chromium` headless
- **Usage** : pour ChronoRace anciennes pages ASP.NET (2010-2019), datasport live, ACN-timing
- **Technique** : intercepter `page.on("request")` pour capturer les appels API reels, puis utiliser ces URLs directement avec `requests`
- **Extraction** : `page.inner_text("body")` pour regex sur texte rendu (ex: "22658 Inschrijvingen" pour Antwerp 2019)

## Etat d'implementation des fetchers (auto_update_4d.py)

| Plateforme | Implemente | Events couverts | Notes |
|------------|------------|-----------------|-------|
| TimeTo | OK | 6 (Paris Marathon, Semi, 10K, Lyon, Montmartre, 20km Paris) | API publique propre |
| Sporthive | OK | 5 (Lisboa, Amsterdam, Den Haag, Mizuno, Rotterdam-fallback) | IDs par annee dans le map |
| ChronoRace | OK | 1 (Rotterdam) | db_name dynamique depuis date |
| Tracx | OK partiel | 8 (Great Run, Manchester, Sydney, London Landmarks...) | Pagination 15 items/page, chip time = finish - ranking_start |
| Mikatiming | NON | 10 events en attente (Berlin, London, Hamburg, Chicago...) | Scraper teste mais pas integre dans PLATFORM_MAP |
| Athlinks | NON | 12 events US en attente | Crawl existant dans `athlinks_crawl_results.json` |
| Sportmaniacs | NON | 4 events ESP | Necessite Playwright |
| RTRT | NON | 3 events Great Run | Documente section 4 |
| Endu | NON | 2 events ITA | API cachee |
| STS-Timing | NON | 2 events POL | PHP scraper a faire |
| Ultimate | NON | 2 events DEN | HTML/PDF |
| BAA | NON | 1 event (Boston) | HTML scraper |
| Mararun | NON | 1 event (Beijing) | Plateforme chinoise |
| MyRunResults | NON | 1 event (Dublin) | |
| NYRR | OK | 3 (NYC Marathon, Brooklyn Half, NYC Half) | Corrige le 3 novembre, cf. section 25 |
| PSE | NON | 1 event (Honolulu) | |
| RunCzech | NON | 1 event (Prague) | |
| RunSignup | NON | 1 event US | |
| Smartchip | NON | 1 event (Seoul) | |
| Splittime | NON | 1 event (Istanbul) | |
| MarathonView | NON | 7 WMM IDs documentes | API `/api/series` retourne 401 |
| (None) | — | 5 events sans API publique (Tokyo, Valencia, Mexico, Taipei, Singapore) | Update manuel |

**Implementes** : 4 fetchers (timeto, sporthive, chronorace, tracx) couvrant ~20 events
**A implementer** : 16 plateformes pour ~50 events supplementaires
**Manuel obligatoire** : 5 events (plateformes custom fermees)

## Scripts utilitaires

**PIEGE (survenu deux fois) : ne jamais tronquer la sortie de
`update_finishers.py`** avec `| head` : le SIGPIPE tue le script avant
`wb.save()`, il affiche « [NOUVEAU] » mais **rien n'est ecrit**. Rediriger la
sortie vers un fichier, puis relire la cellule dans l'Excel avant de
commiter.


- `update_finishers.py "Race Name" DISTANCE YEAR COUNT` : Met a jour une cellule (avec protection SKIP)
- `add_event.py "Period" "City" "Distance" "Race Name" [YEAR COUNT ...]` : Ajoute un nouvel evenement
- `create_chronos.py` : Genere Chronos_Vainqueurs.xlsx depuis les donnees en dur
- `mark_first_editions.py` : Marque les cellules pre-premiere-edition avec 'x'
- `sync_onglets_distance.py` : Regenere les onglets 10K/21K/42K depuis ALL
- `scrape_finishers.py` : Scraper generique via Playwright (interception reseau)
- `crawl_sporthive.py` : Crawler Sporthive par decouverte d'IDs
- `crawl_tracx.py` : Crawler exhaustif des 860 events Tracx
- `crawl_athlinks.py` : Scanner Athlinks par range d'IDs
- `aggregate_all.py` : Fusionneur de toutes les sources → `unified_race_database.json`

## Auto Update 4D — Systeme automatique

- **Script** : `auto_update_4d.py`
- **Declencheur** : GitHub Actions cron 06h00 UTC quotidien (`.github/workflows/auto_update_4d.yml`)
- **Logs** : `logs/update_4d_{date}.json` (artifact GitHub Actions, retention 30j)
- **Couverture reelle** : `event_platform_map.json` compte 88 entrees, mais
  **47 seulement sont exploitables** : 24 ont `platform: null` (aucune plateforme
  identifiee) et 17 pointent vers une plateforme sans fetcher implemente
  (sportmaniacs, endu, sts-timing, ultimate, runczech, myrunresults, pse,
  splittime, smartchip, runsignup, mararun). Ne pas confondre « mappe » et
  « collectable ».

### RENDEMENT MESURE (logs du 2026-04-12 au 2026-06-20, 50 runs)
| Indicateur | Valeur |
|---|---|
| Courses World Athletics balayees | 8 574 |
| Matches avec nos evenements | 333 |
| **Mises a jour reellement ecrites** | **8** (2,4 %) |
| Jours avec au moins 1 update | 7 / 50 |
| Evenements distincts mis a jour | 5 |
| Erreurs remontees dans les logs | **0** |

Autrement dit l'auto-update **ne fonctionnait deja quasiment pas avant sa mise
en veille**. Evenements matches en boucle sans jamais aboutir : Irish Life
Dublin Marathon (27x), Standard Chartered Hong Kong Half (13x, tracx),
EDP Lisboa Meia Maratona (10x, sporthive), Generali Berlin Half (7x,
mikatiming), Adidas Manchester Marathon (6x, tracx), TCS New York City
Marathon (3x, nyrr), BOLDERBoulder (3x, athlinks).

**Pourquoi c'est passe inapercu** : les echecs n'etaient ecrits que sur stdout
(`No platform found`, `No data from {platform}`), jamais dans le JSON de log —
d'ou `errors: []` sur les 50 runs. Le message de commit disait « 0 update (log
only) », indiscernable d'un jour sans course. **Corrige** : chaque echec est
desormais trace dans `log["skipped"]` avec un motif (`no_platform_mapped`,
`no_fetcher_implemented`, `fetch_returned_nothing`), les exceptions des fetchers
vont dans `log["errors"]`, un bloc `log["summary"]` recapitule le run, et le
message de commit distingue « aucune course ce jour-la » de « N matchee(s),
M echec(s) ». **A surveiller** : un commit mentionnant des matches sans update
signale un fetcher casse.

**Bruit de matching a corriger** : certaines courses matchent des dizaines de
fois sur 50 jours (Grand Prix Von Bern 35x, Mezza Maratona d'Italia 18x,
Palmanova 16x) — le score flou attrape des faux positifs geographiques.
- **Plateformes supportees** : TimeTo, Sporthive, Tracx, ChronoRace, Mikatiming, Sportmaniacs, Endu, RTRT, Athlinks, RunSignup, Ultimate, STS-Timing, RunCzech, MyRunResults, PSE, Splittime, Smartchip, Mararun
- **Sans couverture API** : Tokyo, Valencia, Mexico, Taipei, Singapore (plateformes custom fermees) → **Update 4D manuel requis**
- **WMM avec API identifiee mais non-implementee** : Chicago (mikatiming `results.chicagomarathon.com`), NYC (API POST `rmsprodapi.nyrr.org/api/v2`), Boston (HTML `results.baa.org/{yyyy}/`) → necessite scraper/fetcher dedie dans `auto_update_4d.py`
- **MarathonView.net** : IDs documentes pour les 7 WMM (54=NYC, 55=Berlin, 56=Boston, 57=London, 59=Chicago, 108=Tokyo, 113=Sydney) — API `/api/series` retourne 401, necessite auth ou browser-rendering
- **Protection stricte** : aucune donnee existante ne peut etre ecrasee
  - `[SKIP]` automatique sur `update_finishers.py` (Excel finishers)
  - `[SKIP]` automatique sur `avg_times_sporthive.json` si avg_time deja rempli
  - `[SKIP]` automatique sur `temp_chronos_1.json` si chronos deja remplis
- **Fenetre de date** : ±1 jour autour de la cible (capture les courses dont les resultats sont publies le lendemain)
- **Matching pays** : extraction ISO code depuis WA venue "Paris (FRA)", bonus +5 si match, **malus -10 si mismatch** (evite les faux positifs geographiques)
- **Test manuel** : `python auto_update_4d.py --date YYYY-MM-DD --dry-run`
- **Backfill (rattrapage d'une plage de dates)** :
  `python auto_update_4d.py --from YYYY-MM-DD --to YYYY-MM-DD`
  → balaie chaque jour de la plage, puis **un seul** `create_chronos.py` +
  `generate_dashboard.py` + commit a la fin. Egalement disponible en
  `workflow_dispatch` sur le workflow « Auto Update 4D » via les champs
  `date_from` / `date_to`.

### CAUSE RACINE DE LA PANNE DE JUIN 2026 (a connaitre avant tout diagnostic)
Enchainement reconstitue depuis les logs GitHub Actions :

1. **~21 juin 2026** : l'hote `graphql-prod-4860.edge.aws.worldathletics.org`
   cesse de resoudre en DNS. World Athletics a fait tourner l'identifiant de
   son endpoint AppSync.
2. Le script appelait ce catalogue a l'etape 1, **sans try/except** : chaque run
   plantait en ~20 s avec `exit code 1`, donc **ni log ecrit, ni commit**.
   Dernier commit reussi : `Auto Update 4D 2026-06-20`.
3. Le workflow a continue de se declencher et d'echouer **tous les jours
   jusqu'au 21 aout** (runs #100 a #129, tous rouges).
4. 2026-06-20 + 60 jours = **2026-08-19** : plus aucune activite sur le repo,
   GitHub desactive le cron le 21 aout (`state: disabled_inactivity`).

**La desactivation est donc une consequence, pas la cause.** Reactiver le
workflow sans corriger l'endpoint ne servirait a rien — d'ou le mode repli.

**Mode repli (`fallback_no_calendar`)** : quand le catalogue est injoignable,
`events_due_without_calendar()` prend le relais. Il selectionne les evenements
de `event_platform_map.json` dont le mois (colonne « Période » de l'Excel) est
deja passe et dont la cellule finishers de l'annee est encore vide, puis tente
leur fetcher. Aucune dependance externe. En backfill, une seule passe est faite
sur la date la plus tardive de la plage (le balayage depend du mois, pas du
jour). Le log porte `mode: fallback_no_calendar`.

### PIEGE CONNU : le cron se desactive tout seul
GitHub desactive automatiquement les workflows `schedule` apres **60 jours sans
activite d'un utilisateur humain** sur le repo (`state: disabled_inactivity`).
Les commits pousses par le workflow lui-meme avec `GITHUB_TOKEN` **ne comptent
pas** comme activite.

**Verifier l'etat** :
`GET /repos/mathbrn/datapace-dashboard/actions/workflows/auto_update_4d.yml`
→ champ `state` (`active` vs `disabled_inactivity`).

**Reactiver** : bouton « Enable workflow » dans l'onglet Actions, ou
`PUT /repos/mathbrn/datapace-dashboard/actions/workflows/auto_update_4d.yml/enable`.

**Prevention** : pousser un commit manuel (depuis un compte utilisateur, pas le
bot) au moins une fois tous les 2 mois, et controler le champ `state` a chaque
session de maintenance du dashboard.

## Workflow de mise a jour

1. Rechercher les donnees (APIs, web search, scraping)
2. Appliquer via `update_finishers.py` (ne modifie que les cellules vides)
3. Executer `python generate_dashboard.py`
4. **Verifier que les nouvelles donnees apparaissent dans TOUS les onglets du dashboard** : extraire les JSON `RAW`, `TEMPS_MARATHON`, `TEMPS_SEMI`, `TEMPS_AVG`, `TIMES_DB`, `WINNERS` du HTML genere et confirmer que les valeurs ajoutees/modifiees sont presentes dans chaque onglet concerne (Tableau, Vue d'ensemble, Temps moyen, Winners Times...). Ne pas considerer la tache comme terminee tant que cette verification n'est pas faite.
   - **Temps moyens** : doivent apparaitre dans Vue d'ensemble ET dans l'onglet Temps moyen. `generate_dashboard.py` fusionne automatiquement les donnees `avg_times_sporthive.json` dans `TEMPS_MARATHON`/`TEMPS_SEMI` pour les courses absentes des Excel.
   - **Chronos vainqueurs** : doivent apparaitre dans Vue d'ensemble ET dans l'onglet Winners Times. Mettre a jour `create_chronos.py` (donnees en dur) ET `temp_chronos_1.json` (donnees recentes).
   - **Finishers** : doivent apparaitre dans Tableau ET Vue d'ensemble ET Top Evenements.
5. **Toujours commit + push automatiquement** apres chaque modification (ne pas attendre que l'utilisateur le demande)
   `git add -A && git commit && git push`
6. **OBLIGATOIRE : Pousser sur `main`** (meme depuis une branche de feature : merge fast-forward vers main puis push). Le dashboard est heberge sur GitHub Pages : https://mathbrn.github.io/datapace-dashboard/ et sert depuis `main`. Si on travaille sur une branche de feature, faire : `git checkout main && git merge <branche> --ff-only && git push origin main && git checkout <branche>`.

### Update 4D (competence standard pour chaque evenement)
Pour chaque evenement, recuperer les **4 donnees** et les repercuter dans **tous les onglets** :

| Donnee               | Onglets concernes                              |
|----------------------|------------------------------------------------|
| 1. Finishers         | Tableau, Vue d'ensemble, Top Evenements        |
| 2. Temps moyen       | Vue d'ensemble, Temps moyen                    |
| 3. Chrono vainqueur H| Vue d'ensemble, Winners Times                  |
| 4. Chrono vainqueur F| Vue d'ensemble, Winners Times                  |

**Procedure :**
1. **Decouvrir l'API** : identifier la plateforme (TimeTo, ACN/ChronoRace, Sporthive, Tracx, Athlinks...) et ses endpoints
2. **Recuperer les 4D** : finishers, temps moyen, chrono vainqueur H, chrono vainqueur F
3. **Mettre a jour TOUS les fichiers** :
   - `update_finishers.py "NomCourse" DISTANCE ANNEE COUNT` → finishers dans Excel
   - `create_chronos.py` → ajouter la ligne de chronos vainqueurs (donnees en dur)
   - `avg_times_sporthive.json` → ajouter le temps moyen
   - `Temps_moyen_par_marathon_{ANNEE}.xlsx` ou `Temps_moyen_semi-marathon.xlsx` → remplir la ligne
4. **Regenerer** : `python create_chronos.py && python generate_dashboard.py`
5. **Verifier** : confirmer la presence dans RAW, WINNERS, TEMPS_MARATHON/SEMI, TIMES_DB, TEMPS_AVG
6. **Commit + push**

### Renommer un evenement
Modifier le nom dans TOUS les emplacements listes dans "Ou sont stockes les noms d'evenements" ci-dessus (9 fichiers). **Ne pas oublier `datapace.db`** (table `events`), c'est la source primaire du dashboard.

## Structure du dashboard (onglets)

1. **Tableau** : Grille evenements x annees avec finishers, badges, premieres editions
2. **Vue d'ensemble** : Fiche identite par evenement (finishers, temps moyen, records H/F, 4 graphiques)
3. **Comparer** : Comparaison cote a cote de 2 evenements
4. **Evolution** : Graphique d'evolution des finishers par evenement
5. **Top Evenements** : Barres horizontales des plus gros evenements
6. **Temps moyen** : Comparaison des temps moyens par distance et annee
7. **Winners Times** : Graphique des temps vainqueurs H/F par distance

## Backfill d'historique : ce qui marche, et les sept impasses mesurees

**Le constat structurel, a lire avant de reprendre un backfill.** Les cellules
vides du dashboard sont massivement **anterieures a 2010**, et les plateformes
de chronometrage **ne sont pas des archives** : elles servent la ou les deux
dernieres editions et laissent tomber le reste. Seul un agregateur conserve
l'historique. C'est pourquoi Athlinks a rendu 37 cellules (jusqu'a 54 editions
par epreuve) et pourquoi les sept pistes suivantes en ont rendu zero.

Scripts en place, relancables :
- `backfill_athlinks.py` — une requete par epreuve, tout l'historique d'un bloc
- `backfill_toutes_annees.py --plateformes x,y` — une requete par annee, pour
  les plateformes qui n'ont pas d'equivalent
- `backfill_warszawski.py` — les PDF officiels de Varsovie

### Rendement mesure du 3 novembre 2026
| Source | Cellules visees | Rendu | Motif |
|---|---|---|---|
| Athlinks | 67 | **37** | archive, jusqu'a 54 editions par epreuve |
| mikatiming + sporthive | 303 annees tentees | **6** | catalogues recents |
| STS-Timing (Varsovie) | 19 | 0 finisher, **11 autres donnees** | PDF officiels 2018-2025, mais les trous sont 2000-2010 |
| Sporthive | 84 | 1 | catalogue par organisateur limite a **2021-2026**, 16 editions ; Le Champion et Golazo ont `organizationId: null` donc aucun catalogue |
| Tracx | 43 | 0 | rien avant 2021, pas meme Hong Kong 2022-2024 |
| NYRR | 4 | 0 | aucun code avant 2014, Brooklyn 2018 introuvable apres 10 motifs |
| RunSignup | 16 | 0 | Ukrop's n'y est que depuis **2021** (trous : 2000-2009, 2016) et NYCRUNS n'y est pas du tout |
| Ultimate (Copenhague) | 11 | 0 | `mode=results` ne rend rien, et l'archive officielle de copenhagenmarathon.dk ne remonte qu'a **2022** (trous : 2000-2007, 2015-2019) |
| ENDU (Rome, Milan) | 11 | 0 | `/events/{slug}/results` repond 404 |
| Mararun (Pekin) | 20 | 0 | resultats derriere un **captcha** et une recherche par dossard ; `/v1/match/lists` ne porte aucun compteur (`realCnt: "0"`) |
| Splittime (Istanbul) | 11 | 0 | maraton.istanbul derriere un challenge Cloudflare (403) |

### Sources fermees par leur robots.txt — ne pas les crawler
- **marathonview.net** : `Disallow: /` pour `ClaudeBot`, `Claude-Web` et
  `anthropic-ai`. C'etait la piste la plus large (500+ series avec historique
  annuel complet, le tableau se lit par Playwright). Elle est explicitement
  interdite : ne pas l'exploiter, meme si la page repond.
- **sportmaniacs.com** : `Disallow: /races/*/*/results` pour tout agent. Les 49
  cellules des quatre epreuves espagnoles sont hors d'atteinte.
- **smartchip.co.kr** (Seoul, 21 cellules) : `Disallow: /` pour `ClaudeBot`.
- **vdoto2.com** : `Disallow: /` pour `ClaudeBot`, `Claude-Web` et
  `anthropic-ai`. C'est le chronometreur de l'Indianapolis Monumental
  Marathon, et le seul endroit ou ses resultats sont publies —
  beyondmonumental.org n'a pas de page de classement. Meme chose pour la
  **Maratona do Porto** : runporto.com ne publie aucun resultat, la presse ne
  donne que des inscrits (chiffres ronds). Ces deux epreuves sont donc hors
  d'atteinte et leurs cellules restent vides.
- **resultados.valenciaciudaddelrunning.com** (7 decembre 2026) : `Disallow: /`
  pour tout agent, et blocage explicite de `ClaudeBot` / `Claude-Web`. C'est
  le seul hebergeur des classements du marathon et du semi de Valencia (la
  page du site principal n'est qu'un iframe vers lui). Finishers et temps
  moyen : **saisie manuelle par l'utilisateur**. Les chronos vainqueurs
  restent accessibles par World Athletics
  (`getCalendarCompetitionResults`, competitionId du calendrier).
- **live.breizhchrono.com** (7 decembre 2026) : `Disallow: /external/*` pour
  tout agent — c'est justement le chemin des pages de live/classement
  (`/external/live5/index.jsp?reference=...`). Saucony 10km de la Tour Eiffel
  et toutes les epreuves chronometrees par Breizh Chrono : **saisie manuelle
  par l'utilisateur**. Le robots.txt affiche par `head -20` s'arretait avant
  cette ligne : lire le fichier **en entier**.
- **myrace.ai** (California International Marathon) : `Disallow: /` pour
  `ClaudeBot` et `anthropic-ai`, `/api/` interdit a tous. Saisie manuelle.
- **api.rtrt.me** : `User-agent: *` / `Disallow: /` (constate le 7 decembre
  2026). C'est l'API du fetcher RTRT (Great Run) : son usage est a revoir.
- **my.raceresult.com** (Bangkok, Gulf Bank 642 via suffix.events) : pages
  autorisees mais vides ; les donnees passent par `/RRPublish` et
  `/*/*/list`, interdits a tous.
- **runizen.com** (Pink City Half) : `/results/` et `/embed/` interdits
  nommement a `ClaudeBot`.
- **sportstimingsolutions.in** (Ahmedabad, courses indiennes) :
  `/frontend/api/` interdit a tous — c'est le chemin decrit en section 10.
- **ENDU** : `www.endu.net/api/` et `api.endu.net` interdits a tous. Seule la
  page rendue (classement public par defilement) reste lisible (Milano21).

**ARBITRAGE EN ATTENTE (7 decembre 2026) — robots.txt geres par Cloudflare.**
`sportinnovation.fr`, `results.sportinnovation.fr` et `results.timeto.com`
(TimeTo, chronometreur des epreuves ASO) servent le robots.txt type
Cloudflare : `User-agent: *` -> `Allow: /`, `Content-Signal: ai-train=no`,
puis `Disallow: /` pour une liste de robots d'**entrainement** d'IA, dont
`ClaudeBot`, `Claude-Web` et `anthropic-ai`. `Claude-User` (recuperation a la
demande d'un utilisateur) n'y figure pas. Question posee a l'utilisateur :
traiter ces blocages « entrainement » comme une interdiction de la collecte
du dashboard (alors TimeTo, le fetcher du cron compris, est a arreter), ou
non. *(Regle le 18 decembre 2026 : l'utilisateur a donne son accord, ces
blocages ne visent que l'entrainement. La collecte TimeTo, cron compris,
reprend.)*

**Verifier robots.txt AVANT d'ecrire un scraper** : trois des pistes les plus
prometteuses se sont revelees interdites apres coup. Et lire le fichier
decompresse (sportmaniacs le sert en gzip, un `curl` sans `--compressed` rend
du binaire illisible).

### Le garde-fou de vraisemblance, a reutiliser
`vraisemblable()` dans `backfill_athlinks.py` compare un candidat a la mediane
des trois annees connues les plus proches et refuse en dessous de 40 % ou
au-dela de 300 %. Il existe parce que `ResultCount` chez Athlinks est le nombre
de resultats **detenus**, pas le nombre d'arrivants : 4 582 pour la Peachtree
Road Race 2000, qui en compte 50 000, et 703 pour Lilac Bloomsday 2002, qui en
compte 48 000. Seize valeurs de ce type ont ete refusees. **Tout backfill
d'historique doit passer par ce controle** : un import partiel ressemble
exactement a une petite edition ancienne.

Relancer un backfill deux fois est utile : une valeur acceptee devient
reference pour ses voisines (c'est ce qui a debloque Gasparilla 2004).

## Collecte finishers 2026 (18 decembre 2026) : sources verifiees

- **Great Run** : `results.greatrun.org` (pas de robots.txt). Liste
  `/results/{raceId}?page=N`, 50 lignes par page ; total = lignes de la
  derniere page non vide + 50 x pages pleines. IDs 2026 dans le select
  `#SearchRace` de `/results`. Remplace RTRT (interdit par robots.txt).
- **ChronoRace / ACN** : `prod.chronorace.be` n'a pas de robots.txt, alors que
  `results.chronorace.be` interdit tout. Meme API :
  `/api/results/table/search/{ctx}/LIVE{n}`. `Count` inclut DNF, DNS et
  coureurs lus seulement a un point intermediaire : ne compter que les lignes
  a position numerique ET dont la colonne de passage vaut `Finish`
  (`cr2.py` du 18/12 : dichotomie sur ce critere). ctx trouves :
  20261213_rotterdam, 20261010_eindhoven, 20261004_utrecht, 20261018_antwerp,
  20260531_utrecht, 20260315_cpc, 20261115_paris.
- **Piege ChronoRace** : le classement live du 10 km HOKA Paris Centre 2026
  n'a que 6 583 arrivees lues pour 3 703 coureurs lus au km 5 seulement :
  lecture d'arrivee incomplete, chiffre non ecrit.
- **Sporthive** : `eventresults-api.speedhive.com` sert `Disallow: /` a tous.
  Le fetcher sporthive du cron est donc concerne, comme RTRT.
- **Breizh Chrono** : `resultats.breizhchrono.com/resultats-courses/.../export`
  rend un CSV avec une colonne `Statut` (FINISHER, DNF, DNS, DSQ).
- **Mikatiming** : les liens de pagination sont codes en `data-silver`
  (codes caracteres separes par des virgules) ; compter les
  `li.list-group-item.row`. Envoyer un User-Agent de navigateur, sinon 403.
- **Bilbao** : PDF officiels sur `irp.cdn-website.com` (2025 verifie a
  l'unite pres).
- **TimeTo** : Tours 2026 = 10 km 10 509, 20 km 5 012 (rangs numeriques
  comptes, = `totals.maxGeneralRanking`). Marathon 1 869 -> 1 876 (accord
  utilisateur).
- **Dublin Marathon** : `raceresults.dublinmarathon.ie`, POST
  `admin-ajax.php` action `dmr_process_search_form` (nonce dans `var dmr`),
  pagination DataTables `start`/`length`. Compter les lignes a place
  numerique ET temps d'arrivee (2025 : 18 505 contre 18 503 au dashboard).
- **TrackMaxx** (Lucerne, epreuves suisses) : `trackmaxx.ch/results/?race=scm26`
  donne `raceoid`, puis `api.trackmaxx.ch/resultlist/race/{oid}/overview`
  porte `finished` par liste « Overall » (sommer femmes + hommes). Controle
  2025 : semi et 10 km exacts, marathon a 1 pres.
- **Pacer** (`results.poweredbypacer.com`, Hackney) : la page de chaque
  course affiche « N finishers ». Semi 2026 : 23 689 contre 23 645 en cellule.
- **Tracx : compter les finishers, pas `participant_count`.** `participant_count`
  et le `total` des rankings comptent les inscrits (Hackney 2026 : 26 637
  pour 23 689 arrivants). Les resultats sont tries finishers d'abord, avec
  `state: finished` : dichotomie sur la derniere page contenant un
  `finished` (`tracx_finishers.py`, ~12 requetes par course, robots.txt
  autorise). Hackney 2026 : 23 671 contre 23 689 chez Pacer. Les classements
  live incomplets (Escalade, Valencia) rendent des chiffres absurdes.
- **Pas de classement exploitable** : Riga 2026 (mikatiming deja bascule sur
  2027), Tallinn (recherche par nom seulement), Venise (ENDU), Bruxelles
  (Golazo), Francfort et Fribourg (raceresult). Breda : pas d'edition 2026
  (deplacee en avril 2027).
- **Interdits** : my.raceresult `/RRPublish` (Cologne, Hambourg,
  Marseille-Cassis, Paris-Versailles, Stuttgart, Zurich, Luxembourg),
  Sportmaniacs (Cursa El Corte Ingles), carreradelamujer.com,
  bsieredmenylista.hu (Budapest), trackanza.com (Boulogne),
  `ljubljanskimaraton.si/ajax/`, endu.net `/api/`.

- **Behobia-San Sebastian** : `clasificacion.behobia-sansebastian.com/oficial.php`
  (GET, `accion=buscar&tipo=1&ano=AAAA`, robots.txt sans interdit) affiche
  « Numero total de resultados » = classes de la course a pied (tipo 2 et 3 :
  patins, handbike). 2023 25 877, 2024 25 105, 2025 26 300, 2026 27 180.
- **Linz** : `linzmarathon.r.mikatiming.de/2026` (codes M, HM, VM, 5K). Les
  listes « Feuerwehr », « Schule », championnats sont des sous-classements
  (memes dossards dans la liste principale) : ne pas les ajouter.
- **Evenements ajoutes le 18/12 depuis Tracx** : Tilburg Ten Miles (2025
  seulement, edition 2026 absente de Tracx), Sofico Gent, Leuven, SPAR
  Budapest Marathon (30 km en AUTRE ; le 14 km, 1 187, n'a pas de ligne),
  NN Marathon The Hague, Damloop by Night (memes partenaires que la Dam tot
  Damloop, meme week-end, meme organisateur). Geneve : les courses sont
  regroupees sous « Generali Geneve Marathon » (ancien nom du 10 km dans
  `course_names.json`).
- **Partenaire qui donne son nom a une distance** (« ROSSMANN 10K ») : rang
  `major`, partout (arbitrage du 18/12 : Mizuno et Samsung a Amsterdam,
  Vodafone et Hyundai a Lisbonne releves de official/partner a major).
  Course de relais ou d'enfants nommee : `official`.
- **Tilburg Ten Miles** : exclu de la synthese sponsoring (decision du 18/12).

- **Edinburgh Marathon Festival** : `edinburghmarathon.com/results?rs=..&event=..&page=N`
  (robots.txt autorise), 10 coureurs par page, rang dans la 1re colonne.
  2026 : semi 10 380, 10 km 3 752, 5 km 1 545 (dichotomie sur la derniere page).
- **Pentek-timing** (Frauenlauf Vienne) : robots.txt `Disallow: /` pour tous.
- **Luzerner Stadtlauf 2026** (TrackMaxx) : 15 222 classes au total, mais
  6 600 au Familienlauf, 3 613 en courses d'entreprise, ~1 400 en courses
  scolaires et enfants : ~2 100 adultes classes, hors perimetre.
- **Courses sans ligne au Dashboard** (une seule ligne AUTRE par evenement),
  ajoutees au seul total de la synthese : Midwinter 25 km 3 420 et 10 EM
  3 461, Budapest 14 km 1 187, Anvers 5 Miles 4 466.
- Marathon de Munich : le semi « Half Marathon Munchen by Brooks » est
  rattache a l'evenement « Marathon Munchen by Brooks » (`course_names.json`).

## Etudes participants ASO : source de verite pour les partenaires des 4 epreuves

Les etudes de satisfaction ASO (Marathon de Paris, Semi de Paris, adidas 10K
Paris, Run in Lyon, 2022-2026) listent chaque annee les partenaires presentes
aux participants (« Peux-tu citer les marques et institutions partenaires de
cet evenement ? »), avec leur taux de citation et celui de l'annee precedente.
Un « - » dans la colonne de l'annee precedente = marque non questionnee cette
annee-la, donc pas partenaire. La liste assistee contient aussi des marques
non partenaires : la presence dans la liste ne prouve PAS un partenariat.

Corrections du 18 decembre 2026 d'apres ces etudes : TCS et Turkish Airlines
(Marathon) sans 2024 ; Culligan, Garnier, Can-Am (Marathon) sans 2025 ;
Harmonie Mutuelle titre du Semi 2022-2025 et HOKA titre a partir de 2026
seulement (logos des etudes) ; AG2R officiel du Semi 2023-2025 et
RunMotion 2023-2024 retires ; Biotherm (10K) sans 2025 ; ASICS officiel
Run in Lyon 2025 retire ; Harmonie Mutuelle titre de Run in Lyon en 2026
aussi (« by Harmonie Mutuelle », meme logo, nom d'epreuve = title).
HOKA au Semi 2025 : partenaire (cite a 64 %), rang inconnu, non saisi.
Retranscription des etudes et calibrage : `/home/claude/work/enquetes/`.

Audit des rangs non affiches (18 decembre 2026, marques classees 3e-18e de
la synthese) : 35 liens verifies sur pages ou annonces datees, 33 Officiels
(Runna, Brooks, Enthuse sur les Great Run ; Enthuse = partenaire officiel de
collecte de London Marathon Events ; Powerade et Garmin a Lisbonne ; Hyundai
« Official Automotive Partner » en Italie...), 1 Partenaire (Decathlon,
rubrique « Partner » a Francfort), 1 Majeur (adidas « Technical Sponsor » du
Semi de Lisbonne ; Oysho idem au Marathon). Ajoute : HydraPak (Brighton).
Corrige : Joma Majeur a Venise, HOKA « Official Technical Sponsor » (et non
titre) a Hackney. Pages sans hierarchie : London Marathon, Vienne, Big Half.

## ARBITRAGES EN ATTENTE (a rappeler a l'utilisateur en debut de session)

6. *(Regle le 18 decembre, sur accord de l'utilisateur)* Champs-Elysees
   2025 : 19 074 -> 16 391. Anvers 2025 : 10KM et MARATHON etaient inverses,
   10KM = 1 312, MARATHON = 4 148 (deplace, sans source primaire 2025).
   Journal : `logs/fix_cellules_2025_2026-12-18.json`.
7. *(Regle le 18 decembre, accord utilisateur)* Hackney semi 2026
   23 645 -> 23 689 (Pacer) ; Tout Rennes Court semi 2025 5 264 -> 4 716
   (export Breizh Chrono) ; Lille 2025 MARATHON 2 900, SEMI 8 900, 5KM 2 200
   vides (arrondis sans source) ; Manchester Road Race = Connecticut,
   `event_countries.json` passe en Etats-Unis (sort de l'Europe).
   Venise 2025 (MARATHON 2 951, SEMI 4 055, 10KM 6 593) vide : incoherent
   avec 2026 saisi par l'utilisateur. Lille 2026 : pas de 5 km au programme.
   Francfort : ligne doublon « Frankfurt marathon » supprimee de ALL,
   Mainova Frankfurt Marathon 2026 = 13 337 (au lieu de 13 331).


Trois points mis au jour par l'audit du rapprochement des noms d'epreuve
(23 octobre), que l'utilisateur a choisi de traiter plus tard :

0. **Maraton Warszawski 2020** : la cellule porte « - » (annulee), mais le PDF
   officiel de l'edition existe et donne **853 arrivants** — elle a eu lieu en
   format reduit. Rien n'a ete ecrit. Completer la serie avec 853, ou laisser
   « annulee » ?
4. **30 cellules 2025 « total d'evenement » seules dans leur famille**
   (import benchmark du 15 avril, cf. section Benchmark) : Leipzig AUTRE 8 069, Maratona do Porto AUTRE 7 700,
   Greifenseelauf AUTRE 9 972, etc. Liste complete sous
   `en_attente_arbitrage` dans `logs/fix_totaux_evenement_2026-11-13.json`. Vider, ou garder
   faute de mieux ?
5. **Organisateur du Harmonie Mutuelle 20km de Paris** : la valeur « Amaury
   Sport Organisation » etait fausse (signale par l'utilisateur), retiree.
   Organisateur reel a renseigner.
3. **Deux rapprochements imparfaits qui subsistent** : `Maratona do Porto`
   prend les partenaires du `Hyundai Meia Maratona do Porto` (meme
   organisateur, course differente), et `Halve Marathon` — nom generique sans
   ville dans l'Excel — attrape Egmond et Zwolle.

## Evenement vs nom de course : `course_names.json`

La colonne Race de l'onglet ALL est le **nom de l'evenement** : toutes les
lignes d'un meme Race forment un evenement dans la vue par evenement. Quand
un evenement nomme chaque distance differemment, le nom propre de la course
vit dans `course_names.json`, cle `Race|DISTANCE` :

    "TCS Amsterdam Marathon|SEMI": {"nom": "Mizuno Half Marathon",
                                    "anciens_noms": ["TCS Mizuno Half Marathon"]}

- **Affichage** : la ligne de course (Tableau deplie, vue par course, Vue
  d'ensemble, Comparer, Evolution, Top Evenements) montre `nom` ; l'en-tete
  d'evenement garde le Race. Cote JS, la ligne porte `r.r` (evenement) et
  `r.n` (course) ; `nomR(r)` rend le nom a afficher.
- **Recherches** : temps moyen, chronos, sponsors et organisateur essaient le
  nom de la course, puis celui de l'evenement (`nomsCherches()`).
- **`anciens_noms`** : quand une course est rattachee a un autre evenement,
  les fichiers annexes (`avg_times_sporthive.json`, `sponsoring_data.json`,
  `create_chronos.py`, `event_platform_map.json`, `event_organizers.json`)
  gardent l'ancien nom. **Ne pas les renommer** : `generate_dashboard.py`
  realigne a la generation, `update_finishers.py` accepte l'ancien nom et
  ecrit dans la ligne de l'evenement, et l'auto-update cherche la plateforme
  sous l'ancien nom (`nom_plateforme()`). Module commun : `noms_courses.py`.
- **Pourquoi pas une colonne dans l'Excel** : `update_finishers.py`,
  `add_event.py` et `migrate_to_db.py` lisent ALL par position.

**Regroupements du 13 novembre** (nom d'evenement = celui de la plus grande
distance, chaque distance garde son nom) : Liverpool, Amsterdam, KL,
Tours, les deux Lisbonne, Hong Kong, Singapour, Houston, Vienne, Taipei,
Melbourne, Ljubljana, Rome, Madrid Medio Maraton ; puis Tout Rennes Court
(S'MI Ouest-France Semi, 10km CMB, 5km Harmonie Mutuelle). Les partenaires
du Nike Melbourne Half Marathon ont ete copies sur le marathon, qui n'en
portait aucun depuis le decoupage du « Festival ». Controle de non-regression
en comparant les deux generations ligne par ligne (temps moyen, chronos,
sponsors, organisateur, finishers) : aucune perte ; seuls gains, les courses
qui heritent de l'organisateur ou des partenaires de leur evenement.
Doublons supprimes le meme jour (lignes sans aucune donnee) : Tout Rennes
Court (doublon de S'MI / 10km CMB / 5km Harmonie Mutuelle), Lucknow Half,
Dehradun Half Marathon, Dubai Marathon (fevrier, et son partenariat
Standard Chartered, deja porte par Standard Chartered Dubai Marathon).
Shamrock Shuffle (AUTRE) ne portait que 2025 = 23 733, valeur identique a
Bank of America Shamrock Shuffle : supprime, et le Bank of America
reclasse 10KM -> AUTRE (8 km).

Rattacher une course a un evenement = renommer son Race dans ALL **et**
declarer `anciens_noms` dans `course_names.json`, sinon ses temps, chronos et
sponsors ne la retrouvent plus.

## Rapprochement des noms EXTERIEURS : `rapprochement.py`

A ne pas confondre avec `memeEpreuve` (section suivante), qui rapproche les
noms des fichiers internes entre eux. `rapprochement.py` rapproche un nom
venu d'un catalogue exterieur (World Athletics, AIMS...) d'une ligne
(evenement, distance) de l'onglet ALL. Utilise par `match_wa_to_ours()` dans
`auto_update_4d.py`.

Dans l'ordre :
1. **Alias confirmes** (`event_aliases.json`) : nom exterieur -> evenement
   (+ distance facultative). Prioritaire. Y ajouter tout rapprochement
   corrige a la main.
2. **Filtres durs** : pays (code WA du lieu contre `event_countries.json`) et
   distance annoncee par le nom (half, medio, mezza, meia, halb, 10k...).
3. **Score de nom** : couverture ponderee dans les deux sens. Poids = rarete
   du mot dans le dashboard (IDF) ; marques de `sponsoring_data.json` et mots
   d'entreprise a 0,15 (un sponsor change : Schneider Electric -> ASICS) ;
   mot inconnu a 60 % du poids maximal. Fautes de saisie tolerees sur les
   mots longs (Giulietta / Giuletta), jamais sur les chiffres (Bangsaen10 /
   Bangsaen21).
4. **Corrections** : meme ville +0,15 (villes francaises de l'Excel
   traduites : Varsovie = Warszawa = Warszawski) ; villes differentes x0,65 ;
   mot propre au dashboard absent du nom exterieur x0,7 (« Midnattsloppet
   Stockholm » contre « adidas Stockholm Half ») ; qualificatif d'un seul
   cote x0,4 (women, cross, night, bridge, championships, sottozero...).
   Seuil 0,55.

**Mesure** : `python rapprochement.py --eval` sur `rapprochement_gold.json`
(66 cas, dont tous les pieges rencontres). Le 13 novembre :
**97,6 % de precision, 97,6 % de rappel** (71 cas et **100 % / 100 %** apres l'ajout des dates d'edition et des alias negatifs), contre 77 % de precision pour la
premiere version et un ancien score qui confondait Boston Half et Boston
Marathon. Reglages choisis par balayage sur ce jeu : avec 66 cas, le risque
de sur-ajustement est reel, **enrichir le jeu a chaque erreur constatee**.
Erreur restante connue : « adidas Stockholm Half » rapproche de la ligne
SEMI, vide, de Midnattsloppet. (« Northside Hospital Peachtree Road Race »,
dont l'ancien sponsor AJC n'est pas un partenaire connu, est regle par alias.)

**REGLE PERMANENTE — enrichir le module au fil du dashboard.** Le module ne
vaut que par ses cas. A chaque fois que le dashboard bouge :
- **renommage, regroupement ou nouvel evenement** : rien a faire pour les
  noms internes (lus dans ALL et `course_names.json`), mais ajouter dans
  `event_aliases.json` le nom sous lequel le catalogue exterieur connait
  l'epreuve s'il differe (nouveau sponsor, nom local) ;
- **rapprochement errone constate** (faux positif ou course ratee, dans un
  log du cron ou en Update 4D manuelle) : l'ajouter a
  `rapprochement_gold.json` avec la ligne attendue (ou `null`), puis corriger
  par alias ou par la regle en cause ;
- **nouvelle ville en francais dans l'Excel** : l'ajouter a `VILLES` avec sa
  forme locale ;
- **toujours relancer `python rapprochement.py --eval`** apres une
  modification du module et noter ici la precision et le rappel s'ils
  changent. Ne jamais accepter une regle qui fait baisser l'un des deux.

## Rapprochement des noms d'epreuve : par suite de mots

`memeEpreuve(a,b)` dans `generate_dashboard.py` est le seul critere utilise
pour rapprocher un nom d'epreuve d'une entree de `TIMES_DB`, `WINNERS`,
`TEMPS_*` ou `SP_PARTNERSHIPS`. Deux noms designent la meme epreuve si, une
fois accents et ponctuation retires, **la suite de mots du plus court se
retrouve telle quelle dans le plus long** (et pese au moins 12 caracteres).

L'ancien critere comparait les **10 a 15 premiers caracteres**, ce qui
rapprochait des epreuves sans rapport. Degats constates le 23 octobre :
- `Chester marathon` prenait les temps du `Adidas Manchester Marathon`
  (« chestermarathon » est contenu dans « adidasmanchestermarathon ») ;
- les partenaires du `Semi-Marathon de Boulogne-Billancourt` s'affichaient
  sur cinq autres semi-marathons francais ;
- un seul `Standard Chartered` servait huit epreuves de villes differentes ;
- `Media Maraton de Bogota` alimentait six epreuves espagnoles.

**Deuxieme regle, aussi importante** : quand la distance de la fiche est
connue, le repli par nom seul est interdit. Sans lui, la fiche du 5 km
recuperait la moyenne du semi (Vedanta Delhi Half, Madrid Medio Maraton,
NN CPC Loop Den Haag) et un chrono de 42K s'affichait sur une ligne de semi.
`TIMES_DB` est donc indexe **`nom|DISTANCE`**, les cles par nom seul ne
servant qu'aux epreuves dont aucune entree ne porte de distance.

Apres correction : 84 fiches portent un temps moyen (223 avant), 134 des
chronos vainqueurs (152), 289 epreuves des partenaires (305). Les 139
valeurs retirees venaient toutes d'une autre epreuve ou d'une autre
distance.

**Corollaire** : un nom mal orthographie dans un fichier annexe ne « passe »
plus. Trois epreuves ont du etre realignees sur l'onglet ALL dans
`sponsoring_data.json` (`City-Bay Fun Run` -> `City-Bay`,
`Wizz Air Venicemarathon` -> `Wizz Air Venice Marathon`,
`Tranquilidade Meia Maratona dos Descobrimentos` ->
`Generali Tranquilidade Meia Maratona Descobrimentos`). **Toujours ecrire le
nom exact de l'onglet ALL.**

## Etat actuel

- 180 evenements, 57.8% de remplissage total (48.3% pertinent)
- 906 lignes de chronos vainqueurs (84% avec au moins 1 temps)
- 137 temps moyens (Sporthive + Tracx)
- Base unifiee : 979 courses, 4.56M finishers
- Dashboard : 229 Ko
