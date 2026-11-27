"""Outils communs : configuration, journal, HTTP poli (délai + reprises), normalisation des libellés."""
import json
import logging
import os
import re
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import requests

RACINE = Path(__file__).resolve().parent.parent
BRONZE = RACINE / "data" / "bronze"   # réponses brutes des API (cache)
SILVER = RACINE / "data" / "silver"   # données propres : cartes_fr.json, meta_tournois.json
GOLD = RACINE / "data" / "gold"       # fichier final pour le carnet
LOGS = RACINE / "data" / "logs"

log = logging.getLogger("pipeline")


# ---------- Configuration ----------

def charger_config():
    with open(RACINE / "config" / "config.json", encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["_env"] = lire_env(RACINE / ".env")
    return cfg


def lire_env(chemin):
    """Lit le fichier .env (clé=valeur). Une variable d'environnement système a priorité."""
    env = {}
    if chemin.exists():
        for ligne in chemin.read_text(encoding="utf-8-sig").splitlines():
            ligne = ligne.strip()
            if not ligne or ligne.startswith("#") or "=" not in ligne:
                continue
            k, v = ligne.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    for k in ("LIMITLESS_API_KEY",):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


# ---------- Journal (console + fichier du jour) ----------

def preparer_journal():
    if hasattr(sys.stdout, "reconfigure"):            # console Windows : pas de plantage sur les accents
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    LOGS.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s", "%H:%M:%S")
    log.setLevel(logging.INFO)
    log.handlers.clear()
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    fichier = logging.FileHandler(LOGS / f"pipeline_{datetime.now():%Y-%m-%d}.log", encoding="utf-8")
    fichier.setFormatter(fmt)
    log.addHandler(console)
    log.addHandler(fichier)


# ---------- Fichiers JSON ----------

def lire_json(chemin, defaut=None):
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return defaut


def sauver_json(chemin, donnees, compact=False):
    """Écriture atomique : fichier temporaire puis remplacement (pas de JSON à moitié écrit)."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(chemin.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        if compact:
            json.dump(donnees, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(donnees, f, ensure_ascii=False, indent=1)
    os.replace(tmp, chemin)


# ---------- HTTP ----------

def masquer(texte):
    """Retire toute clé d'accès d'un texte destiné au journal."""
    return re.sub(r"(key=)[^&\s]+", r"\1***", str(texte))


class Http:
    """Session HTTP polie : délai minimal entre deux appels, reprises sur erreurs temporaires."""

    def __init__(self, delai=0.2, essais=4, entetes=None):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": "pokemon-bdd/3 (usage personnel)"})
        if entetes:
            self.s.headers.update(entetes)
        self.delai, self.essais = delai, essais
        self._dernier = 0.0
        self.nb_appels = 0

    def _get(self, url, params=None, absents=(404,)):
        """GET poli. Les codes « absents » (404 par défaut) renvoient None au lieu d'une erreur."""
        erreur = ""
        for essai in range(1, self.essais + 1):
            attente = self.delai - (time.time() - self._dernier)
            if attente > 0:
                time.sleep(attente)
            self._dernier = time.time()
            self.nb_appels += 1
            try:
                r = self.s.get(url, params=params, timeout=30)
                if r.status_code in absents:
                    return None
                if r.status_code in (401, 403):
                    raise PermissionError(f"accès refusé (HTTP {r.status_code}) : {masquer(url)}")
                if r.status_code < 400:
                    return r
                erreur = f"HTTP {r.status_code}"
                if r.status_code == 429:                      # trop d'appels : on ralentit pour la suite
                    self.delai = min(self.delai * 2, 5)
            except requests.RequestException as e:
                erreur = type(e).__name__
            if essai < self.essais:
                time.sleep(min(30, 2 ** essai))
        raise RuntimeError(f"{erreur} après {self.essais} essais : {masquer(url)}")

    def get_json(self, url, params=None):
        r = self._get(url, params)
        return None if r is None else r.json()

    def telecharger(self, url, chemin, absents=(404,)):
        """Télécharge une image. Renvoie False si elle est absente (codes « absents ») ou si ce n'est pas une image.

        Les stockages façon S3 (ex. Limitless) répondent 403 pour un fichier qui n'existe pas : passer absents=(403, 404).
        """
        r = self._get(url, absents=absents)
        if r is None or not r.content:
            return False
        nature = r.headers.get("Content-Type", "")
        if nature and not nature.startswith(("image/", "binary/", "application/octet-stream")):
            return False                                     # page d'erreur servie en 200 : on n'écrit rien
        chemin = Path(chemin)
        chemin.parent.mkdir(parents=True, exist_ok=True)
        tmp = chemin.with_suffix(chemin.suffix + ".tmp")
        tmp.write_bytes(r.content)
        os.replace(tmp, chemin)
        return True


# ---------- Normalisation ----------

def cle(texte):
    """« Électrique » → « electrique » : minuscules, sans accents ni ponctuation."""
    t = unicodedata.normalize("NFD", str(texte or ""))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", t.lower())


# Types d'énergie TCGdex (français ou anglais) → clés du carnet
TYPES = {
    "plante": "plante", "grass": "plante",
    "feu": "feu", "fire": "feu",
    "eau": "eau", "water": "eau",
    "electrique": "elec", "lightning": "elec",
    "psy": "psy", "psychic": "psy",
    "combat": "combat", "fighting": "combat",
    "obscurite": "obscurite", "darkness": "obscurite",
    "metal": "metal",
    "dragon": "dragon",
    "incolore": "incolore", "colorless": "incolore",
}


def type_energie(valeur):
    return TYPES.get(cle(valeur), cle(valeur))


def nom_fichier(identifiant):
    """Identifiant de carte → nom de fichier sûr sous Windows."""
    return re.sub(r'[<>:"/\\|?*]', "_", str(identifiant))
