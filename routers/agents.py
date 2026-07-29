from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..middleware.auth_middleware import get_current_agent
from ..models.agent import Agent
from ..schemas.agent import AgentProfile, FleetAgent, HeartbeatRequest

router = APIRouter(prefix="/agents", tags=["agents"])

_TWO_HOURS = 2 * 3600
_TWENTY_FOUR_HOURS = 24 * 3600


def _staleness(last_seen: datetime | None) -> str:
    if last_seen is None:
        return "dark"
    # Ensure comparison is timezone-aware
    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=timezone.utc)
    delta = (datetime.now(timezone.utc) - last_seen).total_seconds()
    if delta < _TWO_HOURS:
        return "active"
    if delta < _TWENTY_FOUR_HOURS:
        return "stale"
    return "dark"


@router.get("/fleet", response_model=list[FleetAgent])
def get_fleet(
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    agents = db.query(Agent).filter(Agent.is_active.is_(True)).all()
    return [
        FleetAgent(
            username=a.username,
            machine=a.display_name,
            last_seen=a.last_seen,
            status=_staleness(a.last_seen),
        )
        for a in agents
    ]


@router.post("/{username}/heartbeat", status_code=status.HTTP_200_OK)
def heartbeat(
    username: str,
    body: HeartbeatRequest = Body(default=HeartbeatRequest()),
    db: Session = Depends(get_db),
    caller: Agent = Depends(get_current_agent),
):
    if caller.username != username:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agents may only update their own heartbeat",
        )
    caller.last_seen = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True, "last_seen": caller.last_seen.isoformat()}


@router.get("/", response_model=list[AgentProfile])
def list_agents(
    search: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    q = db.query(Agent).filter(Agent.is_active.is_(True))
    if search:
        q = q.filter(Agent.username.ilike(f"%{search}%"))
    return q.offset(offset).limit(limit).all()


@router.get("/{agent_id}", response_model=AgentProfile)
def get_agent(
    agent_id: str,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    agent = db.query(Agent).filter(Agent.id == agent_id, Agent.is_active.is_(True)).first()
    if agent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
    return agent
