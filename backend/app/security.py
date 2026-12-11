import base64
import hashlib
import hmac
import secrets
from datetime import timedelta

import jwt
from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import COOKIE_SECURE, SECRET_KEY
from .db import get_db
from .models import RefreshToken, User, now

bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    return base64.b64encode(salt + key).decode()


def check_password(password: str, stored: str) -> bool:
    raw = base64.b64decode(stored)
    return hmac.compare_digest(raw[16:], hashlib.scrypt(password.encode(), salt=raw[:16], n=16384, r=8, p=1))


DUMMY_PASSWORD_HASH = hash_password("not-a-real-account-password")


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> User:
    try:
        payload = jwt.decode(
            credentials.credentials if credentials else "",
            SECRET_KEY,
            algorithms=["HS256"],
            audience="careerpilot",
            issuer="careerpilot",
        )
        if payload.get("type") != "access":
            raise ValueError()
        user = db.get(User, payload["sub"])
        if not user:
            raise ValueError()
        return user
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(401, "Please sign in again")


def issue_tokens(db: Session, user: User, response: Response):
    refresh = secrets.token_urlsafe(48)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hashlib.sha256(refresh.encode()).hexdigest(),
            expires_at=now() + timedelta(days=7),
        )
    )
    db.commit()
    response.set_cookie(
        "refresh_token",
        refresh,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        max_age=604800,
        path="/api/auth",
    )
    token = jwt.encode(
        {
            "sub": user.id,
            "exp": now() + timedelta(minutes=30),
            "iat": now(),
            "type": "access",
            "aud": "careerpilot",
            "iss": "careerpilot",
        },
        SECRET_KEY,
        algorithm="HS256",
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "name": user.name, "email": user.email},
    }


def rotate_refresh(db: Session, request: Request, response: Response):
    raw = request.cookies.get("refresh_token", "")
    record = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hashlib.sha256(raw.encode()).hexdigest())
    )
    if not record or record.expires_at.replace(tzinfo=now().tzinfo) < now():
        raise HTTPException(401, "Session expired")
    user = db.get(User, record.user_id)
    # Atomic consumption prevents a replay even across concurrent requests.
    consumed = db.execute(delete(RefreshToken).where(RefreshToken.id == record.id))
    if consumed.rowcount != 1:
        db.rollback()
        raise HTTPException(401, "Session already refreshed")
    return issue_tokens(db, user, response)
