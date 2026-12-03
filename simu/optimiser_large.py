"""Optimiseur large d'une de mes listes : on ne touche qu'aux Dresseurs (jamais aux Pokémon).
Entonnoir :
  1. tous les échanges « 1 Dresseur de ma liste -> 1 Dresseur candidat », peu de parties (tri grossier)
  2. les meilleurs échanges rejoués avec beaucoup de parties (confirmation)
  3. les 2 meilleurs échanges compatibles combinés
Adversaires : les 8 decks les plus joués de la méta (pondérés par leurs parts Limitless).
Exemple : py -u optimiser_large.py wimessir__controle_lippoutou --max-heures 4
Sortie : resultats/optim_<liste>.json + résumé dans la console. Aucune donnée perso."""
import argparse, json, sys, time, tempfile
from collections import Counter
from pathlib import Path

from simuler import META, SIMU, simuler

DECKS = SIMU / "decks"
CAND = json.loads((SIMU / "optim" / "candidats.json").read_text(encoding="utf-8"))
NOMS = CAND["noms"]                     # code deckgym -> nom anglais (Dresseurs)
# Dresseurs liés à un type ou à une famille : inutiles hors de ce type
LIE = {"Flame Patch": "Fire", "Misty": "Water", "Inflatable Boat": "Water", "Clemont": "Lightning",
       "Clemont's Backpack": "Lightning", "Light Ball": "Lightning", "Metal Core Barrier": "Metal",
       "Steel Apron": "Metal", "Leaf Cape": "Grass", "Fragrant Forest": "Grass", "Korrina": "Fighting",
       "Arena of Antiquity": "Fighting", "Lisia": "Colorless", "Rainbow Cave": "Fire", "Soothing Shore": "Water"}


def lire_deck(f):
    energie, cartes = None, Counter()
    for l in Path(f).read_text(encoding="utf-8").splitlines():
        l = l.strip()
        if not l:
            continue
        if l.lower().startswith("energy:"):
            energie = l.split(":", 1)[1].strip()
            continue
        n, reste = l.split(" ", 1)
        mots = reste.rsplit(" ", 2)              # nom, extension, numéro
        cartes[(mots[0], f"{mots[1]} {mots[2]}")] += int(n)
    return energie, cartes


def ecrire_deck(energie, cartes, dossier, nom):
    f = Path(dossier) / f"{nom}.txt"
    f.write_text(f"Energy: {energie}\n" + "\n".join(f"{n} {nom_} {code}" for (nom_, code), n in cartes.items() if n > 0) + "\n",
                 encoding="utf-8")
    return f


def evaluer(f, advs, num, ia):
    """% de victoires pondéré par les parts de la méta (et le détail par adversaire)."""
    det, num_p, den = {}, 0, 0
    for a in advs:
        try:
            v, d, nuls = simuler(f, DECKS / "meta" / f"{a}.txt", num, ia)
        except Exception as e:
            print(f"    échec contre {a} : {e}", flush=True)
            continue
        p = 100 * v / max(1, v + d + nuls)
        det[a] = round(p, 1)
        num_p += p * META[a][1]; den += META[a][1]
    return (round(num_p / den, 2) if den else None), det


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("liste")
    ap.add_argument("--adv", type=int, default=8, help="nombre de decks de la méta (les plus joués)")
    ap.add_argument("--num1", type=int, default=50, help="parties par matchup, tour de tri")
    ap.add_argument("--num2", type=int, default=300, help="parties par matchup, confirmation")
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--max-heures", type=float, default=5)
    ap.add_argument("--ia", default="e,e")
    ap.add_argument("--retire", default="", help="ne tester que ces Dresseurs (noms anglais séparés par des virgules)")
    ap.add_argument("--suffixe", default="", help="ajouté au nom du fichier de sortie")
    ap.add_argument("--contre", default="", help="adversaires imposés : id[:poids] séparés par des virgules (ex. lucario_lucario:1,dracaufeu_entei:2)")
    a = ap.parse_args()
    t0 = time.time()
    energie, base = lire_deck(DECKS / "mes" / f"{a.liste}.txt")
    advs = [k for k, _ in sorted(META.items(), key=lambda x: -x[1][1])[: a.adv]]
    if a.contre:                                   # adversaires choisis, poids optionnel : id[:poids]
        advs = []
        for x in (y.strip() for y in a.contre.split(",") if y.strip()):
            k, _, w = x.partition(":")
            advs.append(k)
            META[k] = ((META.get(k) or (k,))[0], float(w or 1))
    dresseurs = [k for k in base if k[1] in NOMS]
    if a.retire:
        voulus = {x.strip() for x in a.retire.split(",")}
        dresseurs = [k for k in dresseurs if k[0] in voulus]
    noms_base = {k[0] for k in base}
    cands = []
    for code in CAND["candidats"]:
        nom = NOMS[code]
        if LIE.get(nom) and LIE[nom] != energie and nom not in noms_base:
            continue
        if nom == "Rare Candy" and nom not in noms_base:
            continue
        cands.append((nom, code))
    print(f"{a.liste} : {len(dresseurs)} Dresseurs retirables x {len(cands)} candidats, {len(advs)} adversaires", flush=True)
    tmp = tempfile.mkdtemp(prefix="optim_")
    sortie = SIMU / "resultats" / f"optim_{a.liste}{a.suffixe}.json"
    res = {"liste": a.liste, "adversaires": advs, "num1": a.num1, "num2": a.num2}

    ref = ecrire_deck(energie, base, tmp, "base")
    res["base"], res["base_detail"] = evaluer(ref, advs, a.num2, a.ia)
    print(f"Référence (liste actuelle) : {res['base']} %", flush=True)

    # 1. Tri : chaque échange 1 contre 1
    essais = []
    for r in dresseurs:
        for c in cands:
            if c[0] == r[0]:
                continue
            nouv = base.copy(); nouv[r] -= 1
            if sum(n for k, n in nouv.items() if k[0] == c[0]) >= 2:
                continue                                  # 2 exemplaires max par nom
            nouv[c] += 1
            essais.append((r, c, nouv))
    print(f"Tour 1 : {len(essais)} échanges à {a.num1} parties", flush=True)
    tri = []
    for i, (r, c, nouv) in enumerate(essais, 1):
        if time.time() - t0 > a.max_heures * 3600 * 0.7:
            print("Budget de temps atteint, tri arrêté", flush=True)
            break
        s, _ = evaluer(ecrire_deck(energie, nouv, tmp, "v"), advs, a.num1, a.ia)
        if s is not None:
            tri.append({"retire": r[0], "ajoute": c[0], "code": c[1], "score": s})
            print(f"[{i}/{len(essais)}] -{r[0]} +{c[0]} : {s} %", flush=True)
        res["tri"] = sorted(tri, key=lambda x: -x["score"])
        sortie.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")

    # 2. Confirmation des meilleurs
    conf = []
    for x in res.get("tri", [])[: a.top]:
        nouv = base.copy()
        r = next(k for k in base if k[0] == x["retire"]); nouv[r] -= 1; nouv[(x["ajoute"], x["code"])] += 1
        s, det = evaluer(ecrire_deck(energie, nouv, tmp, "v"), advs, a.num2, a.ia)
        conf.append({**x, "score": s, "detail": det, "gain": round(s - res["base"], 2)})
        print(f"Confirmé : -{x['retire']} +{x['ajoute']} : {s} % ({s - res['base']:+.1f})", flush=True)
    res["confirmes"] = sorted(conf, key=lambda x: -x["score"])

    # 3. Combinaison des 2 meilleurs échanges compatibles
    bons = [x for x in res["confirmes"] if x["gain"] > 0]
    for i in range(len(bons)):
        for j in range(i + 1, len(bons)):
            x, y = bons[i], bons[j]
            nouv = base.copy()
            ok = True
            for z in (x, y):
                r = next(k for k in base if k[0] == z["retire"])
                if nouv[r] <= 0:
                    ok = False
                nouv[r] -= 1; nouv[(z["ajoute"], z["code"])] += 1
            if not ok or any(sum(n for k, n in nouv.items() if k[0] == nm) > 2 for nm in {k[0] for k in nouv}):
                continue
            s, det = evaluer(ecrire_deck(energie, nouv, tmp, "v"), advs, a.num2, a.ia)
            res["combinaison"] = {"echanges": [x, y], "score": s, "detail": det, "gain": round(s - res["base"], 2)}
            print(f"Combinaison : -{x['retire']} +{x['ajoute']} et -{y['retire']} +{y['ajoute']} : {s} %", flush=True)
            break
        if "combinaison" in res:
            break
    res["duree_min"] = round((time.time() - t0) / 60)
    sortie.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Écrit :", sortie, flush=True)


if __name__ == "__main__":
    main()
