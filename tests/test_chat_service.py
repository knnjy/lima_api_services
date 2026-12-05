import unittest
from unittest.mock import patch

from app.Chatbot.services.chat_service import ChatService


class ChatServiceTests(unittest.TestCase):
    def test_sends_general_knowledge_prompt_without_retrieval(self) -> None:
        service = ChatService()
        providers = (
            (
                "ollama",
                {
                    "message": {"content": "Answer"},
                },
                "OLLAMA_MODEL",
            ),
            (
                "openai",
                {
                    "choices": [{"message": {"content": "Answer"}}],
                },
                "OPENAI_API_KEY",
            ),
        )

        for provider, response, credential_name in providers:
            with self.subTest(provider=provider):
                environment = {
                    "CHAT_PROVIDER": provider,
                    credential_name: "test-value",
                }
                with patch.dict("os.environ", environment, clear=True):
                    with patch(
                        "app.Chatbot.utils.knowledge_base.retrieve_knowledge"
                    ) as retrieve_knowledge:
                        with patch.object(
                            service,
                            "_post_json",
                            return_value=response,
                        ) as post_json:
                            result = service.send_prompt("Question about pigs")

                self.assertEqual(result, "Answer")
                retrieve_knowledge.assert_not_called()
                request_payload = post_json.call_args.args[1]
                self.assertIn(
                    "use your general knowledge",
                    request_payload["messages"][0]["content"],
                )
                self.assertIn(
                    "You do not have access to the user's farm records",
                    request_payload["messages"][0]["content"],
                )
                self.assertNotIn(
                    "RELEVANT LOCAL KNOWLEDGE-BASE DATA",
                    request_payload["messages"][0]["content"],
                )
                self.assertEqual(
                    request_payload["messages"][1]["content"],
                    "Question about pigs",
                )
