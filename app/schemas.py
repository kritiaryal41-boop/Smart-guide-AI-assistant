from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class JobCreate(BaseModel):
    document_id: str
    topic: str = Field(min_length=1, max_length=200)
    audience: str = Field(min_length=1, max_length=100)

    @field_validator("topic", "audience")
    @classmethod
    def strip_nonempty_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank")
        return value


class ReviewRequest(BaseModel):
    decision: str = Field(pattern="^(approve|revise)$")
    feedback: str | None = Field(default=None, max_length=4000)


class DocumentRead(BaseModel):
    id: str
    filename: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RevisionRead(BaseModel):
    revision_number: int
    draft: str
    critique: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class JobRead(BaseModel):
    id: str
    document_id: str
    topic: str
    audience: str
    status: str
    draft: str | None
    critique: str | None
    revision_count: int
    error: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
