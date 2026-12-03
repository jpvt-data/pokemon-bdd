"""Étape 1 — Catalogue des cartes TCG Pocket, en français.

Liste complète des cartes et caractéristiques (type, stade, PV, retraite) : flibustier (GitHub),
à jour à chaque extension. Nom et textes en français, du plus fiable au moins fiable :
  1. TCGdex en français (traduction officielle, attaques et talents compris)
  2. catalogue de référence (data/reference, ancien pipeline arrêté au 20/07, jusqu'à B3b)
  3. config/noms_fr.json (traductions ajoutées à la main)
  4. traduction automatique : réimpressions, espèces Pokémon (PokéAPI), Méga-, -ex, formes régionales, Team Rocket
  5. à défaut, le nom anglais (signalé « en » : à compléter dans config/noms_fr.json)
Rareté exacte (code C, U, R, RR, AR, SR, SAR, IM, S, SSR, UR, AN) et boosters (en français) : flibustier.
Textes manquants (attaques, talents, effets) : Poképédia (étape e1b_pokepedia).
Images : TCGdex en français, sinon TCGdex en anglais (Limitless puis Poképédia en secours, à l'étape images).
Sortie : data/silver/cartes_fr.json
"""
import csv
import re
import time
from collections import Counter, defaultdict
from urllib.parse import quote

from . import e1b_pokepedia
from .commun import BRONZE, RACINE, SILVER, Http, cle, lire_json, log, nom_fichier, sauver_json, type_energie

CACHE = BRONZE / "tcgdex"
REGIONS = {"alolan": "d’Alola", "galarian": "de Galar", "hisuian": "de Hisui", "paldean": "de Paldea"}


# ---------- Normalisation des champs ----------

def _numero(valeur):
    try:
        return int(str(valeur).strip())
    except (TypeError, ValueError):
        return None


def _categorie(valeur):
    c = cle(valeur)
    if c.startswith("pokemon"):
        return "pokemon"
    if c in ("dresseur", "trainer", "supporter", "item", "tool", "stadium", "fossil") or c.startswith("dresseur"):
        return "dresseur"
    if c in ("energie", "energy"):
        return "energie"
    return c or "?"


def _stade(valeur, evol=""):
    c = cle(valeur)
    if c in ("base", "debase", "basic"):
        return "base"
    if c in ("1", "niveau1", "stage1"):
        return "n1"
    if c in ("2", "niveau2", "stage2"):
        return "n2"
    return c or ("n1" if evol else "base")


def _sous_type(valeur):
    c = cle(valeur)
    for prefixe, sous in (("supporter", "supporter"), ("dresseursupporter", "supporter"), ("outil", "outil"),
                          ("tool", "outil"), ("dresseuroutil", "outil"), ("stade", "stade"), ("stadium", "stade"),
                          ("dresseurstade", "stade"), ("objet", "objet"), ("item", "objet"), ("fossil", "objet"),
                          ("dresseurobjet", "objet")):
        if c.startswith(prefixe):
            return sous
    return c


def _est_ex(nom):
    return bool(re.search(r"(^|[\s-])ex($|\s)", nom.strip(), re.IGNORECASE))


# Codes de rareté flibustier (exacts pour toutes les extensions) : C ◊, U ◊◊, R ◊◊◊, RR ◊◊◊◊, AR ☆, SR ☆☆,
# SAR ☆☆ (illustration spéciale), IM ☆☆☆ (immersive), S ✦, SSR ✦✦, UR couronne, AN spéciale (Mew RGB)
RARETES = {"C", "U", "R", "RR", "AR", "SR", "SAR", "IM", "S", "SSR", "UR", "AN"}


def _booster(nom, trad, noms):
    """Booster en français : « Charizard » → « Dracaufeu », « Mega Gyarados » → « Méga-Léviator »."""
    if nom in noms:
        return noms[nom]
    base = re.sub(r"^Dual Fusion ", "", nom)
    fr, src = trad.traduire(base)
    return fr if src != "en" else base


# ---------- Traduction automatique des noms ----------

def _k(nom):
    """Clé de recherche d'un nom anglais : apostrophes et casse unifiées."""
    return str(nom or "").replace("’", "'").strip().lower()


class Traducteur:
    """Nom anglais → nom français, à partir des cartes déjà traduites et des noms d'espèces."""

    def __init__(self, cartes_fr, especes, manuels):
        votes = defaultdict(Counter)
        for en, fr in cartes_fr:
            if en and fr:
                votes[_k(en)][fr] += 1
        self.cartes = {en: v.most_common(1)[0][0] for en, v in votes.items()}
        self.especes = {_k(en): fr for en, fr in especes.items()}
        self.manuels = {_k(en): fr for en, fr in manuels.items() if fr and not en.startswith("_")}

    def espece(self, nom_en):
        k = _k(nom_en)
        return self.manuels.get(k) or self.especes.get(k) or self.cartes.get(k)

    def traduire(self, nom_en):
        """Renvoie (nom français, source) ; source « en » si rien n'a marché."""
        k = _k(nom_en)
        if not k:
            return "", "en"
        if k in self.manuels:
            return self.manuels[k], "manuel"
        if k in self.cartes:
            return self.cartes[k], "auto"
        m = re.match(r"^team rocket'?s (.+)$", k)
        if m:
            base, src = self.traduire(m.group(1))
            return (f"{base} de la Team Rocket", "auto") if src != "en" else (nom_en, "en")
        m = re.match(r"^(mega )?(alolan |galarian |hisuian |paldean )?(.+?)( [xy])?( ex)?$", k)
        if m:
            mega, region, base, xy, ex = m.groups()
            fr = self.espece(base)
            if fr:
                return (("Méga-" if mega else "") + fr + (xy.upper() if xy else "")
                        + (" " + REGIONS[region.strip()] if region else "") + ("-ex" if ex else "")), "auto"
        return nom_en, "en"


# ---------- Sources ----------

def _charger_flibustier(cfg, http):
    """Liste complète des extensions et des cartes (noms anglais + caractéristiques)."""
    base = cfg["flibustier"]["base"].rstrip("/")
    dossier = BRONZE / "flibustier"
    donnees = {}
    for fichier in ("sets.json", "cards.extra.json"):
        try:
            d = http.get_json(f"{base}/{fichier}")
            if d:
                sauver_json(dossier / fichier, d, compact=True)
        except Exception as e:
            d = None
            log.warning("  [!!] flibustier %s indisponible (%s) : copie en cache utilisée", fichier, e)
        donnees[fichier] = d or lire_json(dossier / fichier)
    if not donnees["cards.extra.json"]:
        log.warning("  [!!] liste flibustier indisponible : catalogue limité à TCGdex et à la référence")
    return donnees["sets.json"] or {}, donnees["cards.extra.json"] or []


def _charger_especes(cfg, http):
    """Noms des espèces Pokémon anglais → français (PokéAPI), cache renouvelé tous les 30 jours."""
    fichier = BRONZE / "pokeapi" / "pokemon_species_names.csv"
    if not fichier.exists() or time.time() - fichier.stat().st_mtime > 30 * 86400:
        try:
            if not http.telecharger(cfg["pokeapi"]["especes"], fichier):
                log.warning("  [!!] noms d'espèces PokéAPI introuvables")
        except Exception as e:
            log.warning("  [!!] noms d'espèces PokéAPI indisponibles (%s)", e)
    if not fichier.exists():
        return {}
    fr, en = {}, {}
    with open(fichier, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["local_language_id"] == "5":
                fr[r["pokemon_species_id"]] = r["name"]
            elif r["local_language_id"] == "9":
                en[r["pokemon_species_id"]] = r["name"]
    return {en[i]: fr[i] for i in en if i in fr}


def _charger_reference(cfg, codes):
    """Ancien catalogue français (figé) : identifiant → ligne. Absent = ignoré."""
    chemin = RACINE / cfg.get("reference_fr", "")
    if not cfg.get("reference_fr") or not chemin.is_file():
        log.warning("  [!!] catalogue de référence absent (%s)", chemin)
        return {}
    ref = {}
    with open(chemin, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            ext = codes.get(r.get("code_set", ""), r.get("code_set", ""))
            num = _numero(r.get("numero"))
            if ext and num is not None:
                ref[f"{ext}-{num:03d}"] = r
    return ref


def _tcgdex(cfg, force):
    """Cartes TCGdex : détail français (avec cache), listes anglaises (noms et images de secours)."""
    tc = cfg["tcgdex"]
    base, serie = tc["base"].rstrip("/"), tc["serie"]
    http = Http(delai=tc.get("delai_s", 0.15))
    series = {}
    for langue in ("fr", "en"):
        try:
            s = http.get_json(f"{base}/{langue}/series/{quote(serie)}") or {}
        except Exception as e:
            log.warning("  [!!] TCGdex %s indisponible (%s)", langue, e)
            s = {}
        series[langue] = [x["id"] for x in s.get("sets", []) if x.get("id")]
    if not series["fr"] and not series["en"]:
        log.warning("  [!!] TCGdex injoignable : catalogue construit sans lui")

    detail_fr, brief_fr, brief_en, nouvelles = {}, {}, {}, 0
    for sid in dict.fromkeys(series["fr"] + series["en"]):
        for langue, cible in (("fr", brief_fr), ("en", brief_en)):
            if langue == "fr" and sid not in series["fr"]:
                continue                                 # l'anglais est tenté pour toutes les extensions (noms et images)
            try:
                det = http.get_json(f"{base}/{langue}/sets/{quote(sid)}") or {}
            except Exception:
                det = {}
            for b in det.get("cards", []):
                if b.get("id"):
                    cible[b["id"]] = b
        for cid in [c for c in brief_fr if c.rsplit("-", 1)[0] == sid and c not in detail_fr]:
            fichier = CACHE / "cartes" / f"{nom_fichier(cid)}.json"
            d = None if force else lire_json(fichier)
            if d is None:
                try:
                    d = http.get_json(f"{base}/fr/cards/{quote(cid)}")
                except Exception:                    # carte en panne : réessai au prochain passage
                    d = None
                if d:
                    sauver_json(fichier, d)
                    nouvelles += 1
            if d:
                detail_fr[cid] = d
    log.info("  TCGdex : %d cartes en français (%d nouvelles), %d listées en anglais, %d appels",
             len(brief_fr), nouvelles, len(brief_en), http.nb_appels)
    return detail_fr, brief_fr, brief_en


# ---------- Fiche carte ----------

def _fiche_tcgdex(d):
    """Champs issus du détail TCGdex français."""
    cat = _categorie(d.get("category"))
    f = {"cat": cat, "rarete": d.get("rarity") or ""}
    if cat == "pokemon":
        types = d.get("types") or []
        f.update({
            "stade": _stade(d.get("stage"), d.get("evolveFrom")),
            "evol": d.get("evolveFrom") or "",
            "type": type_energie(types[0]) if types else "",
            "pv": d.get("hp"),
            "talents": [{"nom": a.get("name", ""), "effet": a.get("effect", "")} for a in d.get("abilities") or []],
            "attaques": [{"nom": a.get("name", ""), "cout": [type_energie(t) for t in a.get("cost") or []],
                          "degats": a.get("damage"), "effet": a.get("effect", "")} for a in d.get("attacks") or []],
            "faiblesse": type_energie((d.get("weaknesses") or [{}])[0].get("type", "")),
            "retraite": d.get("retreat"),
        })
    else:
        f.update({"sous": _sous_type(d.get("trainerType")), "effet": d.get("effect") or ""})
    return f


def _fiche_reference(r, fl, trad):
    """Champs issus de l'ancien catalogue français, complétés par flibustier (stade, évolution)."""
    cat = _categorie(r.get("type_carte"))
    f = {"cat": cat, "rarete": r.get("rarete") or ""}
    if cat == "pokemon":
        evol_en = (fl or {}).get("evolvesFrom") or ""
        attaques = []
        for i in (1, 2):
            if r.get(f"attaque{i}_nom_fr"):
                attaques.append({"nom": r[f"attaque{i}_nom_fr"],
                                 "cout": [type_energie(t) for t in (r.get(f"attaque{i}_cout") or "").split("|") if t],
                                 "degats": r.get(f"attaque{i}_degats") or None, "effet": r.get(f"attaque{i}_effet_fr", "")})
        f.update({
            "stade": _stade((fl or {}).get("stage"), evol_en),
            "evol": trad.traduire(evol_en)[0] if evol_en else "",
            "type": type_energie(r.get("element")),
            "pv": _numero(r.get("hp")),
            "talents": [{"nom": r["talent_nom_fr"], "effet": r.get("talent_effet_fr", "")}] if r.get("talent_nom_fr") else [],
            "attaques": attaques,
            "faiblesse": type_energie(r.get("faiblesse")),
            "retraite": _numero(r.get("retraite")),
        })
    else:
        f["sous"] = _sous_type(r.get("type_carte", "").replace("dresseur-", ""))
    return f


def _fiche_flibustier(fl, trad):
    """Champs issus de flibustier seul (extensions pas encore traduites ailleurs)."""
    cat = _categorie(fl.get("type"))
    f = {"cat": cat, "rarete": fl.get("rarity") or ""}
    if cat == "pokemon":
        evol_en = fl.get("evolvesFrom") or ""
        f.update({
            "stade": _stade(fl.get("stage"), evol_en),
            "evol": trad.traduire(evol_en)[0] if evol_en else "",
            "type": type_energie(fl.get("element")),
            "pv": fl.get("health"),
            "faiblesse": type_energie(fl.get("weakness")),
            "retraite": fl.get("retreatCost"),
        })
    else:
        f["sous"] = _sous_type(fl.get("type"))
    return f


# ---------- Exécution ----------

def executer(cfg, force=False):
    http_gh = Http(delai=0)
    codes = cfg["flibustier"].get("codes", {})
    sets_fl, cartes_fl = _charger_flibustier(cfg, http_gh)
    especes = _charger_especes(cfg, http_gh)
    reference = _charger_reference(cfg, codes)
    manuels = lire_json(RACINE / cfg.get("noms_manuels", "config/noms_fr.json"), {}) or {}
    detail_fr, brief_fr, brief_en = _tcgdex(cfg, force)

    # Index flibustier par identifiant au format TCGdex (A1-001, P-A-007…)
    fl_par_id = {}
    for x in cartes_fl:
        ext, num = codes.get(x.get("set"), x.get("set")), _numero(x.get("number"))
        if ext and num is not None:                  # numéros négatifs (cartes spéciales) : SP1-n3
            fl_par_id[f"{ext}-{num:03d}" if num >= 0 else f"{ext}-n{-num}"] = x
    # Dictionnaire anglais → français des cartes déjà traduites (TCGdex, puis référence)
    paires = [((brief_en.get(cid) or {}).get("name") or (fl_par_id.get(cid) or {}).get("name"), d.get("name"))
              for cid, d in detail_fr.items()]
    paires += [(r.get("nom_en"), r.get("nom_fr")) for r in reference.values()]
    trad = Traducteur(paires, especes, manuels)
    noms_boosters = cfg["flibustier"].get("boosters_fr", {})

    tous = list(dict.fromkeys(list(fl_par_id) + list(brief_fr) + list(reference)))
    cartes, stats, a_traduire = [], defaultdict(Counter), Counter()
    for cid in tous:
        fl, d, r, b = fl_par_id.get(cid), detail_fr.get(cid), reference.get(cid), brief_fr.get(cid)
        ext = cid.rsplit("-", 1)[0]
        nom_en = (brief_en.get(cid) or {}).get("name") or (fl or {}).get("name") or (r or {}).get("nom_en") or ""
        # Nom : TCGdex français > référence > traduction (manuelle puis automatique) > anglais
        if (d or b or {}).get("name"):
            nom, src = (d or b)["name"], "tcgdex"
        elif r and r.get("nom_fr"):
            nom, src = r["nom_fr"], "reference"
        else:
            nom, src = trad.traduire(nom_en)
            if src == "en":
                a_traduire[nom_en] += 1
        # Correctif : un Pokémon-ex dont le nom français a perdu son « -ex » (ex. B2a-037 « Baojian »)
        noms_en = (nom_en, (fl or {}).get("name") or "")     # TCGdex anglais oublie parfois le « ex » : flibustier aussi
        if any(n.lower().endswith(" ex") for n in noms_en) and nom and not nom.lower().endswith("ex"):
            nom = nom.rstrip() + "-ex"
        # Caractéristiques : détail TCGdex > référence > flibustier > inconnues
        if d and d.get("category"):
            fiche = _fiche_tcgdex(d)
        elif r:
            fiche = _fiche_reference(r, fl, trad)
        elif fl:
            fiche = _fiche_flibustier(fl, trad)
        else:
            fiche = {"cat": "?"}
        image, img_lang = (d or {}).get("image") or (brief_fr.get(cid) or {}).get("image"), "fr"
        if not image:
            image, img_lang = (brief_en.get(cid) or {}).get("image"), "en"
        carte = {"id": cid, "ext": ext, "num": _numero(cid.rsplit("-", 1)[1]), "nom": nom, "nom_en": nom_en,
                 "src_nom": src, "ex": _est_ex(nom_en or nom), **fiche}
        # Rareté exacte et boosters : flibustier (les sources françaises ne donnent parfois que « diamant »)
        if fl and fl.get("rarity") in RARETES:
            carte["rar"] = fl["rarity"]
        boosters = list(dict.fromkeys(_booster(p, trad, noms_boosters) for p in (fl or {}).get("packs") or [] if p))
        if boosters:
            carte["boosters"] = boosters
        if image:
            carte.update({"img": f"{nom_fichier(ext)}/{nom_fichier(cid)}.webp", "img_lang": img_lang, "url_img": image})
        cartes.append(carte)
        stats[ext][src] += 1
        stats[ext]["img_" + (img_lang if image else "aucune")] += 1

    # Extensions : noms français et dates de flibustier ; config « extensions_fr » = nom officiel quand il diffère du jeu
    officiels = cfg.get("extensions_fr") or {}
    infos = {}
    for groupe in (sets_fl.values() if isinstance(sets_fl, dict) else []):
        for s in groupe:
            code = codes.get(s.get("code"), s.get("code"))
            noms = s.get("name") or {}
            infos[code] = {"nom": officiels.get(code) or noms.get("fr") or noms.get("en") or code,
                           "date": (s.get("releaseDate") or "")[:10]}
    extensions = []
    for ext in dict.fromkeys(c["ext"] for c in cartes):
        st = stats[ext]
        extensions.append({"id": ext, "nom": infos.get(ext, {}).get("nom", ext), "date": infos.get(ext, {}).get("date", ""),
                           "nb": sum(st[k] for k in ("tcgdex", "reference", "manuel", "auto", "en"))})
    extensions.sort(key=lambda e: (e["date"] or "9999", e["id"]))
    for e in extensions:
        st = stats[e["id"]]
        log.info("  [ok] %-7s %-28s %4d cartes · noms : %s · images : %d fr, %d en, %d sans",
                 e["id"], e["nom"][:28], e["nb"],
                 ", ".join(f"{st[k]} {k}" for k in ("tcgdex", "reference", "manuel", "auto", "en") if st[k]),
                 st["img_fr"], st["img_en"], st["img_aucune"])

    # Textes français manquants (attaques, talents, effets) : Poképédia, pour les cartes que TCGdex n'a pas encore
    textes = e1b_pokepedia.completer(cartes, extensions, cfg)
    sauver_json(SILVER / "cartes_fr.json", {"extensions": extensions, "cartes": cartes})
    total = Counter(c["src_nom"] for c in cartes)
    log.info("Cartes : %d extensions, %d cartes · noms : %s",
             len(extensions), len(cartes), ", ".join(f"{n} {k}" for k, n in total.most_common()))
    if a_traduire:
        log.warning("  [!!] %d noms restés en anglais, à ajouter dans config/noms_fr.json : %s",
                    len(a_traduire), ", ".join(n for n, _ in a_traduire.most_common(15)))
    return {"extensions": len(extensions), "cartes": len(cartes), "noms": dict(total), "a_traduire": len(a_traduire),
            "textes_pokepedia": textes}
