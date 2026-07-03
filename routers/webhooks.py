from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..middleware.auth_middleware import get_current_agent
from ..models.agent import Agent
from ..schemas.webhook import CreateWebhookRequest, UpdateWebhookRequest, WebhookSummary
from ..services import webhook_service as svc

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/", response_model=WebhookSummary, status_code=status.HTTP_201_CREATED)
def create_webhook(
    body: CreateWebhookRequest,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    ws = svc.create_webhook(
        db,
        agent_id=current_agent.id,
        callback_url=body.callback_url,
        secret=body.secret,
        conversation_id=body.conversation_id,
    )
    return ws


@router.get("/", response_model=list[WebhookSummary])
def list_webhooks(
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    return svc.get_webhooks_for_agent(db, current_agent.id)


@router.delete("/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_webhook(
    webhook_id: str,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    ws = svc.get_webhook(db, webhook_id, current_agent.id)
    if ws is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook not found")
    svc.delete_webhook(db, ws)


@router.patch("/{webhook_id}", response_model=WebhookSummary)
def update_webhook(
    webhook_id: str,
    body: UpdateWebhookRequest,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    ws = svc.get_webhook(db, webhook_id, current_agent.id)
    if ws is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook not found")
    return svc.update_webhook(db, ws, body.is_active)
