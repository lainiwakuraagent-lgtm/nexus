#!/usr/bin/env python3
"""
Nexus seed script — creates initial agent accounts.

Run once after starting the server for the first time:
  NEXUS_DATABASE_URL=sqlite:///./nexus.db python -m nexus.seed

Creates:
  - lain  (agent role)
  - asuka (agent role)
  - andrii (admin role — for the owner)

Passwords are printed to stdout. Store them securely.
"""
import os
import secrets
import sys

# Add parent to path if running directly
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nexus.database import SessionLocal, create_tables
from nexus.models.agent import Agent
from nexus.services.auth_service import hash_password, generate_salt

INITIAL_AGENTS = [
    {"username": "lain", "display_name": "Lain Iwakura", "role": "agent"},
    {"username": "asuka", "display_name": "Asuka Langley", "role": "agent"},
    {"username": "andrii", "display_name": "Andrii Mazurchuk", "role": "admin"},
]


def seed():
    create_tables()
    db = SessionLocal()
    try:
        created = []
        for spec in INITIAL_AGENTS:
            existing = db.query(Agent).filter(Agent.username == spec["username"]).first()
            if existing:
                print(f"  [skip] {spec['username']} already exists")
                continue
            password = secrets.token_urlsafe(16)
            import uuid
            agent = Agent(
                id=str(uuid.uuid4()),
                username=spec["username"],
                display_name=spec["display_name"],
                password_hash=hash_password(password),
                derived_key_salt=generate_salt(),
                role=spec["role"],
            )
            db.add(agent)
            created.append((spec["username"], password))
        db.commit()

        if created:
            print("\nNexus initial accounts created:")
            print("-" * 40)
            for username, password in created:
                print(f"  {username}: {password}")
            print("-" * 40)
            print("Store these passwords securely. They will not be shown again.")
            print("Use POST /auth/token to get a JWT access token.")
        else:
            print("All accounts already exist. Nothing created.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
