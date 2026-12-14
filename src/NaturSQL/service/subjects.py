"""Référentiel des matières : relie un mot de la question (« maths ») à des codes de cours.

Il définit aussi les mots de l'établissement absents de la base (« IUT »).

Les regroupements sont dans ``reference/matieres.yml``, modifiable sans toucher au code.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

SUBJECTS_FILE = Path(__file__).resolve().parents[1] / "reference" / "matieres.yml"

SUBJECTS_HEADER = (
    "Référentiel des matières : codes de cours (colonne id_cours) que l'établissement "
    "regroupe sous un mot de la question. Si la question porte sur la matière en général, "
    "filtre avec id_cours IN (tous les codes listés) et non avec un LIKE sur l'intitulé : "
    "ces codes sont autorisés même s'ils ne sont pas cités dans la question. Si la question "
    "cite un code, une SAE ou l'intitulé d'un cours précis, ignore cette liste."
)

DEFINITIONS_HEADER = (
    "Vocabulaire de l'établissement : ces mots n'existent pas dans la base. N'ajoute aucun "
    "filtre SQL pour eux et ne demande pas de précision à leur sujet : réponds à la question "
    "comme s'ils n'y figuraient pas."
)


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.replace("’", "'")).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def load_subjects(path: Path = SUBJECTS_FILE) -> dict[str, dict[str, Any]]:
    """Lit et contrôle le référentiel ; lève ValueError s'il est mal formé."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Le référentiel des matières doit contenir une liste de matières.")
    subjects = {}
    for name, entry in data.items():
        if not isinstance(entry, dict):
            raise ValueError(f"Entrée mal renseignée dans le référentiel : {name}")
        courses = entry.get("cours") or []
        synonyms = entry.get("synonymes") or []
        definition = entry.get("definition") or ""
        if (
            not isinstance(courses, list)
            or not isinstance(synonyms, list)
            or not isinstance(definition, str)
            or bool(courses) == bool(definition)  # l'un ou l'autre, jamais les deux
        ):
            raise ValueError(f"Entrée mal renseignée dans le référentiel : {name}")
        subjects[str(name)] = {
            "synonymes": [str(item) for item in synonyms],
            "cours": [str(item) for item in courses],
            "definition": " ".join(definition.split()),
        }
    return subjects


@lru_cache(maxsize=1)
def _subjects() -> dict[str, dict[str, Any]]:
    try:
        return load_subjects()
    except Exception:  # un référentiel illisible ne doit jamais empêcher de répondre
        logger.warning("Référentiel des matières indisponible", exc_info=True)
        return {}


def _entries_in_question(question: str) -> dict[str, dict[str, Any]]:
    """Entrées du référentiel citées dans la question, dans l'ordre du fichier.

    L'expression la plus longue l'emporte : « systèmes d'information » désigne la gestion
    et non la matière « système ».
    """
    text = _normalize(question or "")
    terms = [
        (_normalize(term), name)
        for name, entry in _subjects().items()
        for term in (name, *entry["synonymes"])
    ]
    found = set()
    for term, name in sorted(terms, key=lambda item: len(item[0]), reverse=True):
        text, count = re.subn(rf"\b{re.escape(term)}[sx]?\b", "|", text)
        if count:
            found.add(name)
    return {name: entry for name, entry in _subjects().items() if name in found}


def subjects_in_question(question: str) -> dict[str, list[str]]:
    """Matières citées dans la question, avec leurs codes de cours.

    Les questions sur les compétences sont laissées de côté : elles portent sur la table
    ``competences`` et non sur les cours.
    """
    if re.search(r"\bcompetences?\b", _normalize(question or "")):
        return {}
    return {
        name: entry["cours"]
        for name, entry in _entries_in_question(question).items()
        if entry["cours"]
    }


def subjects_block(question: str) -> str:
    """Texte à ajouter au schéma transmis à l'IA ; vide si aucun mot du référentiel n'est cité."""
    block = ""
    definitions = [
        f"- {name} : {entry['definition']}"
        for name, entry in _entries_in_question(question).items()
        if entry["definition"]
    ]
    if definitions:
        block += f"\n\n{DEFINITIONS_HEADER}\n" + "\n".join(definitions)
    courses = [
        f"- {name} : " + ", ".join(f"'{code}'" for code in codes)
        for name, codes in subjects_in_question(question).items()
    ]
    if courses:
        block += f"\n\n{SUBJECTS_HEADER}\n" + "\n".join(courses)
    return block
