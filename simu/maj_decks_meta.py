"""Met à jour les decks de la méta du simulateur à partir des tournois Limitless (pipeline, étape tournois).
Lit data/silver/meta_tournois.json (14 derniers jours) et :
  - écrit simu/meta_auto.json : nom, part (%) et % de victoires réel des decks retenus (lu par simuler.py) ;
  - crée la liste d'un deck qui entre dans la méta (simu/decks/meta/<id>.txt), sans toucher aux listes existantes ;
  - range dans decks/meta_archive les decks sortis de la méta.
Identifiants = ceux du carnet (carnet/meta), « - » remplacé par « _ ».
Exemple : py simu\\maj_decks_meta.py  (lancé chaque lundi par hebdo.bat, après le pipeline)"""
import json, re, shutil, sys
from collections import Counter
from datetime import datetime
from pathlib import Path

SIMU = Path(__file__).resolve().parent
RACINE = SIMU.parent
SOURCE = RACINE / "data" / "silver" / "meta_tournois.json"
DB = Path(r"D:\Github\deckgym-core\src\database.rs")
META_DIR, ARCHIVE = SIMU / "decks" / "meta", SIMU / "decks" / "meta_archive"
SORTIE = SIMU / "meta_auto.json"

PART_MIN = 0.8        # % des joueurs pour entrer dans la méta du simulateur
NB_MAX = 24           # au plus
TOUJOURS = {"l_fuecoco_ex_charizard"}   # decks gardés même sous le seuil (ma famille de deck)

# Nom Limitless -> id du carnet, pour les decks que le carnet nomme à la main (les autres : « l- » + nom anglais)
CARNET = {
    "mega altaria ex greninja": "altaria-amphinobi", "mega altaria ex espeon": "altaria-mentali",
    "greninja ex mega greninja ex": "amphinobiex-megaamphinobi", "vespiquen ex shuckle ex": "apireine-caratroc",
    "dedenne ex indeedee ex": "dedenne-wimessir", "mega charizard y ex fuecoco ex": "dracaufeu-chochodile",
    "mega charizard y ex entei ex": "dracaufeu-entei", "mega manectric ex heliolisk": "elecsprint-iguolta",
    "giratina ex dragonair": "giratina-draco", "hoopa ex mega absol ex": "hoopa-absol",
    "hoopa ex mega sableye ex": "hoopa-tenefix", "mega sceptile ex greninja": "jungko-amphinobi",
    "mega sceptile ex butterfree": "jungko-papilusion", "mega lucario ex lucario": "lucario-lucario",
    "mega greninja ex greninja ex": "megaamphinobi-amphinobiex", "mega greninja ex suicune ex": "megaamphinobi-suicune",
    "mega mewtwo x ex mew ex": "mewtwo-mew", "miraidon ex magnezone": "miraidon-magnezone",
    "umbreon mega absol ex": "noctali-absol", "umbreon mega sableye ex": "noctali-tenefix",
    "umbreon hydreigon": "noctali-trioxhydre", "umbreon ex umbreon": "noctaliex-noctali",
    "pikachu ex pawmot": "pikachu-pohmarmotte", "mega rayquaza ex dragonair": "rayquaza-draco",
    "suicune ex baxcalibur": "suicune-glaivodo", "hydreigon mega absol ex": "trioxhydre-absol",
}
# Noms français du carnet (carnet/meta) ; un deck inconnu garde le nom deviné par le pipeline, suivi de « (?) »
NOMS_FR = {
    "dracaufeu_entei": "Méga-Dracaufeu Y-ex / Entei-ex", "hoopa_absol": "Hoopa-ex / Méga-Absol-ex",
    "altaria_mentali": "Méga-Altaria-ex / Mentali", "altaria_amphinobi": "Méga-Altaria-ex / Amphinobi",
    "l_magnezone_miraidon_ex": "Magnézone / Miraidon-ex", "suicune_glaivodo": "Suicune-ex / Glaivodo",
    "l_entei_ex_charizard": "Entei-ex / Dracaufeu", "trioxhydre_absol": "Trioxhydre / Méga-Absol-ex",
    "apireine_caratroc": "Apireine-ex / Caratroc-ex", "l_chien_pao_ex_baxcalibur": "Baojian-ex / Glaivodo",
    "hoopa_tenefix": "Hoopa-ex / Méga-Ténéfix-ex", "lucario_lucario": "Méga-Lucario-ex / Lucario",
    "amphinobiex_megaamphinobi": "Amphinobi-ex / Méga-Amphinobi-ex", "dedenne_wimessir": "Dedenne-ex / Wimessir-ex",
    "megaamphinobi_amphinobiex": "Méga-Amphinobi-ex / Amphinobi-ex", "l_milotic_ex_eevee_ex": "Milobellus-ex / Évoli-ex",
    "l_mega_mewtwo_x_ex_mega_diancie_ex": "Méga-Mewtwo X-ex / Méga-Diancie-ex", "jungko_amphinobi": "Méga-Jungko-ex / Amphinobi",
    "noctali_trioxhydre": "Noctali / Trioxhydre", "giratina_draco": "Giratina-ex / Draco", "l_lopunny_raboot": "Lockpin / Lapyro",
    "elecsprint_iguolta": "Méga-Élecsprint-ex / Iguolta", "l_mega_skarmory_ex_mantyke": "Méga-Airmure-ex / Babimanta",
    "pikachu_pohmarmotte": "Pikachu-ex / Pohmarmotte", "l_fuecoco_ex_charizard": "Chochodile-ex / Dracaufeu",
    "mewtwo_mew": "Méga-Mewtwo X-ex / Mew-ex", "megaamphinobi_suicune": "Méga-Amphinobi-ex / Suicune-ex",
    "noctali_tenefix": "Noctali / Méga-Ténéfix-ex", "noctali_absol": "Noctali / Méga-Absol-ex",
    "miraidon_magnezone": "Miraidon-ex / Magnézone", "l_mega_tyranitar_ex": "Méga-Tyranocif-ex",
    "l_mega_tyranitar_ex_chingling": "Méga-Tyranocif-ex / Korillon", "l_pidgeot_umbreon": "Roucarnage / Noctali",
    "l_alolan_exeggutor_ex_ribombee": "Noadkoko d’Alola-ex / Rubombelle", "l_butterfree_mega_sceptile_ex": "Papilusion / Méga-Jungko-ex",
    "l_dragonair_mega_rayquaza_ex": "Draco / Méga-Rayquaza-ex", "l_mega_diancie_ex_carbink": "Méga-Diancie-ex / Strassie",
    "l_raikou_ex_pawmot": "Raikou-ex / Pohmarmotte", "l_azumarill_lopunny": "Azumarill / Lockpin",
    "l_greninja_mega_mewtwo_x_ex": "Amphinobi / Méga-Mewtwo X-ex",
}
SELECTABLE = {"Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting", "Darkness", "Metal"}


def id_carnet(nom_en):
    cle = nom_en.strip().lower()
    if cle in CARNET:
        return CARNET[cle]
    return "l-" + re.sub(r"[^a-z0-9]+", "-", cle.replace("'", "").replace("’", "")).strip("-")


def lire_db():
    """Code deckgym -> (nom anglais, types d'Énergie des attaques hors Incolore, type du Pokémon)."""
    t = DB.read_text(encoding="utf-8")
    debuts = list(re.finditer(r'Card::(Pokemon|Trainer)\((?:Pokemon|Trainer)Card \{\s*id: "([^"]+)"\.to_string\(\),\s*name: "([^"]+)"', t))
    res = {}
    for i, m in enumerate(debuts):
        fin = debuts[i + 1].start() if i + 1 < len(debuts) else len(t)
        bloc = t[m.end():fin]
        if m.group(1) == "Pokemon":
            couts = " ".join(re.findall(r"energy_required: vec!\[([^\]]*)\]", bloc))
            types = set(re.findall(r"EnergyType::(\w+)", couts)) - {"Colorless"}
            prim = re.search(r"energy_type: EnergyType::(\w+)", bloc)
            res[m.group(2)] = (m.group(3), sorted(types), prim.group(1) if prim else None)
        else:
            res[m.group(2)] = (m.group(3), [], None)
    return res


def energie(liste, db):
    """Types d'Énergie à déclarer : ceux que demandent les attaques, pondérés par le nombre de cartes."""
    c = Counter()
    for code, n in liste:
        _, types, prim = db.get(code, ("", [], None))
        for ty in types or ([prim] if prim in SELECTABLE else []):
            c[ty] += n
    top = [t for t, _ in c.most_common(2) if t in SELECTABLE]
    if len(top) == 2 and c[top[1]] < c[top[0]] / 3:      # 2e type marginal : un seul type
        top = top[:1]
    return ", ".join(top) or "Psychic"


def main():
    if not SOURCE.exists():
        sys.exit(f"Introuvable : {SOURCE} (lancer d'abord : py pipeline.py --etape tournois)")
    d = json.loads(SOURCE.read_text(encoding="utf-8"))
    db = lire_db()
    arch = sorted(d["archetypes"], key=lambda a: -a["part"])
    retenus, nouveaux = {}, []
    for a in arch:
        stem = id_carnet(a["nom_en"]).replace("-", "_")
        part = round(100 * a["part"], 2)
        if (part < PART_MIN or len(retenus) >= NB_MAX) and stem not in TOUJOURS:
            continue
        if stem in retenus or not a.get("liste_type"):
            continue
        retenus[stem] = [NOMS_FR.get(stem, a["nom"] + " (?)"), part, round(100 * a["wr"], 1) if a.get("wr") is not None else None]
        f = META_DIR / f"{stem}.txt"
        if not f.exists():
            arch_f = ARCHIVE / f.name
            if arch_f.exists():                                # retour dans la méta : on reprend l'ancienne liste
                shutil.move(str(arch_f), str(f))
            else:
                liste = [(cid.replace("-", " ", 1) if cid.count("-") == 1 else cid.rsplit("-", 1)[0] + " " + cid.rsplit("-", 1)[1], n)
                         for cid, n in a["liste_type"]]
                lignes = [f"Energy: {energie(liste, db)}"] + [f"{n} {db.get(c, (c,))[0]} {c}" for c, n in liste]
                f.write_text("\n".join(lignes) + "\n", encoding="utf-8")
                nouveaux.append(f"{NOMS_FR.get(stem, a['nom'] + ' (?)')} ({part} %)")
    for stem in TOUJOURS:
        if stem not in retenus and (META_DIR / f"{stem}.txt").exists():
            retenus[stem] = [NOMS_FR.get(stem, stem), 0.1, None]
    # Decks sortis de la méta : rangés à part (leurs résultats restent dans simulations.json)
    ARCHIVE.mkdir(exist_ok=True)
    sortis = []
    for f in META_DIR.glob("*.txt"):
        if f.stem not in retenus:
            shutil.move(str(f), str(ARCHIVE / f.name))
            sortis.append(f.stem)
    SORTIE.write_text(json.dumps({"le": datetime.now().isoformat(timespec="seconds"), "source": "Limitless",
                                  "du": d.get("du"), "au": d.get("au"), "tournois": d.get("tournois"),
                                  "decks": retenus}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Méta du simulateur : {len(retenus)} decks ({d.get('du')} au {d.get('au')}, {d.get('tournois')} tournois)")
    print("Nouveaux :", ", ".join(nouveaux) or "aucun")
    print("Sortis (archivés) :", ", ".join(sortis) or "aucun")


if __name__ == "__main__":
    main()
