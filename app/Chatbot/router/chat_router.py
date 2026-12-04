from fastapi import APIRouter

from app.Chatbot.controllers.chat_controller import ChatController
from app.Chatbot.dto.chat_schema import (
    ChatPromptRequest,
    ChatPromptResponse,
)


router = APIRouter(prefix="/chat", tags=["chat"])
controller = ChatController()

router.add_api_route(
    "",
    controller.send_prompt,
    methods=["POST"],
    response_model=ChatPromptResponse,
)
