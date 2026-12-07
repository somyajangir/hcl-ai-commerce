"""Password hashing (bcrypt) and login tokens (JWT)."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app import config
from app.errors import Unauthorized


def hash_password(password: str) -> str:
    # bcrypt adds a random salt automatically and stores it inside the hash
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_token(user_id: int, org_id: int, role: str) -> str:
    """The token carries who you are and which company you belong to. Expires in 60 minutes."""
    payload = {"sub": str(user_id), "org_id": org_id, "role": role,
               "exp": datetime.now(timezone.utc) + timedelta(minutes=config.JWT_EXPIRE_MINUTES)}
    return jwt.encode(payload, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, config.JWT_SECRET, algorithms=[config.JWT_ALGORITHM])
    except jwt.PyJWTError:
        raise Unauthorized("Your session has expired or is invalid. Please sign in again.")
