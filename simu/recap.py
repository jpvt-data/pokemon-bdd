"""Récap des simulations pour le cloud : simu/recap/recap.json et recap.md.
Lit resultats/simulations.json (même en cours de passage). Aucune donnée perso."""
import json
from datetime import datetime
from pathlib import Path

from simuler import META, LIBRE, WR_LIMITLESS, SORTIE, SIMU

RECAP = SIMU / "recap"
IDS = SIMU / "ids_carnet.json"   # lien fichier -> liste et deck du carnet


def joli(stem):
    # "chochodile__choco_serena" -> "Chochodile · Choco Serena"
    return " · ".join(p.replace("_", " ").strip().capitalize() for p in stem.split("__"))


def pondere(res, groupe):
    num = den = 0
    for adv, (_, w) in groupe.items():
        if adv in res:
            num += res[adv] * w
            den += w
    return (round(num / den, 1) if den else None), sum(a in res for a in groupe)


def main():
    if not SORTIE.exists():
        return
    d = json.loads(SORTIE.read_text(encoding="utf-8"))
    par_liste = {}
    for k, v in d.get("matchups", {}).items():
        a, b = k.split("|")
        par_liste.setdefault(a, {})[b] = v["pct"]

    ids = json.loads(IDS.read_text(encoding="utf-8")) if IDS.exists() else {}
    carnet = lambda s: s.replace("_", "-")   # id carnet d'un deck méta ou libre
    listes, tournoi = [], []
    actives = {f.stem for f in (SIMU / "decks" / "mes").glob("*.txt")}   # listes rangées dans mes_archive : hors récap
    for a, res in par_liste.items():
        if a not in META and a not in actives:
            continue
        m, nm = pondere(res, META)
        l, nl = pondere(res, LIBRE)
        brut = round(sum(res.values()) / len(res), 1)
        ligne = {"id": a, "nom": META.get(a, (joli(a),))[0], "meta": m, "meta_n": nm,
                 "libre": l, "libre_n": nl, "brut": brut,
                 "contre": {carnet(b): p for b, p in res.items()}}
        if a in META:  # deck de la méta dans le tournoi
            ligne["wr_limitless"] = WR_LIMITLESS.get(a)
            ligne["deck"] = carnet(a)
            tournoi.append(ligne)
        else:
            if a in ids:
                ligne["liste"], ligne["deck"] = ids[a]
            listes.append(ligne)

    cle = lambda x: (x["meta"] is None, -(x["meta"] or 0))
    listes.sort(key=cle)
    tournoi.sort(key=cle)
    out = {"genere_le": datetime.now().isoformat(timespec="seconds"),
           "matchups_faits": len(d.get("matchups", {})),
           "nb_meta": len(META), "nb_libre": len(LIBRE),
           "noms_adv": {carnet(k): v[0] for k, v in {**META, **LIBRE}.items()},
           "mes_listes": listes, "tournoi_meta": tournoi}
    RECAP.mkdir(exist_ok=True)
    (RECAP / "recap.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    # Résumé lisible
    L = [f"# Récap simulations — {out['genere_le']}", "",
         f"{out['matchups_faits']} matchups faits. 500 parties par matchup (±4 points).", ""]
    for titre, rows in (("Mes listes", listes), ("Tournoi de la méta", tournoi)):
        L += [f"## {titre}", "", "| Deck | Méta | Libre | Brut | Fait | Limitless |", "|---|---|---|---|---|---|"]
        for r in rows:
            L.append(f"| {r['nom']} | {r['meta'] if r['meta'] is not None else '—'} | "
                     f"{r['libre'] if r['libre'] is not None else '—'} | {r['brut']} | "
                     f"{r['meta_n']}/{len(META)} méta · {r['libre_n']}/{len(LIBRE)} libre | "
                     f"{r.get('wr_limitless') or '—'} |")
        L.append("")
    (RECAP / "recap.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
