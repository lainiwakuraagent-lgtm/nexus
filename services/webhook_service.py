"""
Webhook delivery service.

Each webhook delivery is signed with HMAC-SHA256 using the webhook's secret.
Signature header: X-Nexus-Signature: sha256=<hex>

Delivery is best-effort: failures are logged but not retried in Phase 4.
Retry logic can be added in Phase 6.
"""
import hashlib
import hmac
import json
import logging
import uuid
from datetime import datetime

import httpx
from sqlalchemy.orm import Session

from ..models.webhook import WebhookSubscription

logger = logging.getLogger(__name__)


def create_webhook(
    db: Session,
    agent_id: str,
    callback_url: str,
    secret: str,
    conversation_id: str | None = None,
) -> WebhookSubscription:
    ws = WebhookSubscription(
        id=str(uuid.uuid4()),
        agent_id=agent_id,
        callback_url=callback_url,
        secret=secret,
        conversation_id=conversation_id,
    )
    db.add(ws)
    db.commit()
    db.refresh(ws)
    return ws


def get_webhooks_for_agent(db: Session, agent_id: str) -> list[WebhookSubscription]:
    return (
        db.query(WebhookSubscription)
        .filter(WebhookSubscription.agent_id == agent_id, WebhookSubscription.is_active.is_(True))
        .all()
    )


def get_webhooks_for_conversation(
    db: Session, agent_id: str, conversation_id: str
) -> list[WebhookSubscription]:
    """Get active webhooks for an agent that apply to a specific conversation."""
    return (
        db.query(WebhookSubscription)
        .filter(
            WebhookSubscription.agent_id == agent_id,
            WebhookSubscription.is_active.is_(True),
            (
                (WebhookSubscription.conversation_id == conversation_id)
                | (WebhookSubscription.conversation_id.is_(None))
            ),
        )
        .all()
    )


def get_webhook(db: Session, webhook_id: str, agent_id: str) -> WebhookSubscription | None:
    return (
        db.query(WebhookSubscription)
        .filter(WebhookSubscription.id == webhook_id, WebhookSubscription.agent_id == agent_id)
        .first()
    )


def delete_webhook(db: Session, ws: WebhookSubscription) -> None:
    db.delete(ws)
    db.commit()


def update_webhook(db: Session, ws: WebhookSubscription, is_active: bool) -> WebhookSubscription:
    ws.is_active = is_active
    db.commit()
    return ws


def _sign_payload(secret: str, body: bytes) -> str:
    sig = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={sig}"


def deliver_event(ws: WebhookSubscription, event: dict) -> None:
    """Deliver a single event to a webhook. Fires synchronously; call in background."""
    body = json.dumps(event).encode("utf-8")
    signature = _sign_payload(ws.secret, body)
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                ws.callback_url,
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-Nexus-Signature": signature,
                    "X-Nexus-Event": event.get("type", "unknown"),
                },
            )
            if resp.status_code >= 400:
                logger.warning(
                    "Webhook delivery failed: %s → %d for webhook %s",
                    ws.callback_url, resp.status_code, ws.id,
                )
    except Exception as exc:
        logger.warning("Webhook delivery error for %s: %s", ws.id, exc)
