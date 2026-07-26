"""Authentication + RBAC helpers.

Two independent auth paths:
  * Zone nodes authenticate with a per-zone API key in the X-API-Key header
    (TC10a) — a reading from an unregistered source is rejected.
  * Dashboard users authenticate with a JWT bearer token from /api/auth/login.
    Roles (staff/admin) are checked on the BACKEND for every protected route,
    not just hidden in the UI (TC10b, TC13b).
"""
from __future__ import annotations

import hashlib
import hmac
import os
from datetime import datetime, timedelta
from typing import Optional

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import User, Zone

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


# ---- passwords (pbkdf2, no native deps) ----
def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)
    return salt.hex() + "$" + dk.hex()


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, dk_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 100_000)
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


# ---- JWT ----
def make_token(user: User) -> str:
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "exp": datetime.utcnow() + timedelta(minutes=settings.JWT_TTL_MIN),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALG)


def decode_token(token: Optional[str]) -> Optional[dict]:
    """Validate a JWT and return its payload, or None. Used for the WebSocket
    handshake, where the token arrives as a ?token= query param (browsers can't
    set an Authorization header on a WebSocket)."""
    if not token:
        return None
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALG])
    except jwt.PyJWTError:
        return None


def current_user(token: Optional[str] = Depends(oauth2),
                 db: Session = Depends(get_db)) -> User:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALG])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token")
    user = db.get(User, int(payload["sub"]))
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "user no longer exists")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    """Backend-enforced admin gate (TC13b) — used on admin-only endpoints."""
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "admin role required")
    return user


def authenticate_zone(x_api_key: Optional[str] = Header(default=None),
                      db: Session = Depends(get_db)) -> Zone:
    """Zone-node auth: the API key must match a registered zone (TC10a)."""
    if not x_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing X-API-Key")
    zone = db.query(Zone).filter(Zone.api_key == x_api_key).one_or_none()
    if not zone:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unregistered zone / bad API key")
    return zone
