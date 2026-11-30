"""Simule mes listes (simu/decks/mes) contre les decks de la méta (simu/decks/meta) avec deckgym.

Usage : py simu\\simuler.py                         toutes mes listes contre la méta, 500 parties par matchup
        py simu\\simuler.py --adv libre             contre les decks croisés en libre (simu/decks/libre)
        py simu\\simuler.py --adv tout              les deux
        py simu\\simuler.py --tournoi               tournoi de la méta : quel deck est le meilleur en théorie
        py simu\\simuler.py --mes choco_serena      seulement les listes dont le nom contient « choco_serena »
        py simu\\simuler.py --num 1000 --ia e,e     plus de parties / autre IA
Résultats : simu/resultats/simulations.json (repris là où il s'était arrêté) et un tableau en fin de passage.
Aucune donnée personnelle : seules des listes de cartes entrent dans le moteur.
"""
import argparse, json, os, re, subprocess, sys, time
from datetime import datetime
from pathlib import Path

SIMU = Path(__file__).resolve().parent
MOTEUR_DIR = Path(r"D:\Github\deckgym-core")
MOTEUR = MOTEUR_DIR / "target" / "release" / "deckgym.exe"
SORTIE = SIMU / "resultats" / "simulations.json"
TIMEOUT = 900   # secondes max par matchup
COEURS = max(1, (os.cpu_count() or 2) // 2)   # calcul en parallèle sur la moitié des cœurs

# Méta Limitless C1 (carnet/meta, 27/11) : nom français et part des tournois en %
META = {
    "dracaufeu_entei": ("Méga-Dracaufeu Y-ex / Entei-ex", 12.67),
    "suicune_glaivodo": ("Suicune-ex / Glaivodo", 7.14),
    "hoopa_absol": ("Hoopa-ex / Méga-Absol-ex", 6.75),
    "noctali_trioxhydre": ("Noctali / Trioxhydre", 5.18),
    "apireine_caratroc": ("Apireine-ex / Caratroc-ex", 5.13),
    "lucario_lucario": ("Méga-Lucario-ex / Lucario", 5.07),
    "altaria_amphinobi": ("Méga-Altaria-ex / Amphinobi", 5.05),
    "altaria_mentali": ("Méga-Altaria-ex / Mentali", 4.88),
    "l_magnezone_miraidon_ex": ("Magnézone / Miraidon-ex", 4.75),
    "megaamphinobi_amphinobiex": ("Méga-Amphinobi-ex / Amphinobi-ex", 3.95),
    "giratina_draco": ("Giratina-ex / Draco", 3.46),
    "elecsprint_iguolta": ("Méga-Élecsprint-ex / Iguolta", 3.07),
    "amphinobiex_megaamphinobi": ("Amphinobi-ex / Méga-Amphinobi-ex", 2.82),
    "mewtwo_mew": ("Méga-Mewtwo X-ex / Mew-ex", 2.38),
    "trioxhydre_absol": ("Trioxhydre / Méga-Absol-ex", 2.38),
    "jungko_amphinobi": ("Méga-Jungko-ex / Amphinobi", 2.19),
    "l_mega_mewtwo_x_ex_mega_diancie_ex": ("Méga-Mewtwo X-ex / Méga-Diancie-ex", 1.77),
    "megaamphinobi_suicune": ("Méga-Amphinobi-ex / Suicune-ex", 1.68),
    "pikachu_pohmarmotte": ("Pikachu-ex / Pohmarmotte", 1.57),
    "l_mega_skarmory_ex_mantyke": ("Méga-Airmure-ex / Babimanta", 0.86),
    "l_fuecoco_ex_charizard": ("Chochodile-ex / Dracaufeu", 0.10),
}

# % de victoires réels en tournoi (Limitless, carnet/meta du 27/11) : un grand écart avec le simulé = l'IA joue mal ce deck
WR_LIMITLESS = {"dracaufeu_entei": 50.6, "suicune_glaivodo": 51.6, "hoopa_absol": 53.5, "noctali_trioxhydre": 46.9,
    "apireine_caratroc": 53.0, "lucario_lucario": 50.3, "altaria_amphinobi": 53.5, "altaria_mentali": 54.6,
    "l_magnezone_miraidon_ex": 53.9, "megaamphinobi_amphinobiex": 44.0, "giratina_draco": 49.7, "elecsprint_iguolta": 50.4,
    "amphinobiex_megaamphinobi": 48.2, "mewtwo_mew": 48.1, "trioxhydre_absol": 54.6, "jungko_amphinobi": 51.1,
    "l_mega_mewtwo_x_ex_mega_diancie_ex": 50.0, "megaamphinobi_suicune": 44.7, "pikachu_pohmarmotte": 44.5,
    "l_mega_skarmory_ex_mantyke": 43.5, "l_fuecoco_ex_charizard": 57.6}

# Decks croisés en mode libre depuis le 17/11 (mes combats, carnet), hors méta ci-dessus : nom et nombre de rencontres
LIBRE = {
    "l_pidgeot_umbreon": ("Roucarnage / Noctali", 5),
    "noctali_absol": ("Noctali / Méga-Absol-ex", 4),
    "l_gengar_darkrai": ("Ectoplasma / Darkrai", 4),
    "l_galvantula_pawmot": ("Mygavolt / Pohmarmotte", 3),
    "l_mega_charizard_x_ex_entei_ex": ("Méga-Dracaufeu X-ex / Entei-ex", 2),
    "noctaliex_noctali": ("Noctali-ex / Noctali", 2),
    "l_mega_sableye_ex_darkrai_ex": ("Méga-Ténéfix-ex / Darkrai-ex", 2),
    "l_mega_dragonite_ex_dragonite": ("Méga-Dracolosse-ex / Dracolosse", 2),
    "l_flygon_ex": ("Libégon-ex", 2),
    "l_lopunny_raboot": ("Lockpin / Lapyro", 2),
    "l_ho_oh_ex_charizard": ("Ho-Oh-ex / Dracaufeu", 2),
    "l_mega_tyranitar_ex_chingling": ("Méga-Tyranocif-ex / Korillon", 2),
    "l_mega_tyranitar_ex": ("Méga-Tyranocif-ex", 2),
    "l_entei_ex_charizard": ("Entei-ex / Dracaufeu", 2),
    "noctali_tenefix": ("Noctali / Méga-Ténéfix-ex", 1),
    "l_indeedee_ex": ("Wimessir-ex (contrôle)", 1),
}


# Méta automatique (simu/meta_auto.json, écrit chaque lundi par maj_decks_meta.py) : remplace les valeurs ci-dessus
_auto = SIMU / "meta_auto.json"
if _auto.exists():
    try:
        _d = json.loads(_auto.read_text(encoding="utf-8"))["decks"]
        META = {k: (v[0], v[1]) for k, v in _d.items()}
        WR_LIMITLESS = {k: v[2] for k, v in _d.items() if v[2] is not None}
    except Exception as _e:
        print("meta_auto.json illisible, méta de secours :", _e)


def modifie_depuis(f, le):
    """Vrai si la liste f a été modifiée après la simulation (le, ISO) : il faut la resimuler."""
    try:
        return datetime.fromtimestamp(Path(f).stat().st_mtime) > datetime.fromisoformat(le)
    except Exception:
        return False

def version_moteur():
    try:
        r = subprocess.run(["git", "-C", str(MOTEUR_DIR), "log", "-1", "--format=%h %cs"],
                           capture_output=True, text=True, timeout=30)
        return r.stdout.strip() or "?"
    except Exception:
        return "?"


def simuler(a, b, num, ia):
    """Lance deckgym et lit « Player 0 won: X (P%) » dans sa sortie."""
    r = subprocess.run([str(MOTEUR), "simulate", str(a), str(b), "--num", str(num), "--players", ia, "-v", "-p", "-j", str(COEURS)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=TIMEOUT)   # une partie qui tourne en boucle ne bloque plus tout
    texte = r.stdout + r.stderr
    def lire(qui):
        m = re.search(qui + r" won: ([\d,]+)", texte)
        return int(m.group(1).replace(",", "")) if m else None
    v, d = lire("Player 0"), lire("Player 1")
    m = re.search(r"Draws: ([\d,]+)", texte)
    nuls = int(m.group(1).replace(",", "")) if m else 0
    if r.returncode != 0 or v is None or d is None:
        raise RuntimeError(texte.strip().splitlines()[-1] if texte.strip() else f"code {r.returncode}")
    return v, d, nuls


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mes", default="", help="filtre sur le nom de mes listes")
    p.add_argument("--num", type=int, default=500)
    p.add_argument("--ia", default="e,e")
    p.add_argument("--adv", default="meta", choices=["meta", "libre", "tout"], help="decks adverses")
    p.add_argument("--tournoi", action="store_true",
                   help="tournoi de la méta : chaque deck de la méta (et mes listes) contre chaque deck de la méta")
    p.add_argument("--refaire", action="store_true", help="refaire les matchups déjà simulés")
    a = p.parse_args()
    if not MOTEUR.exists():
        sys.exit(f"Moteur introuvable : {MOTEUR} (lancer cargo build --release dans {MOTEUR_DIR})")

    mes = sorted(f for f in (SIMU / "decks" / "mes").glob("*.txt") if a.mes in f.stem)
    if a.tournoi:
        a.adv = "meta"
        mes = sorted((SIMU / "decks" / "meta").glob("*.txt"), key=lambda f: -META.get(f.stem, ("", 0))[1]) + mes
    groupes = ["meta", "libre"] if a.adv == "tout" else [a.adv]
    poids_de = {"meta": META, "libre": LIBRE}
    meta = [f for g in groupes for f in sorted((SIMU / "decks" / g).glob("*.txt"),
                                                key=lambda f, g=g: -poids_de[g].get(f.stem, ("", 0))[1])]
    NOMS = {**{k: v[0] for k, v in LIBRE.items()}, **{k: v[0] for k, v in META.items()}}
    res = json.loads(SORTIE.read_text(encoding="utf-8")) if SORTIE.exists() else {"matchups": {}}
    moteur = version_moteur()
    total, fait, debut = len(mes) * len(meta), 0, time.time()
    print(f"{len(mes)} liste(s) x {len(meta)} decks adverses, {a.num} parties chacun, IA {a.ia}, moteur {moteur}")

    for m in mes:
        for o in meta:
            cle = f"{m.stem}|{o.stem}"
            fait += 1
            deja = res["matchups"].get(cle)
            if deja and not a.refaire and deja.get("n", 0) >= a.num and deja.get("ia") == a.ia \
                    and not (modifie_depuis(m, deja.get("le", "")) or modifie_depuis(o, deja.get("le", ""))):
                continue
            inverse = res["matchups"].get(f"{o.stem}|{m.stem}")
            if m.parent.name == "meta" and (m.stem == o.stem or (inverse and inverse.get("ia") == a.ia
                                                                 and inverse.get("n", 0) >= a.num and not inverse.get("deduit"))):
                if m.stem == o.stem:
                    v = d = a.num // 2; nuls = a.num - 2 * v
                else:
                    v, d, nuls = inverse["d"], inverse["v"], inverse["nuls"]
                n = v + d + nuls
                res["matchups"][cle] = {"mes": m.stem, "adv": o.stem, "v": v, "d": d, "nuls": nuls, "n": n,
                                        "pct": round(100 * v / n, 1), "ia": a.ia, "moteur": moteur, "deduit": True,
                                        "le": datetime.now().isoformat(timespec="seconds")}
                continue
            try:
                v, d, nuls = simuler(m, o, a.num, a.ia)
            except Exception as e:
                print(f"[{fait}/{total}] {m.stem} contre {o.stem} : ÉCHEC {e}")
                continue
            n = v + d + nuls
            res["matchups"][cle] = {"mes": m.stem, "adv": o.stem, "v": v, "d": d, "nuls": nuls, "n": n,
                                    "pct": round(100 * v / n, 1), "ia": a.ia, "moteur": moteur,
                                    "le": datetime.now().isoformat(timespec="seconds")}
            SORTIE.parent.mkdir(parents=True, exist_ok=True)
            SORTIE.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
            reste = (time.time() - debut) / fait * (total - fait) / 60
            print(f"[{fait}/{total}] {m.stem} contre {NOMS.get(o.stem, o.stem)} : {100*v/n:.0f} %  (reste ~{reste:.0f} min)")

    # Tableau par groupe : % moyen pondéré (parts Limitless pour la méta, rencontres pour le libre), pire et meilleur matchup
    res.setdefault("indicateurs", {})
    for g in groupes:
        P = poids_de[g]
        titre = "LA MÉTA DES TOURNOIS (pondéré par les parts Limitless)" if g == "meta" else "MES ADVERSAIRES EN LIBRE (pondéré par mes rencontres)"
        print(f"\nINDICATEUR FACE À {titre}, simulé")
        lignes = []
        for m in mes:
            ms = [x for x in res["matchups"].values() if x["mes"] == m.stem and x["adv"] in P]
            if not ms:
                continue
            poids = sum(P[x["adv"]][1] for x in ms)
            score = sum(x["pct"] * P[x["adv"]][1] for x in ms) / poids
            pire = min(ms, key=lambda x: x["pct"]); meilleur = max(ms, key=lambda x: x["pct"])
            v, d, n = (sum(x[c] for x in ms) for c in ("v", "d", "n"))
            lignes.append((score, m.stem, len(ms), pire, meilleur, v, d, n))
        for score, nom, k, pire, meilleur, v, d, n in sorted(lignes, reverse=True):
            print(f"{score:5.1f} % pondéré | {100*v/n:5.1f} % brut ({v} V - {d} D sur {n} parties)  {nom}  ({k} matchups)"
                  f"\n         pire : {NOMS[pire['adv']]} {pire['pct']:.0f} %   meilleur : {NOMS[meilleur['adv']]} {meilleur['pct']:.0f} %")
        res["indicateurs"][g] = {nom: {"pondere": round(score, 1), "brut": round(100 * v / n, 1), "v": v, "d": d, "n": n}
                                 for score, nom, k, pire, meilleur, v, d, n in lignes}
    if a.tournoi:
        print("\nCLASSEMENT DU TOURNOI SIMULÉ (face à la méta, pondéré par les parts Limitless)")
        print("   simulé | Limitless réel | deck")
        rang = []
        for m in mes:
            ms = [x for x in res["matchups"].values() if x["mes"] == m.stem and x["adv"] in META]
            if len(ms) < len(META):
                continue
            score = sum(x["pct"] * META[x["adv"]][1] for x in ms) / sum(META[x["adv"]][1] for x in ms)
            rang.append((score, m))
        for i, (score, m) in enumerate(sorted(rang, key=lambda t: -t[0]), 1):
            reel = WR_LIMITLESS.get(m.stem)
            nom = META[m.stem][0] if m.parent.name == "meta" else f"* MA LISTE {m.stem}"
            print(f"{i:2d}. {score:5.1f} % | {(str(reel) + ' %') if reel else '   —  ':>8} | {nom}")
        res["tournoi"] = {("meta:" if m.parent.name == "meta" else "mes:") + m.stem: round(score, 1) for score, m in rang}
    res["genere_le"] = datetime.now().isoformat(timespec="seconds")
    SORTIE.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
