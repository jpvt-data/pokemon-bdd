"""Étape 3 — Méta des tournois (API Limitless) : archétypes, part de la méta, listes, matchups.

Les tournois et leurs classements sont publics : l'API Limitless répond sans clé (limite de débit plus basse).
Une clé (LIMITLESS_API_KEY dans .env, jamais ailleurs) relève seulement cette limite ; sans clé, on ralentit les appels.
Sortie : data/silver/meta_tournois.json
"""
from collections import Counter, defaultdict
from datetime import date, timedelta

from .commun import BRONZE, SILVER, Http, cle, lire_json, log, nom_fichier, sauver_json

CACHE = BRONZE / "limitless"


class IndexCartes:
    """Relie une carte d'une liste Limitless (extension + numéro, ou nom anglais) au catalogue français."""

    def __init__(self, cartes, alias):
        self.par_id = {c["id"]: c for c in cartes}
        self.exts = {c["ext"].upper(): c["ext"] for c in cartes}
        self.par_nom_en = {}
        for c in cartes:
            self.par_nom_en.setdefault(cle(c.get("nom_en")), c["id"])
        self.alias = {k.upper(): v for k, v in (alias or {}).items()}
        self.inconnues = Counter()

    def identifiant(self, e):
        if isinstance(e.get("id"), str) and e["id"] in self.par_id:
            return e["id"]
        ext = str(e.get("set") or e.get("setCode") or e.get("set_code") or "").strip()
        num = e.get("number", e.get("num", e.get("localId")))
        if ext and num not in (None, ""):
            ext = self.alias.get(ext.upper(), ext)
            ext = self.exts.get(ext.upper(), ext)
            try:
                cid = f"{ext}-{int(str(num).strip()):03d}"
            except ValueError:
                cid = f"{ext}-{num}"
            if cid in self.par_id:
                return cid
        nom = cle(e.get("name"))
        if nom in self.par_nom_en:
            return self.par_nom_en[nom]
        self.inconnues[f"{ext} {num} {e.get('name', '')}".strip()] += 1
        return None

    def liste(self, decklist):
        """Liste de tournoi (structure variable selon le jeu) → [[id_carte, nombre], …]."""
        entrees = []

        def visiter(x):
            if isinstance(x, list):
                for y in x:
                    visiter(y)
            elif isinstance(x, dict):
                if any(k in x for k in ("count", "quantity", "amount")) and any(k in x for k in ("set", "number", "name", "id")):
                    entrees.append(x)
                else:
                    for v in x.values():
                        visiter(v)

        visiter(decklist)
        total = Counter()
        for e in entrees:
            cid = self.identifiant(e)
            if cid:
                try:
                    total[cid] += int(e.get("count") or e.get("quantity") or e.get("amount") or 1)
                except (TypeError, ValueError):
                    total[cid] += 1
        return sorted([cid, n] for cid, n in total.items())


def _tournois_recents(http, base, lim, limite):
    """Tournois de la période. L'API est supposée trier du plus récent au plus ancien."""
    recents = []
    for page in range(1, lim.get("pages_max", 30) + 1):
        lot = http.get_json(f"{base}/tournaments", params={"game": lim["jeu"], "limit": 50, "page": page})
        if not lot:
            if page == 1:
                jeux = http.get_json(f"{base}/games") or []
                ids = ", ".join(str(j.get("id")) for j in jeux if isinstance(j, dict))
                raise RuntimeError(f"aucun tournoi pour le jeu « {lim['jeu']} ». Jeux connus de l'API : {ids or '?'}")
            break
        dans = [t for t in lot if (t.get("date") or "")[:10] >= limite]
        recents.extend(dans)
        if page == 1 and not dans:
            dates = sorted((t.get("date") or "")[:10] for t in lot)
            log.warning("  [!!] page 1 : tournois du %s au %s, aucun depuis le %s (tri de l'API à vérifier)",
                        dates[0], dates[-1], limite)
        if len(dans) < len(lot):
            break
    return recents


def _cache_ou_api(http, url, fichier, definitif):
    if definitif:
        d = lire_json(fichier)
        if d is not None:
            return d
    d = http.get_json(url)
    if d is not None and definitif:
        sauver_json(fichier, d, compact=True)
    return d


def _nom_fr(frequences, index, nom_en):
    """Nom français d'un archétype : ses 2 Pokémon-ex les plus joués, sinon ses Pokémon les plus joués."""
    pokes = [(f["freq"] * f["moy"], index.par_id[f["id"]]) for f in frequences
             if f["id"] in index.par_id and index.par_id[f["id"]].get("cat") == "pokemon"]
    pokes.sort(key=lambda x: -x[0])
    noms = []
    for _, c in [p for p in pokes if p[1].get("ex")] + [p for p in pokes if not p[1].get("ex")]:
        if c["nom"] not in noms:
            noms.append(c["nom"])
        if len(noms) == 2:
            break
    return " / ".join(noms) or nom_en


def executer(cfg):
    lim = cfg["limitless"]
    cle_api = cfg["_env"].get("LIMITLESS_API_KEY", "")
    base = lim["base"].rstrip("/")
    if cle_api:
        http = Http(delai=lim.get("delai_s", 0.3), entetes={"X-Access-Key": cle_api})   # clé en en-tête, jamais dans l'URL
    else:
        log.info("Tournois : sans clé Limitless, accès public (appels ralentis)")
        http = Http(delai=max(1.0, lim.get("delai_s", 0.3)), entetes={})
    catalogue = lire_json(SILVER / "cartes_fr.json") or {"cartes": []}
    index = IndexCartes(catalogue["cartes"], lim.get("alias_sets"))

    aujourdhui = date.today()
    limite = (aujourdhui - timedelta(days=lim.get("jours", 14))).isoformat()
    recents = _tournois_recents(http, base, lim, limite)

    # Format : celui de la config, sinon le plus courant (écarte les formats à règles spéciales)
    formats = Counter(t.get("format") or "?" for t in recents)
    log.info("  formats vus : %s", ", ".join(f"{f} ×{n}" for f, n in formats.most_common()) or "aucun")
    garder = set(lim.get("formats") or ([formats.most_common(1)[0][0]] if formats else []))
    retenus = [t for t in recents if (t.get("format") or "?") in garder and (t.get("players") or 0) >= lim.get("min_joueurs", 16)]
    retenus.sort(key=lambda t: -(t.get("players") or 0))
    retenus = retenus[: lim.get("max_tournois", 120)]
    log.info("  %d tournois retenus (format %s, %d joueurs et plus, depuis le %s)",
             len(retenus), "/".join(sorted(garder)) or "?", lim.get("min_joueurs", 16), limite)

    arch, joueurs_total, echantillon = {}, 0, False
    matchups = defaultdict(lambda: [0, 0, 0])          # (a, b) avec a < b : [victoires a, victoires b, égalités]
    for t in retenus:
        tid = str(t["id"])
        definitif = (t.get("date") or "")[:10] <= (aujourdhui - timedelta(days=3)).isoformat()
        st = _cache_ou_api(http, f"{base}/tournaments/{tid}/standings", CACHE / f"{nom_fichier(tid)}_standings.json", definitif) or []
        pa = _cache_ou_api(http, f"{base}/tournaments/{tid}/pairings", CACHE / f"{nom_fichier(tid)}_pairings.json", definitif) or []

        deck_de = {}
        for p in st:
            deck = p.get("deck") or {}
            did = deck.get("id") or cle(deck.get("name"))
            if not did:
                continue
            a = arch.setdefault(did, {"id": did, "nom_en": deck.get("name", ""), "icones": deck.get("icons") or [],
                                      "joueurs": 0, "v": 0, "d": 0, "n": 0, "top8": 0, "listes": []})
            a["joueurs"] += 1
            joueurs_total += 1
            rec = p.get("record") or {}
            a["v"] += rec.get("wins") or 0
            a["d"] += rec.get("losses") or 0
            a["n"] += rec.get("ties") or 0
            if isinstance(p.get("placing"), int) and p["placing"] <= 8:
                a["top8"] += 1
            deck_de[str(p.get("player"))] = did
            if p.get("decklist"):
                liste = index.liste(p["decklist"])
                if liste:
                    a["listes"].append({"placing": p.get("placing") or 9999, "taille": t.get("players") or 0, "cartes": liste})
                elif not echantillon:                  # structure inattendue : on garde un exemple pour adapter
                    sauver_json(CACHE / "echantillon_decklist.json", p["decklist"])
                    log.warning("  [!!] liste de tournoi illisible, exemple enregistré : %s", CACHE / "echantillon_decklist.json")
                    echantillon = True

        for m in pa:
            p1, p2, w = str(m.get("player1") or ""), str(m.get("player2") or ""), str(m.get("winner"))
            d1, d2 = deck_de.get(p1), deck_de.get(p2)
            if not p1 or not p2 or not d1 or not d2 or d1 == d2:
                continue                                 # bye, deck inconnu ou miroir
            a, b = sorted((d1, d2))
            r = matchups[(a, b)]
            if w == "0":
                r[2] += 1
            elif w in (p1, p2):
                gagnant = d1 if w == p1 else d2
                r[0 if gagnant == a else 1] += 1

    # Synthèse par archétype
    sortie = []
    for a in sorted(arch.values(), key=lambda x: -x["joueurs"])[: lim.get("max_archetypes", 60)]:
        listes = a.pop("listes")
        presence, somme = Counter(), Counter()
        for l in listes:
            for cid, n in l["cartes"]:
                presence[cid] += 1
                somme[cid] += n
        frequences = [{"id": cid, "freq": round(presence[cid] / len(listes), 3), "moy": round(somme[cid] / presence[cid], 2)}
                      for cid in presence] if listes else []
        frequences.sort(key=lambda f: (-f["freq"], -f["moy"], f["id"]))
        meilleure = min(listes, key=lambda l: (l["placing"], -l["taille"]))["cartes"] if listes else []
        jeux = a["v"] + a["d"] + a["n"]
        a.update({
            "nom": _nom_fr(frequences, index, a["nom_en"]),
            "part": round(a["joueurs"] / joueurs_total, 4) if joueurs_total else 0,
            "wr": round(a["v"] / jeux, 4) if jeux else None,
            "nb_listes": len(listes),
            "liste_type": meilleure,
            "frequences": frequences[:30],
        })
        sortie.append(a)

    garde = {a["id"] for a in sortie}
    mu = [{"a": a, "b": b, "va": r[0], "vb": r[1], "n": r[2]}
          for (a, b), r in sorted(matchups.items()) if a in garde and b in garde and sum(r)]
    meta = {"source": "Limitless", "jeu": lim["jeu"], "format": "/".join(sorted(garder)),
            "du": limite, "au": aujourdhui.isoformat(), "tournois": len(retenus), "joueurs": joueurs_total,
            "parties": sum(m["va"] + m["vb"] + m["n"] for m in mu), "archetypes": sortie, "matchups": mu}
    sauver_json(SILVER / "meta_tournois.json", meta)

    if index.inconnues:
        log.warning("  [!!] %d cartes de listes non reconnues (ex. %s)", sum(index.inconnues.values()),
                    ", ".join(k for k, _ in index.inconnues.most_common(3)))
    log.info("Tournois : %d tournois, %d joueurs, %d archétypes, %d matchups, %d appels Limitless",
             meta["tournois"], joueurs_total, len(sortie), len(mu), http.nb_appels)
    return {"tournois": meta["tournois"], "joueurs": joueurs_total, "archetypes": len(sortie), "matchups": len(mu)}
