"""Étape 4 — Export pour le carnet : un seul fichier, data/gold/carnet_import.json.

Contient les extensions, le catalogue des cartes en français (rareté exacte, boosters, chemin de chaque image :
TCGdex, secours Limitless ou Poképédia) et, si l'étape tournois a tourné, la méta des tournois. Aucune donnée personnelle.
"""
from datetime import datetime

from .commun import RACINE, SILVER, lire_json, log, sauver_json
from .e2_images import chemin_image, dossier_images, lire_manifeste, lire_pokepedia


def executer(cfg):
    cat = lire_json(SILVER / "cartes_fr.json")
    if not cat:
        raise RuntimeError("cartes_fr.json absent : lance d'abord l'étape « cartes »")
    meta = lire_json(SILVER / "meta_tournois.json")
    dossier = dossier_images(cfg)
    secours_ids, _ = lire_manifeste()
    pokepedia = lire_pokepedia()

    cartes, nb_secours, nb_pp = [], 0, 0
    for c in cat["cartes"]:
        x = {k: v for k, v in c.items() if k != "url_img" and v not in ("", None, [])}
        # Image de secours (Limitless, anglais) : signalée au carnet seulement si le fichier est bien dans le dossier
        if not x.get("img") and c["id"] in secours_ids and (dossier / chemin_image(c)).is_file():
            x.update({"img": chemin_image(c), "img_lang": "en", "img_src": "limitless"})
            nb_secours += 1
        # Scan français de Poképédia (cartes qu'aucune autre source n'a, ex. SP1)
        elif not x.get("img") and c["id"] in pokepedia and (dossier / pokepedia[c["id"]]).is_file():
            x.update({"img": pokepedia[c["id"]], "img_lang": "fr", "img_src": "pokepedia"})
            nb_pp += 1
        cartes.append(x)

    export = {
        "format": "carnet-pocket-import",
        "version": 1,
        "genere_le": datetime.now().astimezone().isoformat(timespec="seconds"),
        "images": {"dossier": str(dossier), "qualite": cfg["images"].get("qualite", "low"),
                   "format": cfg["images"].get("format", "webp")},
        "extensions": cat["extensions"],
        "cartes": cartes,
        "meta": meta,
    }
    chemin = RACINE / cfg["export"]["fichier"]
    sauver_json(chemin, export, compact=True)
    taille = chemin.stat().st_size / 1024
    avec = sum(1 for c in cartes if c.get("img"))
    log.info("Export : %s (%d Ko) — %d cartes, %d avec image (dont %d Limitless, %d Poképédia), méta des tournois %s",
             chemin, taille, len(cartes), avec, nb_secours, nb_pp, f"du {meta['du']} au {meta['au']}" if meta else "absente")
    return {"fichier": str(chemin), "ko": round(taille), "cartes": len(cartes), "images": avec,
            "secours": nb_secours, "pokepedia": nb_pp, "meta": bool(meta)}
