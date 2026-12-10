"""Append-only JSONL feedback store (the retraining loop for Report spam / Not spam).

PRIVACY: by default only ids, labels and scores are stored. `subject`/`body` are written
only if the caller sends them; storing mail content needs user consent / privacy review
and a retention policy. Prefer storing message_id only and joining against your own
mail store at retraining time.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path


class FeedbackStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def append(self, record: dict) -> None:
        entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds")}
        entry.update({k: v for k, v in record.items() if v is not None})
        line = (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8")
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # O_APPEND + single write keeps lines intact across worker processes too.
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o640)
            try:
                os.write(fd, line)
            finally:
                os.close(fd)
