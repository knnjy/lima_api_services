import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.Chatbot.services.chat_service import ChatService


class ChatServiceTests(unittest.TestCase):
    def test_returns_configured_automatic_response(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            response_path = Path(temporary_directory) / "responses.json"
            response_path.write_text(
                json.dumps({
                    "default": "Default response",
                    "responses": [
                        {"keywords": ["pig"], "response": "Pig response"},
                        {
                            "keywords": ["pig feed", "feed"],
                            "response": "Feed response",
                        },
                    ],
                }),
                encoding="utf-8",
            )

            with patch.dict(
                "os.environ",
                {"CHATBOT_RESPONSES_PATH": str(response_path)},
                clear=True,
            ):
                service = ChatService()
                self.assertEqual(
                    service.send_prompt("Can you help me with pig feed?"),
                    "Feed response",
                )
                self.assertEqual(
                    service.send_prompt("Unconfigured question"),
                    "Default response",
                )
                self.assertEqual(
                    service.send_prompt("A matching question"),
                    "Default response",
                )

    def test_answers_common_livestock_questions_from_default_json(self) -> None:
        service = ChatService()

        self.assertIn(
            "Good livestock management",
            service.send_prompt("What does good livestock management involve?"),
        )
        self.assertIn(
            "fresh water",
            service.send_prompt("What kind of water should I give my goats?").lower(),
        )
        self.assertIn(
            "diet change",
            service.send_prompt("What feed should I give my goats?").lower(),
        )
        self.assertIn(
            "veterinarian",
            service.send_prompt("What medicine should I give my sick pig?").lower(),
        )
        self.assertIn(
            "feed stock records",
            service.send_prompt("How do I manage feed stock in LiMa?").lower(),
        )

    def test_answers_tagalog_questions_and_uses_tagalog_fallback(self) -> None:
        service = ChatService()

        self.assertIn(
            "maayos na pamamahala",
            service.send_prompt("Paano ko pamamahalaan ang sakahan ng mga hayop?").lower(),
        )
        self.assertIn(
            "pagpaparehistro",
            service.send_prompt("Paano magdagdag ng hayop sa LiMa?").lower(),
        )
        self.assertIn(
            "pakain",
            service.send_prompt("Ano ang dapat ipakain sa kambing?").lower(),
        )
        self.assertTrue(
            service.send_prompt("Ano ang lagay ng panahon bukas?").startswith(
                "Wala akong nahanap"
            )
        )
