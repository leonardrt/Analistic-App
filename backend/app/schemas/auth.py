from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, field_validator


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def password_min_length(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("La contraseña debe tener al menos 8 caracteres.")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    subscription_tier: str


class UserOut(BaseModel):
    id: int
    email: str
    role: str
    subscription_tier: str
    is_premium: bool
    created_at: datetime

    model_config = {"from_attributes": True}
