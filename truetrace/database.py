from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator

from .config import settings


SCHEMA = """
CREATE TABLE IF NOT EXISTS actors (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS actor_keys (
    id TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL REFERENCES actors(id) ON DELETE CASCADE,
    public_key TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    valid_until TEXT,
    revoked_at TEXT,
    revocation_reason TEXT,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    owner_actor_id TEXT NOT NULL REFERENCES actors(id),
    last_counter INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY,
    reference TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence_items (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    original_filename TEXT NOT NULL,
    public_label TEXT NOT NULL,
    sensitivity TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    media_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    chunk_size INTEGER NOT NULL,
    chunk_hashes_json TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    manifest_signature TEXT NOT NULL,
    manifest_key_id TEXT NOT NULL REFERENCES actor_keys(id),
    collector_id TEXT NOT NULL REFERENCES actors(id),
    wrapped_data_key TEXT NOT NULL,
    key_wrap_nonce TEXT NOT NULL,
    encryption_schema TEXT NOT NULL,
    source_note TEXT NOT NULL,
    collected_at TEXT NOT NULL,
    integrity_status TEXT NOT NULL DEFAULT 'unverified'
);

CREATE TABLE IF NOT EXISTS custody_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    evidence_id TEXT REFERENCES evidence_items(id) ON DELETE CASCADE,
    action TEXT NOT NULL,
    actor_id TEXT NOT NULL REFERENCES actors(id),
    key_id TEXT NOT NULL REFERENCES actor_keys(id),
    device_id TEXT NOT NULL REFERENCES devices(id),
    device_counter INTEGER NOT NULL,
    notes TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    previous_hash TEXT NOT NULL,
    event_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    signature TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS case_checkpoints (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    checkpoint_number INTEGER NOT NULL,
    last_event_seq INTEGER NOT NULL,
    last_event_hash TEXT NOT NULL,
    event_count INTEGER NOT NULL,
    signed_at TEXT NOT NULL,
    key_id TEXT NOT NULL REFERENCES actor_keys(id),
    payload_json TEXT NOT NULL,
    signature TEXT NOT NULL,
    UNIQUE(case_id, checkpoint_number)
);

CREATE TABLE IF NOT EXISTS sync_queue (
    id TEXT PRIMARY KEY,
    evidence_id TEXT NOT NULL UNIQUE REFERENCES evidence_items(id) ON DELETE CASCADE,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    device_id TEXT NOT NULL REFERENCES devices(id),
    queued_at TEXT NOT NULL,
    synced_at TEXT,
    status TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_evidence_case_id ON evidence_items(case_id);
CREATE INDEX IF NOT EXISTS idx_custody_case_seq ON custody_events(case_id, seq);
CREATE INDEX IF NOT EXISTS idx_custody_evidence_seq ON custody_events(evidence_id, seq);
CREATE UNIQUE INDEX IF NOT EXISTS idx_custody_device_counter ON custody_events(device_id, device_counter);
CREATE INDEX IF NOT EXISTS idx_actor_keys_actor_status ON actor_keys(actor_id, status);
CREATE INDEX IF NOT EXISTS idx_checkpoints_case_number ON case_checkpoints(case_id, checkpoint_number);
CREATE INDEX IF NOT EXISTS idx_sync_queue_status ON sync_queue(status, queued_at);
"""


def connect() -> sqlite3.Connection:
    settings.ensure_directories()
    connection = sqlite3.connect(settings.database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def initialize_database() -> None:
    with connect() as connection:
        connection.executescript(SCHEMA)
        connection.execute("PRAGMA optimize")


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    connection = connect()
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
