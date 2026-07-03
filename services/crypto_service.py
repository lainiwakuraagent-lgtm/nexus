"""
Nexus Encryption Layer — Phase 3.

Threat model: server-side encryption at rest.
- Protects against database dumps: ciphertext without the server key is useless.
- Does NOT protect against a compromised server process (server decrypts to serve).
- True E2E (client-side key management) deferred — incompatible with API-first agent design.

Key hierarchy:
  server_master_key = PBKDF2(settings.secret_key, convo_id.encode(), iterations=100_000, SHA256)
  conv_key K = 32 random bytes, Fernet-encrypted with server_master_key → stored in conversations.conv_key_encrypted
  message ciphertext = Fernet(K).encrypt(plaintext.encode())
"""
import base64
import os

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from ..config import settings


def _derive_server_key(convo_id: str) -> bytes:
    """Derive a per-conversation server key from the master secret."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=convo_id.encode("utf-8"),
        iterations=100_000,
    )
    raw = kdf.derive(settings.secret_key.encode("utf-8"))
    return base64.urlsafe_b64encode(raw)


def generate_conv_key() -> bytes:
    """Generate a random 32-byte conversation key."""
    return Fernet.generate_key()


def encrypt_conv_key(conv_key: bytes, convo_id: str) -> str:
    """Encrypt the conversation key using a server-derived key. Returns base64 string."""
    server_key = _derive_server_key(convo_id)
    f = Fernet(server_key)
    return f.encrypt(conv_key).decode("utf-8")


def decrypt_conv_key(encrypted_key: str, convo_id: str) -> bytes:
    """Decrypt the conversation key. Returns raw key bytes."""
    server_key = _derive_server_key(convo_id)
    f = Fernet(server_key)
    return f.decrypt(encrypted_key.encode("utf-8"))


def encrypt_message(plaintext: str, conv_key: bytes) -> str:
    """Encrypt a message with the conversation key. Returns base64 ciphertext string."""
    f = Fernet(conv_key)
    return f.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_message(ciphertext: str, conv_key: bytes) -> str:
    """Decrypt a message with the conversation key. Returns plaintext string."""
    f = Fernet(conv_key)
    return f.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
