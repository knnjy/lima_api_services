from fastapi import APIRouter

from app.Chatbot.controllers.chat_controller import ChatController
from app.Chatbot.dto.chat_schema import (
    ChatPromptRequest,
    ChatPromptResponse,
)


router = APIRouter(tags=["chat"])
controller = ChatController()

router.add_api_route(
    "/chatbot",
    controller.send_prompt,
    methods=["POST"],
    response_model=ChatPromptResponse,
)

router.add_api_route(
    "/chat",
    controller.send_prompt,
    methods=["POST"],
    response_model=ChatPromptResponse,
)
