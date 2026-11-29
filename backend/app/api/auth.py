"""
Endpoints de autenticación.

POST /api/v1/auth/register  → crea usuario (tier=free)
POST /api/v1/auth/login     → devuelve JWT
GET  /api/v1/auth/me        → datos del usuario autenticado
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenOut, UserOut

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
logger = logging.getLogger(__name__)


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    """
    Registra un nuevo usuario con tier=free.
    El email debe ser único.
    """
    existing = db.query(User).filter_by(email=body.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una cuenta con ese email.",
        )

    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("Usuario registrado: %s", user.email)
    return _user_out(user)


@router.post("/login", response_model=TokenOut)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    """
    Autentica con email + contraseña.
    Devuelve JWT de acceso.
    """
    user = db.query(User).filter_by(email=body.email).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cuenta desactivada.",
        )

    token = create_access_token(user.id)
    return TokenOut(
        access_token=token,
        subscription_tier=user.subscription_tier,
    )


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    """Devuelve el perfil del usuario autenticado."""
    return _user_out(user)


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        role=user.role,
        subscription_tier=user.subscription_tier,
        is_premium=user.is_premium(),
        created_at=user.created_at,
    )
