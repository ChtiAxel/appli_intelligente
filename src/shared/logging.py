"""Shared logging configuration."""

import logging
import os
import sys


def get_logger(name: str) -> logging.Logger:
    """Return a logger using the application-wide naming convention."""
    return logging.getLogger(f"natur_sql.{name}")


def configure_logging() -> None:
    """Affiche les logs de l'application sur la sortie standard (visibles avec `docker logs`).

    Le niveau se règle avec la variable d'environnement LOG_LEVEL (INFO par défaut).
    """
    level = os.getenv("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s : %(message)s",
        stream=sys.stdout,
    )
    # Gradio utilise httpx en interne : on ne garde que ses avertissements et erreurs.
    for noisy in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
