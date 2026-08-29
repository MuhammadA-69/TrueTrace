from __future__ import annotations

import base64
import hashlib
import os
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Iterator

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import settings
from .integrity import HashResult


MAGIC = b"TTRACE1\n"
LENGTH = struct.Struct(">I")


@dataclass(frozen=True)
class EncryptedStoreResult:
    hashes: HashResult
    wrapped_data_key: str
    key_wrap_nonce: str
    schema: str = "truetrace-chunked-aes256gcm/v1"


def _storage_master_key() -> bytes:
    settings.ensure_directories()
    path = settings.key_dir / "storage-master.key"
    if path.exists():
        key = path.read_bytes()
        if len(key) != 32:
            raise ValueError("Storage master key must be 32 bytes")
        return key
    key = AESGCM.generate_key(bit_length=256)
    path.write_bytes(key)
    return key


def encrypt_stream(
    stream: BinaryIO,
    destination: Path,
    evidence_id: str,
    chunk_size: int,
) -> EncryptedStoreResult:
    data_key = AESGCM.generate_key(bit_length=256)
    cipher = AESGCM(data_key)
    whole = hashlib.sha256()
    chunk_hashes: list[str] = []
    size = 0
    index = 0
    with destination.open("wb") as output:
        output.write(MAGIC)
        while block := stream.read(chunk_size):
            size += len(block)
            whole.update(block)
            chunk_hashes.append(hashlib.sha256(block).hexdigest())
            nonce = os.urandom(12)
            associated_data = f"{evidence_id}:{index}".encode("utf-8")
            ciphertext = cipher.encrypt(nonce, block, associated_data)
            output.write(LENGTH.pack(len(ciphertext)))
            output.write(nonce)
            output.write(ciphertext)
            index += 1

    wrap_nonce = os.urandom(12)
    wrapped_key = AESGCM(_storage_master_key()).encrypt(
        wrap_nonce, data_key, evidence_id.encode("utf-8")
    )
    return EncryptedStoreResult(
        hashes=HashResult(whole.hexdigest(), size, chunk_size, chunk_hashes),
        wrapped_data_key=base64.b64encode(wrapped_key).decode("ascii"),
        key_wrap_nonce=base64.b64encode(wrap_nonce).decode("ascii"),
    )


def _unwrap_data_key(evidence_id: str, wrapped_data_key: str, key_wrap_nonce: str) -> bytes:
    return AESGCM(_storage_master_key()).decrypt(
        base64.b64decode(key_wrap_nonce),
        base64.b64decode(wrapped_data_key),
        evidence_id.encode("utf-8"),
    )


def decrypted_chunks(
    source: Path,
    evidence_id: str,
    wrapped_data_key: str,
    key_wrap_nonce: str,
) -> Iterator[bytes]:
    data_key = _unwrap_data_key(evidence_id, wrapped_data_key, key_wrap_nonce)
    cipher = AESGCM(data_key)
    with source.open("rb") as stream:
        if stream.read(len(MAGIC)) != MAGIC:
            raise ValueError("Unsupported or damaged encrypted evidence container")
        index = 0
        while length_bytes := stream.read(LENGTH.size):
            if len(length_bytes) != LENGTH.size:
                raise ValueError("Truncated encrypted evidence record")
            ciphertext_length = LENGTH.unpack(length_bytes)[0]
            nonce = stream.read(12)
            ciphertext = stream.read(ciphertext_length)
            if len(nonce) != 12 or len(ciphertext) != ciphertext_length:
                raise ValueError("Truncated encrypted evidence record")
            yield cipher.decrypt(
                nonce,
                ciphertext,
                f"{evidence_id}:{index}".encode("utf-8"),
            )
            index += 1


def hash_encrypted_store(
    source: Path,
    evidence_id: str,
    wrapped_data_key: str,
    key_wrap_nonce: str,
    chunk_size: int,
) -> HashResult:
    whole = hashlib.sha256()
    chunk_hashes: list[str] = []
    size = 0
    for block in decrypted_chunks(source, evidence_id, wrapped_data_key, key_wrap_nonce):
        size += len(block)
        whole.update(block)
        chunk_hashes.append(hashlib.sha256(block).hexdigest())
    return HashResult(whole.hexdigest(), size, chunk_size, chunk_hashes)
