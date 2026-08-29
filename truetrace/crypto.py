from __future__ import annotations

import base64
import json
import uuid

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .config import settings


def canonical_json(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def b64encode(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def b64decode(value: str) -> bytes:
    return base64.b64decode(value.encode("ascii"))


def create_actor_key(actor_id: str, key_id: str | None = None) -> tuple[str, Ed25519PrivateKey, str]:
    settings.ensure_directories()
    key_id = key_id or f"key-{uuid.uuid4()}"
    private_key = Ed25519PrivateKey.generate()
    key_path = settings.key_dir / f"{actor_id}--{key_id}.pem"
    key_path.write_bytes(
        private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return key_id, private_key, b64encode(public_bytes)


def load_actor_key(actor_id: str, key_id: str) -> Ed25519PrivateKey:
    key_path = settings.key_dir / f"{actor_id}--{key_id}.pem"
    private_key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    if not isinstance(private_key, Ed25519PrivateKey):
        raise TypeError(f"Unsupported key type for {actor_id}")
    return private_key


def sign_payload(actor_id: str, key_id: str, payload: dict) -> str:
    private_key = load_actor_key(actor_id, key_id)
    signature = private_key.sign(canonical_json(payload))
    return b64encode(signature)


def verify_signature(public_key_b64: str, payload: dict, signature_b64: str) -> bool:
    try:
        key = Ed25519PublicKey.from_public_bytes(b64decode(public_key_b64))
        key.verify(b64decode(signature_b64), canonical_json(payload))
        return True
    except (InvalidSignature, ValueError):
        return False
