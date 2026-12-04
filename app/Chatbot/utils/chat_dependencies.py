from app.Chatbot.services.chat_service import ChatService


def get_chat_service() -> ChatService:
    return ChatService()
