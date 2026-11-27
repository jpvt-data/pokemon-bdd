"""Étape 2 — Images des cartes, en webp léger.

1. TCGdex : version légère 245×337, en français sinon en anglais.
2. En secours, pour les cartes que TCGdex n'a pas encore : Limitless (image anglaise, petit format).
   Dès que TCGdex publie l'image d'une de ces cartes, elle remplace celle de Limitless au passage suivant.
3. En dernier recours : Poképédia (scans français, png 245 px), pour les cartes qu'aucune autre source n'a
   (ex. SP1 Premiers Partenaires). Remplacée elle aussi dès que TCGdex publie l'image.

Téléchargement incrémental : une image déjà présente n'est jamais retéléchargée.
Dossier cible : config « images.dossier » (Google Drive par défaut, règle du projet).
Les images restent sous droits The Pokémon Company : usage personnel, carnet privé.
"""
import os
import re
from collections import Counter
from pathlib import Path

from .commun import RACINE, SILVER, Http, lire_json, log, nom_fichier, sauver_json

MANIFESTE = SILVER / "images_secours.json"   # cartes dont l'image vient de Limitless + code d'extension qui marche
MANIF_PP = SILVER / "images_pokepedia.json"  # cartes dont l'image vient de Poképédia : identifiant → chemin dans le dossier
ESSAIS_VIDES = 8                             # images introuvables d'affilée avant de laisser une extension de côté


def dossier_images(cfg):
    """Dossier configuré ; repli dans data/images si le lecteur (ex. Google Drive) n'est pas monté."""
    brut = str(cfg["images"]["dossier"])
    lecteur = re.match(r"^[A-Za-z]:[\\/]", brut)               # chemin Windows du type I:\...
    if lecteur and (os.name != "nt" or not Path(brut[:3]).exists()):
        repli = RACINE / "data" / "images"
        log.warning("  [!!] lecteur %s introuvable : images rangées dans %s", brut[:2], repli)
        return repli
    voulu = Path(brut)
    return voulu if voulu.is_absolute() else RACINE / voulu       # chemin relatif = relatif au projet


def chemin_image(carte):
    """Chemin de l'image dans le dossier : extension/identifiant.webp (le carnet relie l'image à la carte par ce nom)."""
    return f"{nom_fichier(carte['ext'])}/{nom_fichier(carte['id'])}.webp"


def codes_secours(cfg, ext):
    """Codes d'extension à essayer chez Limitless, du plus probable au moins probable."""
    voulu = ((cfg["images"].get("secours") or {}).get("codes") or {}).get(ext)
    candidats = [voulu, ext, ext.replace("-", ""), ext.upper()]
    if ext.upper().startswith("P-"):
        candidats.append("PROMO-" + ext[2:].upper())
    return list(dict.fromkeys(c for c in candidats if c))


def lire_manifeste():
    m = lire_json(MANIFESTE, {}) or {}
    return set(m.get("ids", [])), dict(m.get("codes", {}))


def sauver_manifeste(ids, codes):
    sauver_json(MANIFESTE, {"ids": sorted(ids), "codes": dict(sorted(codes.items()))})


def lire_pokepedia():
    return dict((lire_json(MANIF_PP, {}) or {}).get("images", {}))


def sauver_pokepedia(images):
    sauver_json(MANIF_PP, {"images": dict(sorted(images.items()))})


def _fichiers_pokepedia(http, pp, nom_ext):
    """Scans d'une extension sur Poképédia (catégorie « Scan de carte de … ») : nom du fichier → URL de la vignette."""
    params = {"action": "query", "format": "json", "generator": "categorymembers", "gcmtype": "file", "gcmlimit": "500",
              "gcmtitle": pp.get("categorie", "Catégorie:Scan de carte de {nom}").format(nom=nom_ext),
              "prop": "imageinfo", "iiprop": "url", "iiurlwidth": str(pp.get("largeur", 245))}
    fichiers = {}
    for _ in range(10):                                   # pagination MediaWiki (« continue »)
        d = http.get_json(pp["api"], params=params) or {}
        for page in ((d.get("query") or {}).get("pages") or {}).values():
            info = (page.get("imageinfo") or [{}])[0]
            url = info.get("thumburl") or info.get("url")
            if url:
                fichiers[str(page.get("title", "")).split(":", 1)[-1]] = url
        if not d.get("continue"):
            break
        params.update(d["continue"])
    return fichiers


def _id_pokepedia(fichier, ext, speciales):
    """« Carte Premiers Partenaires 001.png » → SP1-001 ; « … Mew vert.png » → identifiant donné dans la config."""
    nom = re.sub(r"\.(png|jpe?g|webp)$", "", fichier, flags=re.IGNORECASE)
    for cid, suffixe in speciales.items():
        if cid.rsplit("-", 1)[0] == ext and nom.lower().endswith(" " + suffixe.lower()):
            return cid
    m = re.search(r"\s(\d{1,3})$", nom)
    return f"{ext}-{int(m.group(1)):03d}" if m else None


def secours_pokepedia(cfg, cat, dossier, avec_image, images, n):
    """3. Cartes encore sans image : scans français de Poképédia, extension par extension."""
    pp = cfg["images"].get("pokepedia") or {}
    if not pp.get("api"):
        return
    noms = {e["id"]: e.get("nom") or e["id"] for e in cat.get("extensions", [])}
    besoin = {}
    for c in cat["cartes"]:
        if c["id"] in avec_image:
            continue
        if c["id"] in images and (dossier / images[c["id"]]).is_file():
            n["deja"] += 1
            continue
        besoin.setdefault(c.get("ext") or "", []).append(c["id"])
    if not besoin:
        return
    http = Http(delai=pp.get("delai_s", 0.5))
    speciales = pp.get("speciales") or {}
    for ext, ids in besoin.items():
        try:
            fichiers = _fichiers_pokepedia(http, pp, noms.get(ext, ext))
        except Exception as e:
            log.warning("  [!!] Poképédia %s indisponible (%s)", ext, e)
            continue
        urls = {}
        for f, url in fichiers.items():
            cid = _id_pokepedia(f, ext, speciales)
            if cid:
                urls[cid] = url
        trouvees = 0
        for cid in ids:
            url = urls.get(cid)
            if not url:
                continue
            suffixe = (re.search(r"\.(png|jpe?g|webp)$", url, re.IGNORECASE) or [".png"])[0].lower()
            relatif = f"{nom_fichier(ext)}/{nom_fichier(cid)}{suffixe}"
            try:
                if http.telecharger(url, dossier / relatif):
                    images[cid] = relatif
                    trouvees += 1
            except Exception as e:
                n["erreurs"] += 1
                if n["erreurs"] <= 5:
                    log.warning("  [!!] %s : %s", cid, e)
        n["pokepedia"] += trouvees
        if trouvees or fichiers:
            log.info("  Poképédia (scans français) : %s %d/%d", ext, trouvees, len(ids))
    sauver_pokepedia(images)


def executer(cfg):
    im = cfg["images"]
    sec = im.get("secours") or {}
    cat = lire_json(SILVER / "cartes_fr.json")
    if not cat:
        raise RuntimeError("cartes_fr.json absent : lance d'abord l'étape « cartes »")
    dossier = dossier_images(cfg)
    http = Http(delai=im.get("delai_s", 0.1))
    http_secours = Http(delai=sec.get("delai_s", im.get("delai_s", 0.1)))
    suffixe = f"/{im.get('qualite', 'low')}.{im.get('format', 'webp')}"
    maxi = im.get("max_par_passage", 5000)
    secours_ids, codes = lire_manifeste()
    images_pp = lire_pokepedia()
    avec_image, coupe = set(), False

    n = Counter()
    trouvees, ratees, abandon = Counter(), Counter(), {}

    def present(cible):
        return cible.exists() and cible.stat().st_size > 0

    def signaler(cid, e):
        n["erreurs"] += 1
        if n["erreurs"] <= 5:
            log.warning("  [!!] %s : %s", cid, e)

    for c in cat["cartes"]:
        if n["tcgdex"] + n["secours"] + n["absentes"] >= maxi:
            log.info("  limite de %d téléchargements atteinte : la suite au prochain passage", maxi)
            coupe = True
            break

        # 1. TCGdex (remplace aussi une image de secours Limitless dès que TCGdex a la sienne)
        if c.get("url_img") and c.get("img"):
            cible = dossier / c["img"]
            remplacer = c["id"] in secours_ids
            if present(cible) and not remplacer:
                n["deja"] += 1
                avec_image.add(c["id"])
                continue
            try:
                if http.telecharger(c["url_img"] + suffixe, cible):
                    n["tcgdex"] += 1
                    avec_image.add(c["id"])
                    if remplacer:
                        secours_ids.discard(c["id"])
                        n["remplacees"] += 1
                    if c["id"] in images_pp:                  # TCGdex a publié l'image : le scan Poképédia part
                        (dossier / images_pp.pop(c["id"])).unlink(missing_ok=True)
                        n["remplacees"] += 1
                elif not present(cible):
                    n["absentes"] += 1
                else:
                    avec_image.add(c["id"])
            except Exception as e:                   # une image en échec ne bloque pas les autres
                signaler(c["id"], e)
            continue

        # 2. Secours Limitless : cartes que TCGdex n'a pas encore (sauf celles déjà servies par Poképédia)
        if c["id"] in images_pp and present(dossier / images_pp[c["id"]]):
            n["deja"] += 1
            avec_image.add(c["id"])
            continue
        num, ext = c.get("num"), c.get("ext") or ""
        if not sec.get("url") or not isinstance(num, int) or num < 0:
            n["sans"] += 1                           # pas de numéro exploitable (ex. cartes spéciales SP1-n1)
            continue
        cible = dossier / chemin_image(c)
        if present(cible):
            n["deja"] += 1
            secours_ids.add(c["id"])
            avec_image.add(c["id"])
            trouvees[ext] += 1
            continue
        if ext in abandon:
            n["sans"] += 1
            continue
        essais = [codes[ext]] if ext in codes else codes_secours(cfg, ext)
        ok = False
        for code in essais:
            try:
                ok = http_secours.telecharger(sec["url"].format(code=code, num=num), cible, absents=(403, 404))
            except Exception as e:
                signaler(c["id"], e)
                break
            if ok:
                codes[ext] = code
                break
        if ok:
            n["secours"] += 1
            trouvees[ext] += 1
            secours_ids.add(c["id"])
            avec_image.add(c["id"])
            if n["secours"] % 200 == 0:              # sauvegarde régulière : rien de perdu si le passage s'arrête
                sauver_manifeste(secours_ids, codes)
        else:
            n["absentes"] += 1
            ratees[ext] += 1
            if not trouvees[ext] and ext not in codes and ratees[ext] >= ESSAIS_VIDES:
                abandon[ext] = essais
                log.warning("  [!!] %s : aucune image chez Limitless (codes essayés : %s), extension laissée de côté",
                            ext, ", ".join(essais))

    sauver_manifeste(secours_ids, codes)
    if not coupe:
        secours_pokepedia(cfg, cat, dossier, avec_image, images_pp, n)
    if trouvees or ratees:
        log.info("  Limitless (images anglaises) : %s", ", ".join(
            f"{e} {trouvees[e]}" + (f" (+{ratees[e]} introuvables)" if ratees[e] else "")
            for e in sorted(set(trouvees) | set(ratees))))
    log.info("Images : %d déjà là, %d téléchargées chez TCGdex (dont %d remplacent une image de secours), "
             "%d en secours chez Limitless, %d chez Poképédia, %d introuvables, %d erreurs, %d cartes sans numéro — %s",
             n["deja"], n["tcgdex"], n["remplacees"], n["secours"], n["pokepedia"], n["absentes"], n["erreurs"], n["sans"], dossier)
    return {"dossier": str(dossier), "deja": n["deja"], "nouvelles": n["tcgdex"], "secours": n["secours"],
            "pokepedia": n["pokepedia"], "remplacees": n["remplacees"], "absentes": n["absentes"], "erreurs": n["erreurs"],
            "sans": n["sans"]}
