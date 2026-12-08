"""Public business-logic entry points."""

from __future__ import annotations

from dataclasses import dataclass
import re
import time
from typing import Any
import unicodedata

from NaturSQL import config
from NaturSQL.ollama_client.llm import LLMClient, SQLGenerationResult
from NaturSQL.storage.db import get_connection


ALLOWED_TABLES = {
    "enseignants", "cours", "seances", "maquette", "possede", "competences",
    "formations", "formation_groupe", "semaines", "statut", "type_seance",
    "volume_pn", "details",
}

TABLE_DESCRIPTIONS: dict[str, str] = {
    "details": "Vue principale (enseignants + cours + seances + heures). A privilegier.",
    "enseignants": "Identite et coordonnees des enseignants (nom_ens, prenom_ens, titulaire_ens, mail_ens, tel_ens, ville_ens).",
    "cours": "Referentiel des cours (id_cours, intitule_cours, commentaire_cours).",
    "seances": "Interventions brutes par annee, enseignant, cours et type de seance.",
    "maquette": "Repartition hebdomadaire par semaine (num_sem, duree_semaine). Joindre enseignants sur id_ens et cours sur id_cours.",
    "semaines": "Semaines calendaires (ex. '2024-36').",
    "formations": "Formations disponibles (ex. 'BUT1', 'BUT2', 'BUT2-APP', 'BUT3').",
    "formation_groupe": "Groupes rattaches a chaque formation (id_form, type_seance).",
    "competences": "Liste des competences (ex. 'Algo', 'Anglais', '3D').",
    "possede": "Association enseignants <-> competences (id_ens, competence).",
    "statut": "Statuts et volumes horaires statutaires (id_status, nb_heures_statut).",
    "type_seance": "Types de seances autorises.",
    "volume_pn": "Volume horaire du programme national par cours (id_cours, volume).",
}

SCHEMA_VALUE_HINTS = (
    "Valeurs cles: annee_scolaire ('2024-2025', '2025-2026', '2026-2027'); "
    "id_cours = code du cours ('R3.02', 'SAE3.01'); "
    "intitule_cours = nom complet du cours; "
    "type_seance ('CM', 'CM-APP', 'TD1', 'TD2', 'TD3', 'TPA'..'TPE', 'SAE', 'SAE-APP', 'SAE-FI', 'EVT', 'RNT', 'Hors-quota'); "
    "duree_seance = volume en heures."
)

SCHEMA_CACHE_TTL_SECONDS = 300.0
_schema_cache: dict[tuple[Any, ...], tuple[float, dict[str, list[str]]]] = {}

_TABLE_KEYWORD_RULES: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"\b(titulaires?|mails?|emails?|courriels?|tel|telephones?|villes?|coordonnees?|contacts?)\b"), ("enseignants",)),
    (re.compile(r"\b(semaines?|maquettes?|hebdo\w*|planning|calendrier|num_sem)\b"), ("maquette", "semaines", "enseignants", "cours")),
    (re.compile(r"\b(competences?|maitrise\w*|specialites?)\b"), ("competences", "possede", "enseignants")),
    (re.compile(r"\b(formations?|but1|but2|but3|but)\b"), ("formations", "formation_groupe")),
    (re.compile(r"\b(statuts?|decharges?|contractuels?)\b"), ("statut",)),
    (re.compile(r"\b(pn|programme national|volume_pn)\b"), ("volume_pn", "cours")),
    (re.compile(r"\b(sans seance|aucune seance|pas de seance|tous les cours|liste des cours|tous les enseignants|liste des enseignants)\b"), ("cours", "enseignants")),
)

FORBIDDEN_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|REPLACE|GRANT|REVOKE|CALL|SET)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class QueryMetrics:
    """Timing and token usage metrics for a single natural-language query."""

    total_duration_ms: float
    llm_duration_ms: float
    sql_duration_ms: float
    ollama_total_duration_ms: float | None = None
    ollama_load_duration_ms: float | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    tokens_available: bool = False


@dataclass(frozen=True, slots=True)
class AskDatabaseResult:
    """Result of executing a natural-language question against the database."""

    sql: str
    rows: list[dict[str, Any]]
    metrics: QueryMetrics


def clear_schema_cache() -> None:
    """Clear the cached database schema metadata."""
    _schema_cache.clear()


def _normalize_for_match(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _load_schema_by_table() -> dict[str, list[str]]:
    """Fetch and cache column definitions for all allowed tables."""
    cache_key = (id(get_connection), config.DB_HOST, config.DB_PORT, config.DB_NAME)
    now = time.monotonic()
    cached = _schema_cache.get(cache_key)
    if cached is not None:
        cached_at, cached_schema = cached
        if (now - cached_at) < SCHEMA_CACHE_TTL_SECONDS:
            return cached_schema

    with get_connection() as connection:
        with connection.cursor() as cursor:
            placeholders = ", ".join("%s" for _ in ALLOWED_TABLES)
            cursor.execute(
                "SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE "
                "FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN (" + placeholders + ") "
                "ORDER BY TABLE_NAME, ORDINAL_POSITION",
                tuple(sorted(ALLOWED_TABLES)),
            )
            rows = cursor.fetchall()

    schema: dict[str, list[str]] = {}
    for row in rows:
        schema.setdefault(row["TABLE_NAME"], []).append(
            f"{row['COLUMN_NAME']} {row['DATA_TYPE']}"
        )
    _schema_cache[cache_key] = (now, schema)
    return schema


def select_relevant_tables(
    question: str | None, available_tables: set[str] | dict[str, Any]
) -> list[str]:
    """Select the minimal set of tables needed to answer a question."""
    available = set(available_tables)
    if not available:
        return []
    if not question or "details" not in available:
        return sorted(available)

    normalized = _normalize_for_match(question)
    selected = {"details"}
    for pattern, tables in _TABLE_KEYWORD_RULES:
        if pattern.search(normalized):
            selected.update(t for t in tables if t in available)

    # Avoid mixing `details` with `maquette` on weekly planning queries:
    # both share `type_seance` and `annee_scolaire`, which causes ambiguous SQL errors.
    if "maquette" in selected and not re.search(
        r"\b(seances?|paiements?|mutualisations?)\b", normalized
    ):
        selected.discard("details")

    ordered = ["details"] if "details" in selected else []
    ordered.extend(sorted(t for t in selected if t != "details"))
    return ordered


def database_schema(question: str | None = None) -> str:
    """Return the cached, annotated schema relevant to the given question."""
    schema = _load_schema_by_table()
    if not schema:
        return ""

    selected_tables = select_relevant_tables(question, schema)
    lines: list[str] = []
    for table in selected_tables:
        columns = schema.get(table)
        if not columns:
            continue
        desc = TABLE_DESCRIPTIONS.get(table)
        prefix = f"TABLE {table} ({desc})" if desc else f"TABLE {table}"
        lines.append(f"{prefix}: {', '.join(columns)}")

    if lines:
        lines.append(SCHEMA_VALUE_HINTS)
    return "\n".join(lines)


_MARKDOWN_SQL_RE = re.compile(
    r"^\s*```(?:sql)?\s*\n?(.*?)\n?\s*```\s*$",
    re.IGNORECASE | re.DOTALL,
)


def _strip_sql_markdown(sql: str) -> str:
    cleaned = sql.strip()
    match = _MARKDOWN_SQL_RE.match(cleaned)
    if match:
        cleaned = match.group(1).strip()
    if cleaned.upper().startswith("SQL:"):
        cleaned = cleaned[4:].strip()
    return cleaned


def validate_read_only_sql(sql: str) -> str:
    """Validate and normalize one read-only SQL statement."""
    normalized = _strip_sql_markdown(sql).strip().strip(";").strip()
    if not normalized or not re.match(r"^(SELECT|WITH)\b", normalized, re.IGNORECASE):
        raise ValueError("La requete generee doit commencer par SELECT ou WITH.")
    if FORBIDDEN_SQL.search(normalized):
        raise ValueError("La requete contient une operation SQL interdite.")
    if ";" in normalized:
        raise ValueError("Une seule requete SQL est autorisee.")
    return normalized


def _execute_sql_with_timing(sql: str) -> tuple[list[dict[str, Any]], float]:
    sql_start = time.perf_counter()
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(sql)
            rows = list(cursor.fetchall())
    return rows, (time.perf_counter() - sql_start) * 1000.0


def _combine_llm_results(
    first: SQLGenerationResult, second: SQLGenerationResult
) -> SQLGenerationResult:
    """Aggregate token and timing metrics across an initial call and its retry."""
    def _sum_opt_int(a: int | None, b: int | None) -> int | None:
        if a is None and b is None:
            return None
        return (a or 0) + (b or 0)

    return SQLGenerationResult(
        sql=second.sql,
        model=second.model or first.model,
        prompt_eval_count=_sum_opt_int(first.prompt_eval_count, second.prompt_eval_count),
        eval_count=_sum_opt_int(first.eval_count, second.eval_count),
        total_duration_ns=_sum_opt_int(first.total_duration_ns, second.total_duration_ns),
        load_duration_ns=_sum_opt_int(first.load_duration_ns, second.load_duration_ns),
    )


def ask_database_with_metrics(
    question: str, llm: LLMClient | None = None
) -> AskDatabaseResult:
    """Translate a question to safe SQL, execute it, and return timing/token metrics."""
    if not question or not question.strip():
        raise ValueError("La question ne peut pas etre vide.")

    total_start = time.perf_counter()
    client = llm or LLMClient()
    cleaned_question = question.strip()
    schema = database_schema(cleaned_question)

    llm_start = time.perf_counter()
    if hasattr(client, "generate_sql_with_metrics"):
        llm_result = client.generate_sql_with_metrics(cleaned_question, schema)
    else:
        raw_sql = client.generate_sql(cleaned_question, schema)
        llm_result = SQLGenerationResult(sql=raw_sql)
    llm_duration_ms = (time.perf_counter() - llm_start) * 1000.0

    try:
        sql = validate_read_only_sql(llm_result.sql)
        rows, sql_duration_ms = _execute_sql_with_timing(sql)
    except Exception as exc:
        if not hasattr(client, "correct_sql_with_metrics"):
            raise
        retry_start = time.perf_counter()
        retry_result = client.correct_sql_with_metrics(
            cleaned_question,
            schema,
            llm_result.sql,
            str(exc),
        )
        llm_duration_ms += (time.perf_counter() - retry_start) * 1000.0
        llm_result = _combine_llm_results(llm_result, retry_result)
        sql = validate_read_only_sql(llm_result.sql)
        rows, sql_duration_ms = _execute_sql_with_timing(sql)

    total_duration_ms = (time.perf_counter() - total_start) * 1000.0

    metrics = QueryMetrics(
        total_duration_ms=total_duration_ms,
        llm_duration_ms=llm_duration_ms,
        sql_duration_ms=sql_duration_ms,
        ollama_total_duration_ms=llm_result.llm_duration_ms,
        ollama_load_duration_ms=llm_result.load_duration_ms,
        prompt_tokens=llm_result.prompt_tokens,
        completion_tokens=llm_result.completion_tokens,
        total_tokens=llm_result.total_tokens,
        tokens_available=llm_result.tokens_available,
    )
    return AskDatabaseResult(sql=sql, rows=rows, metrics=metrics)


def ask_database(question: str, llm: LLMClient | None = None) -> tuple[str, list[dict[str, Any]]]:
    """Translate a question to safe SQL and execute it against MariaDB."""
    result = ask_database_with_metrics(question, llm=llm)
    return result.sql, result.rows


def health_check() -> bool:
    """Return whether the application service is available."""
    return True
