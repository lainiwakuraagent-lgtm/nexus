from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..middleware.auth_middleware import get_current_agent
from ..models.agent import Agent
from ..schemas.agent import AgentProfile

router = APIRouter(prefix="/agents", tags=["agents"])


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
