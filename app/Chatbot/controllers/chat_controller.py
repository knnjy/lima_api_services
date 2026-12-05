from fastapi import Depends, HTTPException, status

from app.Authentication.dependencies import (
    AuthenticatedUser,
    get_authenticated_user,
)
from app.Chatbot.dto.chat_schema import (
    ChatPromptRequest,
    ChatPromptResponse,
)
from app.Chatbot.services.chat_service import (
    ChatConfigurationError,
    ChatProviderUnavailableError,
    ChatService,
)
from app.Chatbot.utils.chat_dependencies import get_chat_service
from app.Chatbot.utils.knowledge_base import KnowledgeBaseUnavailableError


class ChatController:
    def send_prompt(
        self,
        request: ChatPromptRequest,
        _authenticated_user: AuthenticatedUser = Depends(
            get_authenticated_user
        ),
        chat_service: ChatService = Depends(get_chat_service),
    ) -> ChatPromptResponse:
        try:
            response = chat_service.send_prompt(request.prompt)
        except KnowledgeBaseUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Livestock knowledge base is unavailable",
            ) from exc
        except ChatConfigurationError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Chat provider is not configured",
            ) from exc
        except ChatProviderUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Chat provider is unavailable",
            ) from exc

        return ChatPromptResponse(response=response)
