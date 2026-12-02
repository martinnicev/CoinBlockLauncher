"""Chunked SHA-256 hashing with progress callbacks and cancellation.

Runs in a worker thread (see ingest.py) so the UI never freezes, even for
multi-gigabyte disc images.
"""
from __future__ import annotations

import hashlib
import threading
import time
from pathlib import Path
from typing import Callable, Optional

CHUNK = 4 * 1024 * 1024  # 4 MiB

ProgressFn = Callable[[int, int], None]  # (bytes_done, bytes_total)


class HashCancelled(Exception):
    pass


def sha256_file(
    path: Path | str,
    progress: Optional[ProgressFn] = None,
    cancel: Optional[threading.Event] = None,
    min_interval: float = 0.1,
) -> str:
    path = Path(path)
    total = path.stat().st_size
    h = hashlib.sha256()
    done = 0
    last = 0.0
    with path.open("rb") as f:
        while True:
            if cancel is not None and cancel.is_set():
                raise HashCancelled(str(path))
            chunk = f.read(CHUNK)
            if not chunk:
                break
            h.update(chunk)
            done += len(chunk)
            now = time.monotonic()
            if progress and (now - last >= min_interval):
                last = now
                progress(done, total)
    if progress:
        progress(total, total)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
