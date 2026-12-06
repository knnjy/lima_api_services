import json
import os
import re
from pathlib import Path
from typing import Any


class ChatConfigurationError(Exception):
    pass


class ChatService:
    def send_prompt(self, prompt: str) -> str:
        responses = self._load_responses()
        normalized_prompt = prompt.strip().casefold()

        matched_response = None
        matched_score = (float("-inf"), 0)
        for response_key in ("responses", "responses_tl"):
            configured_responses = responses.get(response_key)
            if isinstance(configured_responses, dict):
                for keyword, response in configured_responses.items():
                    if (
                        isinstance(keyword, str)
                        and isinstance(response, str)
                        and self._matches_keyword(normalized_prompt, keyword)
                    ):
                        score = (0, len(keyword.strip()))
                        if score > matched_score:
                            matched_response = response
                            matched_score = score
                continue
            if not isinstance(configured_responses, list):
                continue

            for item in configured_responses:
                if not isinstance(item, dict):
                    continue
                response = item.get("response")
                if not isinstance(response, str):
                    continue
                priority = item.get("priority", 0)
                if not isinstance(priority, (int, float)):
                    priority = 0
                triggers = []
                for trigger_field in ("keywords", "questions"):
                    field_values = item.get(trigger_field, [])
                    if isinstance(field_values, list):
                        triggers.extend(field_values)
                for trigger in triggers:
                    if (
                        isinstance(trigger, str)
                        and self._matches_keyword(normalized_prompt, trigger)
                    ):
                        score = (priority, len(trigger.strip()))
                        if score <= matched_score:
                            continue
                        matched_response = response
                        matched_score = score

        if matched_response is not None:
            return self._validate_content(matched_response)
        default_key = "default_tl" if self._is_tagalog(normalized_prompt) else "default"
        return self._validate_content(
            responses.get(default_key, responses.get("default"))
        )

    @classmethod
    def _is_tagalog(cls, prompt: str) -> bool:
        indicators = (
            "ako",
            "alin",
            "ang",
            "ano",
            "ba",
            "bakit",
            "dapat",
            "hindi",
            "kailan",
            "kailangan",
            "ko",
            "kumusta",
            "mga",
            "mo",
            "opo",
            "paano",
            "po",
            "saan",
            "siya",
            "tayo",
            "tulong",
            "wala",
        )
        return any(cls._matches_keyword(prompt, word) for word in indicators)

    @staticmethod
    def _matches_keyword(prompt: str, keyword: str) -> bool:
        normalized_keyword = keyword.strip().casefold()
        if not normalized_keyword:
            return False
        pattern = rf"(?<!\w){re.escape(normalized_keyword)}(?!\w)"
        return re.search(pattern, prompt) is not None

    def _load_responses(self) -> dict[str, Any]:
        configured_path = os.getenv("CHATBOT_RESPONSES_PATH", "").strip()
        if configured_path:
            path = Path(configured_path)
        else:
            path = (
                Path(__file__).resolve().parents[3]
                / "resources"
                / "datasets"
                / "chatbotStaticResponses"
                / "chatResponse.json"
            )

        try:
            with path.open(encoding="utf-8") as response_file:
                responses = json.load(response_file)
        except (OSError, json.JSONDecodeError) as exc:
            raise ChatConfigurationError(
                "Automatic chatbot response JSON is unavailable"
            ) from exc

        if not isinstance(responses, dict):
            raise ChatConfigurationError(
                "Automatic chatbot response JSON must contain a JSON object"
            )
        if not isinstance(responses.get("default"), str):
            raise ChatConfigurationError(
                "Automatic chatbot response JSON must define a default response"
            )
        if "default_tl" in responses and not isinstance(
            responses["default_tl"], str
        ):
            raise ChatConfigurationError(
                "Tagalog chatbot default response must be a string"
            )
        return responses

    @staticmethod
    def _validate_content(content: object) -> str:
        if not isinstance(content, str) or not content.strip():
            raise ChatConfigurationError(
                "Automatic chatbot response cannot be empty"
            )
        return content.strip()
