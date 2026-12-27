
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .core import User, SessionLocal, decode_token


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db)
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Bearer token required")

    try:
        uid = decode_token(authorization.split(" ", 1)[1])
    except ValueError as e:
        raise HTTPException(401, str(e))

    user = db.get(User, uid)

    if not user:
        raise HTTPException(401, "Unknown user")

    return user
