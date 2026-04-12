"""
FIFO-bounded in-memory session metadata (optional X-Session-ID on API requests).
Evicts oldest entries when capacity is exceeded; does not affect RAG outputs.
"""
from __future__ import annotations

import time
from collections import OrderedDict
from typing import Any, Dict, Optional


class BoundedSessionStore:
    """Simple FIFO eviction when more than max_sessions keys are stored."""

    def __init__(self, max_sessions: int = 100) -> None:
        self._max = max(1, int(max_sessions))
        self._sessions: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()

    def touch(self, session_id: str, extra: Optional[Dict[str, Any]] = None) -> None:
        """Record activity for a session id; evicts oldest if over capacity."""
        sid = (session_id or "").strip()
        if not sid:
            return
        now = time.time()
        if sid in self._sessions:
            self._sessions.move_to_end(sid)
        meta = {"last_seen": now}
        if extra:
            meta.update(extra)
        self._sessions[sid] = meta
        while len(self._sessions) > self._max:
            self._sessions.popitem(last=False)

    def get(self, session_id: str) -> Optional[Dict[str, Any]]:
        sid = (session_id or "").strip()
        if not sid:
            return None
        return self._sessions.get(sid)

    def __len__(self) -> int:
        return len(self._sessions)
