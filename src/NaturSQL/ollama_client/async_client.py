"""Client Ollama asynchrone (aiohttp).

Les appels à /api/generate ne bloquent pas la boucle d'événements :
Gradio peut continuer à servir l'interface pendant que le LLM répond.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any, Mapping, Optional

import aiohttp

from NaturSQL import config
from shared.logging import get_logger

from .ollama_wrapper_iut import OllamaConnectionError, OllamaResponseError

logger = get_logger("ollama_client.async_client")


@dataclass(frozen=True, slots=True)
class AsyncOllamaResult:
    response: str
    model: str
    prompt_eval_count: int | None
    eval_count: int | None
    total_duration: int | None
    load_duration: int | None
    request_duration_ms: float = 0.0


class AsyncOllamaClient:
    """Adaptateur asynchrone minimal autour de POST /api/generate."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout_s: Optional[float] = None,
        keep_alive: Optional[str] = None,
    ) -> None:
        self.base_url = (base_url or config.OLLAMA_BASE_URL).rstrip("/")
        self.model = model or config.OLLAMA_MODEL
        self.timeout_s = timeout_s if timeout_s is not None else config.OLLAMA_TIMEOUT_SECONDS
        self.keep_alive = keep_alive if keep_alive is not None else config.OLLAMA_KEEP_ALIVE

    async def generate(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        options: Optional[Mapping[str, Any]] = None,
        think: Optional[bool] = None,
        format: Optional[str] = None,
        fail_on_length: bool = True,
    ) -> str:
        """Envoie un prompt (stream=false) et retourne le texte généré.

        ``format="json"`` demande à Ollama une sortie JSON valide.
        """
        return (
            await self.generate_with_metrics(
                prompt,
                system=system,
                options=options,
                think=think,
                format=format,
                fail_on_length=fail_on_length,
            )
        ).response

    async def generate_with_metrics(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        options: Optional[Mapping[str, Any]] = None,
        think: Optional[bool] = None,
        format: Optional[str] = None,
        fail_on_length: bool = True,
    ) -> AsyncOllamaResult:
        """Envoie un prompt et retourne le texte ainsi que les compteurs Ollama."""
        body: dict[str, Any] = {"model": self.model, "prompt": prompt, "stream": False}
        if format is not None:
            body["format"] = format
        if self.keep_alive is not None:
            body["keep_alive"] = self.keep_alive
        if think is not None:
            body["think"] = think
        if system is not None:
            body["system"] = system
        if options is not None:
            body["options"] = dict(options)

        url = f"{self.base_url}/api/generate"
        connect_timeout = min(3.0, self.timeout_s)
        timeout = aiohttp.ClientTimeout(
            total=self.timeout_s,
            connect=connect_timeout,
            sock_connect=connect_timeout,
        )
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(url, json=body) as response:
                    status = response.status
                    raw = await response.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            logger.error("Impossible de joindre Ollama à %s : %s", url, exc)
            raise OllamaConnectionError("Le serveur IA est actuellement indisponible.") from exc

        if status != 200:
            logger.error("Ollama a répondu %s sur %s : %r", status, url, raw[:200])
            raise OllamaResponseError(f"Le serveur IA a renvoyé une erreur HTTP {status}.")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.error("Réponse non-JSON depuis %s : %r", url, raw[:200])
            raise OllamaResponseError("Le serveur IA a renvoyé une réponse invalide.") from exc

        text = payload.get("response") if isinstance(payload, dict) else None
        if not isinstance(text, str):
            raise OllamaResponseError(f"Réponse /api/generate inattendue : {payload!r}")
        if fail_on_length and payload.get("done_reason") == "length":
            raise OllamaResponseError(
                "La réponse de l'IA a été interrompue avant la fin (limite de longueur atteinte). Veuillez réessayer."
            )

        def optional_int(key: str) -> int | None:
            value = payload.get(key)
            return value if isinstance(value, int) and not isinstance(value, bool) else None

        return AsyncOllamaResult(
            response=text,
            model=str(payload.get("model") or self.model),
            prompt_eval_count=optional_int("prompt_eval_count"),
            eval_count=optional_int("eval_count"),
            total_duration=optional_int("total_duration"),
            load_duration=optional_int("load_duration"),
        )
