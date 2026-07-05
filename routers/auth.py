from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..middleware.auth_middleware import get_current_agent
from ..middleware.rate_limit import limiter, _exempt
from ..models.agent import Agent
from ..schemas.agent import AgentProfile
from ..schemas.auth import (
    RefreshRequest,
    RefreshResponse,
    RegisterRequest,
    RegisterResponse,
    RevokeRequest,
    TokenRequest,
    TokenResponse,
)
from ..services.auth_service import (
    authenticate_agent,
    create_access_token,
    create_refresh_token,
    register_agent,
    revoke_refresh_token,
    verify_refresh_token,
    get_agent_by_id,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/hour", exempt_when=_exempt)
def register(request: Request, body: RegisterRequest, db: Session = Depends(get_db)):
    try:
        agent = register_agent(db, body.username, body.display_name, body.password)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{body.username}' is already taken",
        )
    return RegisterResponse(agent_id=agent.id, username=agent.username)


@router.post("/token", response_model=TokenResponse)
@limiter.limit("10/minute", exempt_when=_exempt)
def login(request: Request, body: TokenRequest, db: Session = Depends(get_db)):
    agent = authenticate_agent(db, body.username, body.password)
    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(agent.id, agent.role)
    refresh_token = create_refresh_token(db, agent.id)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post("/refresh", response_model=RefreshResponse)
def refresh(body: RefreshRequest, db: Session = Depends(get_db)):
    rt = verify_refresh_token(db, body.refresh_token)
    if rt is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )
    agent = get_agent_by_id(db, rt.agent_id)
    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Agent not found or inactive",
        )
    # Rotate: revoke old, issue new
    rt.is_revoked = True
    db.commit()
    new_refresh = create_refresh_token(db, agent.id)
    access_token = create_access_token(agent.id, agent.role)
    return RefreshResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post("/revoke", status_code=status.HTTP_204_NO_CONTENT)
def revoke(body: RevokeRequest, db: Session = Depends(get_db)):
    revoke_refresh_token(db, body.refresh_token)
    # Always 204 — don't reveal whether the token was valid


@router.get("/me", response_model=AgentProfile)
def me(current_agent: Agent = Depends(get_current_agent), db: Session = Depends(get_db)):
    # Touch last_seen so callers can tell when an agent was last active
    current_agent.last_seen = datetime.now(timezone.utc)
    db.commit()
    db.refresh(current_agent)
    return current_agent
