"""Étape — Logos des extensions, en français.

Source : Poképédia, fichiers « Logo <nom français> JCCP.png » (catégorie « Logo d'extension du JCC Pokémon Pocket » ;
les Promo, rangées hors catégorie, sont demandées par leur titre). Vignette png de 480 px de large au plus :
quelques dizaines de Ko par logo.

Téléchargement incrémental : un logo déjà présent n'est pas retéléchargé (--force pour tout reprendre).
Sortie : data/gold/logos/<extension>.png et data/gold/logos/logos.json (extension → fichier, nom, taille).
Le carnet s'en sert pour reconnaître une extension d'un coup d'œil (Collection, Méta).
Logos © The Pokémon Company : usage personnel, carnet privé.
"""
import re
from collections import Counter
from datetime import datetime

from .commun import GOLD, SILVER, Http, cle, lire_json, log, nom_fichier, sauver_json

DOSSIER = GOLD / "logos"
INDEX = DOSSIER / "logos.json"


def _nom_du_titre(titre, gabarit):
    """« Fichier:Logo Fusion Double JCCP.png » → « Fusion Double » ; None si le fichier ne suit pas le gabarit."""
    fichier = str(titre).split(":", 1)[-1]
    avant, _, apres = gabarit.partition("{nom}")
    if fichier.lower().startswith(avant.lower()) and fichier.lower().endswith(apres.lower()):
        return fichier[len(avant):len(fichier) - len(apres)].strip() or None
    return None


def _ranger(pages, gabarit, trouves):
    """Ajoute à « trouves » les logos d'une réponse MediaWiki : clé du nom (sans accents) → nom, URL, taille."""
    for page in (pages or {}).values():
        info = (page.get("imageinfo") or [{}])[0]
        url = info.get("thumburl") or info.get("url")
        nom = _nom_du_titre(page.get("title", ""), gabarit)
        if url and nom:
            trouves[cle(nom)] = {"nom": nom, "url": url,
                                 "l": info.get("thumbwidth") or info.get("width"),
                                 "h": info.get("thumbheight") or info.get("height")}


def _demander(http, lg, gabarit, params, trouves):
    base = {"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|size",
            "iiurlwidth": str(lg.get("largeur", 480))}
    base.update(params)
    for _ in range(10):                                   # pagination MediaWiki (« continue »)
        d = http.get_json(lg["api"], params=base) or {}
        _ranger((d.get("query") or {}).get("pages"), gabarit, trouves)
        if not d.get("continue"):
            break
        base.update(d["continue"])


def _logos_disponibles(http, lg, gabarit, noms):
    """Logos de la catégorie, puis ceux encore manquants demandés par leur titre (ex. les Promo)."""
    trouves = {}
    _demander(http, lg, gabarit, {"generator": "categorymembers", "gcmtype": "file", "gcmlimit": "500",
                                  "gcmtitle": lg.get("categorie", "Catégorie:Logo d'extension du JCC Pokémon Pocket")}, trouves)
    manquants = [n for n in noms if cle(n) not in trouves]
    for i in range(0, len(manquants), 40):                # 50 titres au plus par appel
        titres = "|".join("Fichier:" + gabarit.format(nom=n.replace("’", "'")) for n in manquants[i:i + 40])
        _demander(http, lg, gabarit, {"titles": titres}, trouves)
    return trouves


def executer(cfg, force=False):
    lg = cfg.get("logos") or {}
    if not lg.get("api"):
        log.info("  pas de source configurée (config « logos ») : étape ignorée")
        return {"logos": 0}
    cat = lire_json(SILVER / "cartes_fr.json")
    if not cat:
        raise RuntimeError("cartes_fr.json absent : lance d'abord l'étape « cartes »")
    officiels = cfg.get("extensions_fr") or {}            # nom officiel quand celui du catalogue diffère du jeu
    exts = [(e["id"], officiels.get(e["id"]) or e.get("nom") or e["id"]) for e in cat.get("extensions", [])]
    gabarit = lg.get("fichier", "Logo {nom} JCCP.png")
    http = Http(delai=lg.get("delai_s", 0.5))
    dispo = _logos_disponibles(http, lg, gabarit, [nom for _, nom in exts])

    anciens = {} if force else dict((lire_json(INDEX, {}) or {}).get("logos", {}))
    logos, sans, n = {}, [], Counter()
    for ext, nom in exts:
        info = dispo.get(cle(nom))
        ancien = anciens.get(ext)
        if ancien and (DOSSIER / ancien.get("fichier", "")).is_file() and (not info or ancien.get("url") == info["url"]):
            logos[ext] = ancien                           # déjà là (ou Poképédia ne répond plus pour celui-ci)
            n["deja"] += 1
            continue
        if not info:
            sans.append(f"{ext} {nom}")
            continue
        suffixe = (re.search(r"\.(png|jpe?g|webp|svg)$", info["url"], re.IGNORECASE) or [".png"])[0].lower()
        fichier = f"{nom_fichier(ext)}{suffixe}"
        try:
            if http.telecharger(info["url"], DOSSIER / fichier):
                logos[ext] = {"fichier": fichier, "nom": info["nom"], "l": info["l"], "h": info["h"], "url": info["url"]}
                n["nouveaux"] += 1
            else:
                sans.append(f"{ext} {nom}")
        except Exception as e:                            # un logo en échec ne bloque pas les autres
            n["erreurs"] += 1
            log.warning("  [!!] %s : %s", ext, e)

    sauver_json(INDEX, {"genere_le": datetime.now().astimezone().isoformat(timespec="seconds"),
                        "source": lg.get("source", "Poképédia"), "logos": logos})
    log.info("Logos : %d déjà là, %d téléchargés, %d sans logo, %d erreurs — %s",
             n["deja"], n["nouveaux"], len(sans), n["erreurs"], DOSSIER)
    if sans:
        log.warning("  [!!] sans logo chez Poképédia (nom à vérifier, config « extensions_fr ») : %s", ", ".join(sans))
    return {"logos": len(logos), "nouveaux": n["nouveaux"], "sans": sans, "erreurs": n["erreurs"]}
