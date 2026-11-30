"""Profil des défaites d'une de mes listes : parties enregistrées (replays deckgym), puis analyse.
Exemple : py -u defaites.py chochodile__choco_serena --num 100
Par défaut : ses 4 pires matchups d'après resultats/simulations.json. Les replays bruts sont
supprimés après analyse (sauf 3 défaites par matchup, pour le visualiseur). Aucune donnée perso."""
import argparse, json, os, re, shutil, subprocess, sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from simuler import MOTEUR, SIMU, SORTIE, META, LIBRE

DECKS = SIMU / "decks"
OUT = SIMU / "resultats"
NOMS = {**{k: v[0] for k, v in LIBRE.items()}, **{k: v[0] for k, v in META.items()}}


def fichier_adv(stem):
    for g in ("meta", "libre"):
        f = DECKS / g / f"{stem}.txt"
        if f.exists():
            return f
    sys.exit(f"Deck adverse introuvable : {stem}")


def pires(liste, k):
    res = json.loads(SORTIE.read_text(encoding="utf-8"))["matchups"]
    ms = sorted((v["pct"], v["adv"]) for c, v in res.items() if v["mes"] == liste)
    return [a for _, a in ms[:k]]


def nom_carte(cards, cid):
    c = cards.get(cid, {})
    c = c.get("Pokemon") or c.get("Trainer") or {}
    return c.get("name", cid)


def analyser(rep):
    """Une partie, vue du joueur 0 (ma liste)."""
    steps, cards = rep["steps"], rep["cards"]
    fin = rep.get("final_state") or steps[-1]["state"]
    out = rep.get("outcome")
    gagne = isinstance(out, dict) and out.get("Win") == 0
    nul = out == "Tie"
    premier = next((s["actor"] for s in steps if s["turn"] >= 1), 0) == 0
    # Main de départ (premier état) : Pokémon de Base et Énergie
    main0 = steps[0]["state"]["players"][0]["hand"] or []
    bases = sum(1 for c in main0 if (cards.get(c, {}).get("Pokemon") or {}).get("stage") == 0)
    # Mises K.O. subies : points adverses qui montent -> Pokémon disparu de mon jeu
    ko_subis, ko_donnes, prem_attaque = [], [], None
    etats = [s["state"] for s in steps] + [fin]
    for a, b in zip(etats, etats[1:]):
        av = [x["card"] for x in a["players"][0]["in_play"] if x]
        ap = [x["card"] for x in b["players"][0]["in_play"] if x]
        if b["points"][1] > a["points"][1]:
            partis = list((Counter(av) - Counter(ap)).elements())
            ko_subis.append((b["turn"], nom_carte(cards, partis[0]) if partis else "?"))
        if b["points"][0] > a["points"][0]:
            ko_donnes.append(b["turn"])
    for s in steps:
        if s["actor"] == 0 and s["options"] and s["options"][s["chosen"]]["text"].startswith("Attack("):
            prem_attaque = s["turn"]
            break
    main_fin = fin["players"][0]["hand"] or []
    return {"gagne": gagne, "nul": nul, "premier": premier, "tours": fin["turn"], "bases_depart": bases,
            "ko_subis": ko_subis, "ko_donnes": ko_donnes, "prem_attaque": prem_attaque,
            "points": fin["points"], "main_fin": [nom_carte(cards, c) for c in main_fin]}


def resume(parties):
    D = [p for p in parties if not p["gagne"] and not p["nul"]]
    n, nd = len(parties), len(D)
    moy = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    if not nd:
        V = [p for p in parties if p["gagne"]]
        return {"parties": n, "defaites": 0, "profil_victoires": {"victoires": len(V),
                "tour_fin_moy": moy([p["tours"] for p in V]), "ko_donnes_moy": moy([len(p["ko_donnes"]) for p in V]),
                "ko_subis_moy": moy([len(p["ko_subis"]) for p in V])}}
    prem_ko = Counter(p["ko_subis"][0][1] for p in D if p["ko_subis"])
    tous_ko = Counter(k for p in D for _, k in p["ko_subis"])
    en_main = Counter(c for p in D for c in set(p["main_fin"]))
    V = [p for p in parties if p["gagne"]]
    vict = {"victoires": len(V), "tour_fin_moy": moy([p["tours"] for p in V]),
            "ko_donnes_moy": moy([len(p["ko_donnes"]) for p in V]),
            "ko_subis_moy": moy([len(p["ko_subis"]) for p in V]),
            "pct_victoire_apres_t20": round(100 * sum(p["tours"] > 20 for p in V) / len(V)) if V else None,
            "points_moy": [moy([p["points"][0] for p in V]), moy([p["points"][1] for p in V])]}
    return {
        "parties": n, "defaites": nd, "profil_victoires": vict,
        "pct_defaites_en_2e": round(100 * sum(not p["premier"] for p in D) / nd),
        "pct_parties_en_2e": round(100 * sum(not p["premier"] for p in parties) / n),
        "tour_defaite_moy": moy([p["tours"] for p in D]),
        "tour_fin_victoires_moy": moy([p["tours"] for p in parties if p["gagne"]]),
        "pct_sans_attaque_avant_t4": round(100 * sum(p["prem_attaque"] is None or p["prem_attaque"] > 4 for p in D) / nd),
        "pct_main_1_base": round(100 * sum(p["bases_depart"] <= 1 for p in D) / nd),
        "pct_0_ko_donne": round(100 * sum(not p["ko_donnes"] for p in D) / nd),
        "premier_ko_subi": prem_ko.most_common(4),
        "ko_subis": tous_ko.most_common(5),
        "en_main_a_la_defaite": [(c, round(100 * k / nd)) for c, k in en_main.most_common(6)],
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("liste", help="nom du fichier dans decks/mes, sans .txt")
    p.add_argument("--adv", default="", help="decks adverses séparés par des virgules (défaut : les pires)")
    p.add_argument("--pires", type=int, default=4)
    p.add_argument("--num", type=int, default=100)
    p.add_argument("--ia", default="e,e")
    a = p.parse_args()
    mien = DECKS / "mes" / f"{a.liste}.txt"
    advs = [x for x in a.adv.split(",") if x] or pires(a.liste, a.pires)
    bilan = {"liste": a.liste, "le": datetime.now().isoformat(timespec="seconds"), "num": a.num, "matchups": {}}
    for adv in advs:
        rep_dir = OUT / "replays" / f"{a.liste}__{adv}"
        shutil.rmtree(rep_dir, ignore_errors=True)
        rep_dir.mkdir(parents=True)
        print(f"{NOMS.get(adv, adv)} : {a.num} parties enregistrées…", flush=True)
        r = subprocess.run([str(MOTEUR), "simulate", str(mien), str(fichier_adv(adv)), "--num", str(a.num),
                            "--players", a.ia, "--replay-dir", str(rep_dir), "-p", "-j", str(max(1, (os.cpu_count() or 2) // 2))],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print("  ÉCHEC :", (r.stdout + r.stderr).strip().splitlines()[-1:])
            continue
        parties, garder = [], []
        for f in rep_dir.glob("*.json"):
            try:
                x = analyser(json.loads(f.read_text(encoding="utf-8")))
            except Exception as e:
                print("  replay illisible :", f.name, e)
                continue
            parties.append(x)
            if not x["gagne"] and len(garder) < 3:
                garder.append(f)
        for f in rep_dir.glob("*.json"):       # on ne garde que 3 défaites pour le visualiseur
            if f not in garder:
                f.unlink()
        s = resume(parties)
        bilan["matchups"][adv] = {"nom": NOMS.get(adv, adv), **s}
        print(json.dumps(s, ensure_ascii=False))
    sortie = OUT / f"defaites_{a.liste}.json"
    sortie.write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Écrit :", sortie)


if __name__ == "__main__":
    main()
