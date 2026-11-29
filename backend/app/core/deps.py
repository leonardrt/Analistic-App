"""
Dependencias de FastAPI reutilizables para autenticación y autorización.

get_optional_user  → devuelve User o None (endpoints públicos con mejoras para auth)
get_current_user   → requiere autenticación, 401 si no
require_premium    → requiere tier 'premium' activo, 403 si no
"""

from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database import get_db
from app.models.user import User

_bearer = HTTPBearer(auto_error=False)


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User | None:
    """
    Extrae el usuario del JWT si está presente.
    No lanza error si no hay token — devuelve None.
    """
    if credentials is None:
        return None
    user_id = decode_access_token(credentials.credentials)
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return None
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Requiere JWT válido. Lanza 401 si no."""
    user = get_optional_user(credentials=credentials, db=db)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticación requerida",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_premium(user: User = Depends(get_current_user)) -> User:
    """Requiere tier 'premium'. Lanza 403 si no."""
    if not user.is_premium():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta función requiere suscripción premium.",
        )
    return user
