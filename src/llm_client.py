"""Adaptador opcional para enriquecer el informe con un LLM OpenAI-compatible (Ollama/OpenAI)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path


class LLMConfigurationError(ValueError):
    """Error cuando la configuración del LLM es inválida o incompleta."""


class LLMRequestError(RuntimeError):
    """Error de red o respuesta inválida desde el proveedor LLM."""


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    model: str
    api_key: str = ""
    timeout_seconds: float = 20.0

    def validate(self) -> None:
        parsed = urllib.parse.urlparse(self.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise LLMConfigurationError("LLM_BASE_URL debe usar esquema http:// o https:// válido.")
        if not self.model.strip():
            raise LLMConfigurationError("LLM_MODEL es obligatorio cuando AGENT_MODE=llm.")
        if self.timeout_seconds <= 0 or self.timeout_seconds > 120:
            raise LLMConfigurationError("LLM_TIMEOUT_SECONDS debe estar entre 1 y 120.")


def load_dotenv(path: Path | str = ".env") -> None:
    """Carga variables desde .env sin sobrescribir las ya definidas en el entorno."""
    env_path = Path(path)
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


class OpenAICompatibleClient:
    """Cliente minimalista sobre `urllib.request` para `/chat/completions`."""

    def __init__(self, config: LLMConfig) -> None:
        config.validate()
        self._config = config

    @classmethod
    def from_env(cls, dotenv_path: Path | str | None = ".env") -> "OpenAICompatibleClient":
        if dotenv_path is not None:
            load_dotenv(dotenv_path)
        config = LLMConfig(
            base_url=os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1").rstrip("/"),
            model=os.environ.get("LLM_MODEL", "").strip(),
            api_key=os.environ.get("LLM_API_KEY", "").strip(),
            timeout_seconds=float(os.environ.get("LLM_TIMEOUT_SECONDS", "20")),
        )
        return cls(config)

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        endpoint = f"{self._config.base_url}/chat/completions"
        payload = {
            "model": self._config.model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {"Content-Type": "application/json"}
        if self._config.api_key:
            headers["Authorization"] = f"Bearer {self._config.api_key}"

        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._config.timeout_seconds) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise LLMRequestError(f"El proveedor LLM respondió HTTP {exc.code}.") from exc
        except urllib.error.URLError as exc:
            raise LLMRequestError(
                f"No se pudo conectar al endpoint LLM ({self._config.base_url}): {exc.reason}"
            ) from exc

        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMRequestError("Respuesta inesperada del proveedor LLM.") from exc

        if not isinstance(content, str) or not content.strip():
            raise LLMRequestError("El proveedor LLM devolvió una respuesta vacía.")
        return content.strip()
