import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from ..config import settings
from ..models.agent import Agent
from ..models.token import RefreshToken

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def generate_salt() -> str:
    return secrets.token_hex(32)


def create_access_token(agent_id: str, role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": agent_id,
        "role": role,
        "exp": expire,
        "type": "access",
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> dict:
    """Decode and validate an access token. Raises JWTError on failure."""
    payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    if payload.get("type") != "access":
        raise JWTError("Not an access token")
    return payload


def _hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def create_refresh_token(db: Session, agent_id: str) -> str:
    raw = secrets.token_urlsafe(64)
    token_hash = _hash_refresh_token(raw)
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    rt = RefreshToken(
        id=str(uuid.uuid4()),
        agent_id=agent_id,
        token_hash=token_hash,
        expires_at=expires_at,
    )
    db.add(rt)
    db.commit()
    return raw


def verify_refresh_token(db: Session, raw: str) -> RefreshToken | None:
    token_hash = _hash_refresh_token(raw)
    rt = (
        db.query(RefreshToken)
        .filter(
            RefreshToken.token_hash == token_hash,
            RefreshToken.is_revoked.is_(False),
            RefreshToken.expires_at > datetime.now(timezone.utc),
        )
        .first()
    )
    return rt


def revoke_refresh_token(db: Session, raw: str) -> bool:
    rt = verify_refresh_token(db, raw)
    if rt is None:
        return False
    rt.is_revoked = True
    db.commit()
    return True


def register_agent(db: Session, username: str, display_name: str | None, password: str) -> Agent:
    salt = generate_salt()
    agent = Agent(
        id=str(uuid.uuid4()),
        username=username,
        display_name=display_name,
        password_hash=hash_password(password),
        derived_key_salt=salt,
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


def authenticate_agent(db: Session, username: str, password: str) -> Agent | None:
    agent = db.query(Agent).filter(Agent.username == username, Agent.is_active.is_(True)).first()
    if agent is None:
        return None
    if not verify_password(password, agent.password_hash):
        return None
    agent.last_seen = datetime.now(timezone.utc)
    db.commit()
    return agent


def get_agent_by_id(db: Session, agent_id: str) -> Agent | None:
    return db.query(Agent).filter(Agent.id == agent_id, Agent.is_active.is_(True)).first()
