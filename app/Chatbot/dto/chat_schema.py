from pydantic import BaseModel, Field, field_validator


class ChatPromptRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)

    @field_validator("prompt")
    @classmethod
    def validate_prompt(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Prompt cannot be empty")
        return value


class ChatPromptResponse(BaseModel):
    response: str
