import logging
import os
from typing import Any

import httpx

from app.Chatbot.utils.chat_constraints import SYSTEM_PROMPT


logger = logging.getLogger(__name__)


class ChatConfigurationError(Exception):
    pass


class ChatProviderUnavailableError(Exception):
    pass


class ChatService:
    def send_prompt(self, prompt: str) -> str:
        provider = os.getenv("CHAT_PROVIDER", "ollama").strip().lower()
        if provider == "ollama":
            return self._send_to_ollama(prompt, SYSTEM_PROMPT)
        if provider == "openai":
            return self._send_to_openai(prompt, SYSTEM_PROMPT)
        raise ChatConfigurationError(
            "CHAT_PROVIDER must be either 'ollama' or 'openai'"
        )

    def _send_to_ollama(self, prompt: str, system_prompt: str) -> str:
        base_url = os.getenv(
            "OLLAMA_BASE_URL",
            "http://localhost:11434",
        ).strip().rstrip("/")
        model = os.getenv("OLLAMA_MODEL", "llama3.2").strip()
        if not base_url or not model:
            raise ChatConfigurationError(
                "OLLAMA_BASE_URL and OLLAMA_MODEL must be configured"
            )

        payload = self._post_json(
            f"{base_url}/api/chat",
            {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
            },
        )
        try:
            message = payload["message"]
            content = message["content"]
        except (KeyError, TypeError) as exc:
            raise ChatProviderUnavailableError(
                "Ollama returned an invalid response"
            ) from exc

        return self._validate_content(content)

    def _send_to_openai(self, prompt: str, system_prompt: str) -> str:
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
        if not api_key:
            raise ChatConfigurationError(
                "OPENAI_API_KEY is required when CHAT_PROVIDER=openai"
            )
        if not model:
            raise ChatConfigurationError(
                "OPENAI_MODEL must be configured"
            )

        payload = self._post_json(
            "https://api.openai.com/v1/chat/completions",
            {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
            },
            headers={"Authorization": f"Bearer {api_key}"},
        )
        try:
            content = payload["choices"][0]["message"]["content"]
        except (IndexError, KeyError, TypeError) as exc:
            raise ChatProviderUnavailableError(
                "OpenAI returned an invalid response"
            ) from exc

        return self._validate_content(content)

    @staticmethod
    def _post_json(
        url: str,
        payload: dict[str, object],
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        try:
            with httpx.Client(timeout=120.0) as client:
                response = client.post(
                    url,
                    json=payload,
                    headers=headers,
                )
                response.raise_for_status()
                result = response.json()
        except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
            logger.exception("Chat provider request failed")
            raise ChatProviderUnavailableError from exc

        if not isinstance(result, dict):
            raise ChatProviderUnavailableError(
                "Chat provider returned an invalid response"
            )
        return result

    @staticmethod
    def _validate_content(content: object) -> str:
        if not isinstance(content, str) or not content.strip():
            raise ChatProviderUnavailableError(
                "Chat provider returned an empty response"
            )
        return content.strip()
