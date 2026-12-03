"""Étape 1 bis — Textes français des cartes que TCGdex n'a pas encore (attaques, talents, effets), depuis Poképédia.

Appelée par l'étape cartes, juste avant l'écriture de data/silver/cartes_fr.json.
Cible : Pokémon sans attaques, Dresseurs sans effet. Page Poképédia « Nom (Extension NNN) »,
sinon recherche sur « (Extension NNN) ». Wikitext gardé en cache (data/bronze/pokepedia/cartes) :
une carte n'est téléchargée qu'une fois. Aucune donnée personnelle envoyée.
"""
import re

from .commun import BRONZE, Http, log, nom_fichier, type_energie

CACHE = BRONZE / "pokepedia" / "cartes"


# ---------- Lecture du wikitext ----------

def _champs(wikitext):
    """Paramètres « | clé=valeur » du modèle {{Article carte}} (valeurs sur plusieurs lignes acceptées)."""
    corps = wikitext.split("{{Article carte", 1)[-1]
    champs, cle_courante = {}, None
    for ligne in corps.splitlines():
        m = re.match(r"^\|\s*([^=|]+?)\s*=(.*)$", ligne)
        if m:
            cle_courante = m.group(1).strip()
            champs[cle_courante] = m.group(2).strip()
        elif ligne.startswith("}}"):
            break
        elif cle_courante and not ligne.startswith("<!--"):
            champs[cle_courante] += "\n" + ligne
    return champs


def _texte(valeur):
    """Wikitext → texte lisible : liens, italiques et modèles simplifiés."""
    t = re.sub(r"<!--.*?-->", "", valeur or "", flags=re.S)
    t = re.sub(r"\{\{\s*type\s*\|\s*([^|}]+)[^}]*\}\}", lambda m: m.group(1).strip().capitalize(), t, flags=re.I)
    t = re.sub(r"\{\{\s*Symbole JCC\s*\|\s*ex[^}]*\}\}", "-ex", t, flags=re.I)
    for _ in range(3):                                       # autres modèles : on garde le dernier paramètre
        t = re.sub(r"\{\{([^{}]*)\}\}", lambda m: m.group(1).split("|")[-1], t)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", t)  # [[cible|texte]] → texte
    t = re.sub(r"'{2,}", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _cout(valeur):
    return [type_energie(x) for x in re.findall(r"\{\{\s*type\s*\|\s*([^|}]+)", valeur or "", flags=re.I)]


def lire(wikitext):
    """Wikitext d'une carte → {talents, attaques} (Pokémon) ou {effet} (Dresseur)."""
    c = _champs(wikitext)
    talents, attaques = [], []
    for i in ("", "2", "3"):
        if c.get(f"talent{i}-nom"):
            talents.append({"nom": _texte(c[f"talent{i}-nom"]), "effet": _texte(c.get(f"talent{i}-description"))})
        if c.get(f"attaque{i}-nom"):
            deg = _texte(c.get(f"attaque{i}-dégâts")) or None
            attaques.append({"nom": _texte(c[f"attaque{i}-nom"]), "cout": _cout(c.get(f"attaque{i}-type")),
                             "degats": int(deg) if deg and deg.isdigit() else deg,
                             "effet": _texte(c.get(f"attaque{i}-description"))})
    nom = {"nom_pp": _texte(c["nom"])} if c.get("nom") else {}
    if talents or attaques:
        return {"talents": talents, "attaques": attaques, **nom}
    effet = _texte(c.get("faculté-description"))
    return {"effet": effet, **nom} if effet else {}


# ---------- Téléchargement (avec cache) ----------

class Pokepedia:
    def __init__(self, cfg):
        self.api = cfg.get("api", "https://www.pokepedia.fr/api.php")
        self.http = Http(delai=cfg.get("delai_s", 1.0))

    def _wikitext(self, titre):
        d = self.http.get_json(self.api, params={"action": "parse", "page": titre, "prop": "wikitext",
                                                 "redirects": 1, "format": "json"}) or {}
        return ((d.get("parse") or {}).get("wikitext") or {}).get("*")

    def _chercher(self, suffixe):
        """Titre d'une page finissant par « (Extension NNN) », quand le nom diffère du nôtre."""
        d = self.http.get_json(self.api, params={"action": "query", "list": "search", "srsearch": f'"{suffixe}"',
                                                 "srnamespace": 0, "srlimit": 10, "format": "json"}) or {}
        for r in (d.get("query") or {}).get("search", []):
            if r.get("title", "").endswith(f"({suffixe})"):
                return r["title"]
        return None

    def carte(self, cid, nom, ext_nom, num):
        fichier = CACHE / f"{nom_fichier(cid)}.txt"
        if fichier.exists():
            return fichier.read_text(encoding="utf-8"), False
        # Poképédia écrit l'apostrophe droite : « L'Ambition de la Team Rocket 001 »
        suffixe = f"{ext_nom} {num:03d}".replace("’", "'")
        txt = self._wikitext(f"{nom} ({suffixe})".replace("’", "'"))
        if not txt:
            titre = self._chercher(suffixe)
            txt = self._wikitext(titre) if titre else None
        if txt and "{{Article carte" in txt:
            fichier.parent.mkdir(parents=True, exist_ok=True)
            fichier.write_text(txt, encoding="utf-8")
            return txt, True
        return None, False


# ---------- Exécution ----------

def _manque(carte):
    if carte.get("cat") == "pokemon":
        return not carte.get("attaques") or any(not a.get("nom") for a in carte["attaques"])   # fiche TCGdex incomplète
    return carte.get("cat") == "dresseur" and not carte.get("effet")


def completer(cartes, extensions, cfg):
    """Ajoute les textes manquants aux cartes (en place). Renvoie le nombre de cartes complétées."""
    pcfg = (cfg.get("textes_pokepedia") or {})
    if pcfg.get("actif") is False:
        return 0
    noms_ext = {e["id"]: e["nom"] for e in extensions}
    noms_ext.update(pcfg.get("extensions") or {})              # nom d'extension sur Poképédia, s'il diffère
    exclues = set(pcfg.get("exclure") or [])                   # ex. promos, numérotées autrement
    pp, maxi = Pokepedia(pcfg), pcfg.get("max_par_passage", 2000)
    faites, nouvelles, absentes = 0, 0, []
    for c in cartes:
        if not _manque(c) or c["ext"] in exclues or c.get("num") is None or c["ext"] not in noms_ext:
            continue
        if nouvelles >= maxi:
            break
        try:
            txt, neuf = pp.carte(c["id"], c["nom"], noms_ext[c["ext"]], c["num"])
        except Exception as e:                                 # Poképédia en panne : on continue sans
            log.warning("  [!!] Poképédia indisponible (%s) : textes complétés au prochain passage", e)
            break
        nouvelles += neuf
        textes = lire(txt) if txt else {}
        if textes:
            nom_pp = textes.pop("nom_pp", "")
            if nom_pp and c.get("src_nom") in ("auto", "en"):   # nom officiel Poképédia > traduction automatique
                c["nom"], c["src_nom"] = nom_pp, "pokepedia"
            c.update(textes)
            c["src_textes"] = "pokepedia"
            faites += 1
        else:
            absentes.append(c["id"])
    log.info("  Poképédia : %d cartes complétées (%d téléchargées), %d sans page trouvée", faites, nouvelles, len(absentes))
    if absentes:
        log.warning("  [!!] sans texte : %s%s", ", ".join(absentes[:15]), " …" if len(absentes) > 15 else "")
    return faites
