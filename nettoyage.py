"""Range l'ancien pipeline (v2) dans _archive/AAAA-MM-JJ/. Rien n'est supprimé : tout reste récupérable.

Usage : python nettoyage.py        affiche la liste puis demande confirmation
        python nettoyage.py --oui  sans confirmation
Quand le nouveau pipeline tourne bien, tu peux supprimer le dossier _archive.
"""
import shutil
import sys
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent

A_RANGER = [
    "00_MASTER.ipynb", "01_SETUP_BDD.ipynb", "02_POCKET_CARDS.ipynb", "03_DECKS.ipynb",
    "config/sources.json", "config/sheets_ids.json", "config/service_account.json",
    "data/raw", "data/processed", "data/exports", "assets",
]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cible = RACINE / "_archive" / date.today().isoformat()
    presents = [p for p in A_RANGER if (RACINE / p).exists()]
    anciens_logs = sorted((RACINE / "data" / "logs").glob("output_*.ipynb"))
    if not presents and not anciens_logs:
        print("Rien à ranger : l'ancien pipeline est déjà archivé.")
        return 0

    print(f"À ranger dans {cible} :")
    for p in presents:
        print("  -", p)
    for f in anciens_logs:
        print("  -", f.relative_to(RACINE).as_posix())
    if "--oui" not in sys.argv and input("Confirmer ? (o/n) ").strip().lower() not in ("o", "oui"):
        print("Annulé, rien n'a bougé.")
        return 1

    for p in presents:
        dest = cible / p
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(RACINE / p), str(dest))
    for f in anciens_logs:
        dest = cible / f.relative_to(RACINE)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(f), str(dest))
    print(f"OK : {len(presents) + len(anciens_logs)} éléments rangés.")

    if "config/service_account.json" in presents:
        print("\nSÉCURITÉ : la clé du compte de service Google n'est plus utilisée.")
        print("  1. Révoque-la : console Google Cloud > IAM et administration > Comptes de service > Clés.")
        print("  2. Puis supprime _archive (ou au moins ce fichier) : un fichier de clé ne doit pas traîner.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
