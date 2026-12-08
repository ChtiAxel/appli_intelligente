"""Large language model adapter."""

from __future__ import annotations

from dataclasses import dataclass

from .ollama_wrapper_iut import OllamaWrapper
from NaturSQL import config


@dataclass(frozen=True, slots=True)
class SQLGenerationResult:
    """Generated SQL together with Ollama timing and token metrics."""

    sql: str
    model: str | None = None
    prompt_eval_count: int | None = None
    eval_count: int | None = None
    total_duration_ns: int | None = None
    load_duration_ns: int | None = None

    @property
    def tokens_available(self) -> bool:
        """Return whether Ollama provided at least one token counter."""
        return self.prompt_eval_count is not None or self.eval_count is not None

    @property
    def prompt_tokens(self) -> int:
        """Number of prompt tokens evaluated (0 when unavailable)."""
        return self.prompt_eval_count or 0

    @property
    def completion_tokens(self) -> int:
        """Number of generated completion tokens (0 when unavailable)."""
        return self.eval_count or 0

    @property
    def total_tokens(self) -> int:
        """Total tokens consumed for this generation."""
        return self.prompt_tokens + self.completion_tokens

    @property
    def llm_duration_ms(self) -> float | None:
        """Total generation duration reported by Ollama in milliseconds."""
        if self.total_duration_ns is None:
            return None
        return self.total_duration_ns / 1_000_000.0

    @property
    def load_duration_ms(self) -> float | None:
        """Model load duration reported by Ollama in milliseconds."""
        if self.load_duration_ns is None:
            return None
        return self.load_duration_ns / 1_000_000.0


def _to_generation_result(result: object) -> SQLGenerationResult:
    """Convert an OllamaWrapper response object into SQLGenerationResult."""
    return SQLGenerationResult(
        sql=getattr(result, "response", "").strip(),
        model=getattr(result, "model", None),
        prompt_eval_count=getattr(result, "prompt_eval_count", None),
        eval_count=getattr(result, "eval_count", None),
        total_duration_ns=getattr(result, "total_duration", None),
        load_duration_ns=getattr(result, "load_duration", None),
    )


class LLMClient:
    """Small application-facing adapter around the Ollama wrapper."""

    def __init__(self, client: OllamaWrapper | None = None) -> None:
        self.client = client or OllamaWrapper(
            base_url=config.OLLAMA_BASE_URL,
            timeout_s=config.OLLAMA_TIMEOUT_SECONDS,
        )

    def generate_sql_with_metrics(self, question: str, schema: str) -> SQLGenerationResult:
        """Generate a read-only SQL query and return it with token/timing metrics."""
        result = self.client.generate_text(
            model=config.OLLAMA_MODEL,
            system=(
                "Tu es un assistant SQL MariaDB. Genere uniquement une requete "
                "SELECT ou WITH validee a partir du schema fourni. "
                "Ne genere jamais INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, "
                "TRUNCATE, GRANT ou plusieurs requetes. Retourne uniquement le SQL, "
                "sans Markdown ni explication. Dans cette base, une intervention "
                "en TP correspond aux valeurs type_seance qui commencent par 'TP' "
                "(TPA, TPB, TPC, TPD ou TPE), pas a la valeur exacte 'TP'. "
                "Utilise LIKE 'TP%' pour ce cas. De meme, CM-APP commence par CM "
                "et les types SAE commencent par SAE. "
                "IMPORTANT 1 : Toujours utiliser le mot-clé DISTINCT lorsque la "
                "question demande 'quels enseignants', 'qui' ou une liste de personnes, "
                "et TOUJOURS afficher 'nom_ens' et 'prenom_ens' dans le SELECT "
                "(jamais uniquement 'id_ens' ou 'titulaire_ens'). "
                "IMPORTANT 2 : La table 'details' est une vue qui regroupe déjà "
                "le nom, prénom, le cours et le type de séance. Privilégie TOUJOURS "
                "une requête simple sur 'details' sans faire de JOIN inutiles. "
                "IMPORTANT 3 : Les colonnes 'nom_ens' et 'prenom_ens' contiennent "
                "respectivement le nom de famille seul et le prénom seul. "
                "Ne cherche jamais un prénom et un nom complets dans la même colonne. "
                "Ne filtre JAMAIS sur 'nom_ens' ou 'prenom_ens' sauf si un nom ou prénom "
                "de personne est explicitement mentionné dans la question (n'y mets jamais "
                "un code de cours comme 'R3.02' ni une année). "
                "IMPORTANT 4 : La colonne 'id_cours' contient les codes de cours "
                "(ex. 'R3.02', 'SAE3.01') et la colonne 'intitule_cours' contient le nom du cours. "
                "IMPORTANT 5 : Lorsque tu fais une jointure (JOIN), utilise toujours des alias "
                "de table (ex. m, e, c) et prefixe TOUTES les colonnes dans SELECT, WHERE, "
                "GROUP BY et ORDER BY (ex. m.id_cours, m.type_seance, e.nom_ens) pour eviter "
                "toute erreur de colonne ambigue. Pour les questions sur une semaine (num_sem) "
                "ou la maquette, utilise maquette jointe a enseignants et cours."
            ),
            prompt=(
                f"Schema autorise:\n{schema}\n\n"
                "Exemple 1:\n"
                "Question: Quelles sont les séances de TD données par Aurélien Buret dans le cours Virtualisation avancée ?\n"
                "SQL: SELECT * FROM details WHERE prenom_ens = 'Aurélien' AND nom_ens = 'Buret' AND intitule_cours = 'Virtualisation avancée' AND type_seance LIKE 'TD%';\n\n"
                "Exemple 2:\n"
                "Question: Quels enseignants donnent des TP dans le cours Qualité de développement ?\n"
                "SQL: SELECT DISTINCT nom_ens, prenom_ens FROM details WHERE intitule_cours = 'Qualité de développement' AND type_seance LIKE 'TP%';\n\n"
                f"Question:\n{question}"
            ),
            options={"temperature": 0},
        )
        return _to_generation_result(result)

    def generate_sql(self, question: str, schema: str) -> str:
        """Generate a read-only SQL query from a natural-language question."""
        return self.generate_sql_with_metrics(question, schema).sql

    def correct_sql_with_metrics(
        self,
        question: str,
        schema: str,
        failed_sql: str,
        error_message: str,
    ) -> SQLGenerationResult:
        """Repair a generated SQL query after a validation or MariaDB error."""
        result = self.client.generate_text(
            model=config.OLLAMA_MODEL,
            system=(
                "Tu es un assistant SQL MariaDB. Corrige la requete SQL ci-dessous qui a echoue. "
                "Genere uniquement une requete SELECT ou WITH valide a partir du schema fourni, "
                "sans Markdown ni explication. Si une colonne est ambigue dans une jointure, "
                "utilise des alias de table et prefixe toutes les colonnes (ex. m.type_seance, e.nom_ens)."
            ),
            prompt=(
                f"Schema autorise:\n{schema}\n\n"
                f"Question:\n{question}\n\n"
                f"Requete en erreur:\n{failed_sql}\n\n"
                f"Erreur MariaDB/validation:\n{error_message}\n\n"
                "Requete SQL corrigee:"
            ),
            options={"temperature": 0},
        )
        return _to_generation_result(result)
