"""pokemon-bdd v3 — pipeline épuré pour le Carnet de matchs.

  1. cartes    TCGdex (français) : extensions, cartes et détails, avec cache
  2. images    TCGdex (français, sinon anglais), Limitless en secours : webp léger, incrémental
  3. logos     Poképédia : logos français des extensions, dans data/gold/logos
  4. tournois  Limitless : archétypes, part de la méta, listes types, matchups (clé dans .env)
  5. export    data/gold/carnet_import.json, à importer dans le carnet

Usage : python pipeline.py                 toutes les étapes
        python pipeline.py --etape images  une seule étape
        python pipeline.py --force         retélécharge le détail des cartes déjà en cache et les logos
"""
import argparse
import sys
import time

from etapes import commun, e1_cartes, e2_images, e3_tournois, e4_export, e5_logos
from etapes.commun import log

ETAPES = {
    "cartes": lambda cfg, a: e1_cartes.executer(cfg, force=a.force),
    "images": lambda cfg, a: e2_images.executer(cfg),
    "logos": lambda cfg, a: e5_logos.executer(cfg, force=a.force),
    "tournois": lambda cfg, a: e3_tournois.executer(cfg),
    "export": lambda cfg, a: e4_export.executer(cfg),
}


def main():
    p = argparse.ArgumentParser(description="pokemon-bdd v3 : cartes FR, images, logos, méta des tournois, export carnet")
    p.add_argument("--etape", choices=list(ETAPES) + ["tout"], default="tout")
    p.add_argument("--force", action="store_true", help="retélécharger le détail des cartes déjà en cache et les logos")
    a = p.parse_args()

    commun.preparer_journal()
    cfg = commun.charger_config()
    debut = time.time()
    log.info("=" * 60)
    log.info("pokemon-bdd v3 — étape(s) : %s", a.etape)
    log.info("=" * 60)

    echecs = []
    for nom, fonction in ETAPES.items():
        if a.etape not in ("tout", nom):
            continue
        log.info("--- %s", nom.upper())
        try:
            fonction(cfg, a)
        except Exception as e:                       # une étape en échec n'empêche pas l'export des autres données
            echecs.append(nom)
            log.error("[ÉCHEC] %s : %s", nom, commun.masquer(e))

    duree = time.time() - debut
    if echecs:
        log.error("Terminé en %.0f s avec %d étape(s) en échec : %s", duree, len(echecs), ", ".join(echecs))
        return 1
    log.info("Terminé en %.0f s, sans erreur.", duree)
    return 0


if __name__ == "__main__":
    sys.exit(main())
