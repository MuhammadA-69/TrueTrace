from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO


@dataclass(frozen=True)
class HashResult:
    sha256: str
    size_bytes: int
    chunk_size: int
    chunk_hashes: list[str]


def hash_stream(stream: BinaryIO, chunk_size: int) -> HashResult:
    whole = hashlib.sha256()
    chunks: list[str] = []
    size = 0
    while block := stream.read(chunk_size):
        size += len(block)
        whole.update(block)
        chunks.append(hashlib.sha256(block).hexdigest())
    return HashResult(
        sha256=whole.hexdigest(),
        size_bytes=size,
        chunk_size=chunk_size,
        chunk_hashes=chunks,
    )


def hash_file(path: Path, chunk_size: int) -> HashResult:
    with path.open("rb") as stream:
        return hash_stream(stream, chunk_size)


def compare_hashes(expected: HashResult, actual: HashResult) -> dict:
    changed_chunks = [
        index
        for index in range(max(len(expected.chunk_hashes), len(actual.chunk_hashes)))
        if index >= len(expected.chunk_hashes)
        or index >= len(actual.chunk_hashes)
        or expected.chunk_hashes[index] != actual.chunk_hashes[index]
    ]
    return {
        "unchanged": expected.sha256 == actual.sha256 and expected.size_bytes == actual.size_bytes,
        "expected_sha256": expected.sha256,
        "actual_sha256": actual.sha256,
        "expected_size": expected.size_bytes,
        "actual_size": actual.size_bytes,
        "changed_chunks": changed_chunks,
    }

