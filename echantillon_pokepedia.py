"""Échantillon : récupère le wikitext Poképédia de quelques cartes Pocket (pour écrire le lecteur des textes).
Lancer depuis la racine du dépôt : py echantillon_pokepedia.py
Sortie : data/bronze/pokepedia/echantillon/<titre>.txt (rien d'autre, aucune donnée perso)."""
from etapes.commun import BRONZE, Http

API = "https://www.pokepedia.fr/api.php"
PAGES = ["Chochodile-ex (Fusion Double 025)",       # Pokémon-ex, 2 attaques
         "Rubombelle (Fusion Double 015)",          # talent
         "Choix de Serena (Fusion Double 127)",     # Supporter
         "Évoluroc (Fusion Double 123)",            # Outil
         "Voile Transparent (Domination Céleste 149)"]
sortie = BRONZE / "pokepedia" / "echantillon"
sortie.mkdir(parents=True, exist_ok=True)
http = Http(delai=1.0)
for p in PAGES:
    d = http.get_json(API, params={"action": "parse", "page": p, "prop": "wikitext", "format": "json"}) or {}
    txt = ((d.get("parse") or {}).get("wikitext") or {}).get("*")
    print(("ok   " if txt else "absent ") + p)
    if txt:
        (sortie / (p.replace("/", "_") + ".txt")).write_text(txt, encoding="utf-8")
