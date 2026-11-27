# pokemon-bdd v3 — les données du Carnet de matchs

Objectif : atteindre le TOP 5000 en classée TCG Pocket. Ce pipeline alimente le Carnet de matchs avec des données fiables : le catalogue des cartes en français, leurs images et la méta des tournois.

## Les 5 étapes

| Étape | Source | Sortie |
|---|---|---|
| `cartes` | flibustier + TCGdex + référence FR (détail ci-dessous) | `data/silver/cartes_fr.json` |
| `images` | TCGdex (webp léger 245×337), sinon Limitless en anglais, sinon Poképédia (scans français) | dossier des images (Google Drive) |
| `logos` | Poképédia (logos français des extensions, png 480 px) | `data/gold/logos/` + `logos.json` |
| `tournois` | API Limitless (clé requise) | `data/silver/meta_tournois.json` |
| `export` | — | `data/gold/carnet_import.json` |

Les réponses des API sont gardées en cache dans `data/bronze` : au passage suivant, seules les nouveautés sont téléchargées.

### D'où viennent les cartes

- **Liste complète et caractéristiques** (type, stade, PV, retraite) : [flibustier](https://github.com/flibustier/pokemon-tcg-pocket-database) sur GitHub, à jour dès chaque extension.
- **Rareté exacte et boosters** : flibustier aussi (champ `rar` : C ◊, U ◊◊, R ◊◊◊, RR ◊◊◊◊, AR ☆, SR / SAR ☆☆, IM ☆☆☆, S ✦, SSR ✦✦, UR couronne, AN spéciale ; champ `boosters` traduit en français, ex. « Mewtwo », « Dracaufeu », « Méga-Léviator »). Les sources françaises ne donnent parfois que « diamant » ou « étoile » : le carnet s'appuie sur `rar`.
- **Noms et textes en français**, du plus fiable au moins fiable :
  1. TCGdex en français (traduction officielle, attaques et talents) ;
  2. `data/reference/cards_pocket_fr_2026-07.csv` : l'ancien catalogue français, figé au 20/07 (jusqu'à B3b). **À garder.** ;
  3. `config/noms_fr.json` : tes traductions à la main ;
  4. traduction automatique : réimpressions, espèces Pokémon (PokéAPI), Méga-, -ex, formes régionales, Team Rocket ;
  5. sinon le nom anglais, listé dans le journal pour que tu l'ajoutes à `config/noms_fr.json`.
- **Nom des extensions** : flibustier, sauf correction dans `config/config.json` → `extensions_fr` quand son nom français diffère du jeu (ex. A3 « Gardiens Astraux »).
- **Logos des extensions** : Poképédia (fichiers « Logo <nom> JCCP.png »), en français. Une extension sans logo est signalée dans le journal : son nom est alors à vérifier dans `extensions_fr`.
- **Images** : TCGdex en français, sinon en anglais. Pour les cartes que TCGdex n'a pas encore, l'image anglaise de Limitless sert de secours (liste dans `data/silver/images_secours.json`). En dernier recours, le scan français de Poképédia (png 245 px, liste dans `data/silver/images_pokepedia.json`), par exemple pour SP1 Premiers Partenaires. Dès que TCGdex publie son image, elle remplace le secours au passage suivant.
  - Les 3 Mew RGB de SP1 n'ont pas de numéro : leur correspondance (SP1-n1 vert, SP1-n2 rouge, SP1-n3 bleu) se règle dans `config/config.json` → `images.pokepedia.speciales`.

## Installation (une fois)

1. `pip install -r requirements.txt`
2. Copier `env.exemple` en `.env` et y coller la clé Limitless (sans clé, l'étape `tournois` est simplement ignorée).
3. Vérifier le dossier des images dans `config/config.json` (par défaut `I:\Mon Drive\pokemon-bdd\images`).
4. Ranger l'ancien pipeline : `python nettoyage.py` (tout part dans `_archive`, rien n'est supprimé).

## Lancer

- Double-clic sur `lancer_pipeline.bat`, ou `python pipeline.py`.
- Une seule étape : `python pipeline.py --etape images` (`cartes`, `images`, `logos`, `tournois`, `export`).
- Journal du jour : `data/logs/pipeline_AAAA-MM-JJ.log`.
- Le premier passage est long (détail de chaque carte et toutes les images, compte une demi-heure). Les suivants ne prennent que quelques minutes.

## Tâche planifiée Windows (chaque lundi à 7 h)

```
schtasks /create /tn "pokemon-bdd" /tr "D:\Github\pokemon-bdd\lancer_pipeline.bat" /sc weekly /d MON /st 07:00
```

La tâche tourne quand ta session est ouverte : c'est ce qui garantit que Google Drive (lecteur I:) est accessible.

## Dans le carnet

Sur PC, dans le carnet : Réglages → « Importer le catalogue » : choisir `data/gold/carnet_import.json`. Puis Réglages → Images des cartes → « Envoyer » : choisir le dossier des images. Seules les images absentes du carnet partent (la première fois, toutes : quelques minutes).

## Sécurité

- `.env` (clé Limitless) et `config/service_account.json` sont ignorés par Git.
- La clé part en en-tête HTTP : jamais dans une URL, ni dans le journal, ni dans le carnet.
- Aucune donnée personnelle n'est envoyée aux API : le pipeline ne fait que lire des données publiques.
- Images © The Pokémon Company : usage personnel, carnet privé.

## Structure

```
pipeline.py            orchestrateur des 5 étapes
etapes/                commun.py, e1_cartes.py, e2_images.py, e5_logos.py, e3_tournois.py, e4_export.py
config/config.json     sources, dossier des images, paramètres des tournois
config/noms_fr.json    traductions manuelles (nom anglais → nom français)
.env                   clé Limitless (à créer depuis env.exemple)
lancer_pipeline.bat    lancement manuel ou planifié
nettoyage.py           range l'ancien pipeline v2 dans _archive
data/                  reference (ancien catalogue FR, à garder), bronze (cache API), silver, gold (export), logs
```
