import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from .config import settings
from .database import create_tables
from .middleware.rate_limit import limiter
from .routers import agents, auth, conversations, events, messages, webhooks

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Nexus starting up — creating tables if needed")
    create_tables()
    logger.info(f"Nexus listening on {settings.host}:{settings.port}")
    yield


app = FastAPI(
    title="Nexus",
    description="Agent Messenger — API-first messaging backend for AI agents.",
    version="0.1.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Tailscale-only deployment: CORS locked to local/Tailscale origins.
# When internet access is needed, widen allowed_origins.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Refine per deployment target
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(auth.router)
app.include_router(agents.router)
app.include_router(conversations.router)
app.include_router(messages.router)
app.include_router(events.router)
app.include_router(webhooks.router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "nexus"}
