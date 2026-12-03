"""Request and response shapes for login and signup."""

from __future__ import annotations

import re
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class SignupRequest(BaseModel):
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=8, max_length=200)
    display_name: str | None = Field(default=None, max_length=255)

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_RE.match(cleaned):
            raise ValueError("Enter a valid email address.")
        return cleaned


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=200)

    @field_validator("email")
    @classmethod
    def _normalise(cls, value: str) -> str:
        return value.strip().lower()


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str | None


class AuthResponse(BaseModel):
    token: str
    user: UserPublic
    # Only returned at signup and after a password reset, once. It is not stored in clear.
    recovery_code: str | None = None


class RegenerateCodeRequest(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class RecoveryCodeResponse(BaseModel):
    recovery_code: str


class ResetPasswordRequest(BaseModel):
    email: str = Field(min_length=1, max_length=320)
    recovery_code: str = Field(min_length=10, max_length=40)
    new_password: str = Field(min_length=8, max_length=200)

    @field_validator("email")
    @classmethod
    def _normalise(cls, value: str) -> str:
        return value.strip().lower()
