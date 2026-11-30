"""Sign-in helpers for VentureIQ.

This file deliberately does not import Streamlit, so the logic can be tested
on its own.

Why it exists
-------------
Google / GitHub / Discord sign-in uses the PKCE flow:

1. The app creates a secret "code verifier" and sends the provider a hash of it.
2. The visitor leaves the app, signs in, and is sent back with a one-time `code`.
3. The app must hand the original verifier back to Supabase to finish signing in.

When the visitor returns, Streamlit starts a brand-new session, so anything
kept in that visitor's session_state (or in a client object created during the
first page load) is gone. The pieces below keep the verifier safe for the
few minutes the round trip takes, without ever mixing up two visitors.
"""
from __future__ import annotations

import secrets
import threading
import time
from typing import Dict, Optional, Tuple

FLOW_TTL_SECONDS = 15 * 60   # how long a sign-in round trip may take
MAX_PENDING_FLOWS = 500      # safety cap so the store can never grow forever


class SessionStorage:
    """Tiny in-memory storage for ONE visitor's Supabase client.

    Supabase's auth client expects an object with get_item / set_item /
    remove_item. Giving every visitor their own copy means one person's login
    can never leak into another person's session.
    """

    def __init__(self) -> None:
        self._data: Dict[str, str] = {}

    def get_item(self, key: str) -> Optional[str]:
        return self._data.get(key)

    def set_item(self, key: str, value: str) -> None:
        self._data[key] = value

    def remove_item(self, key: str) -> None:
        self._data.pop(key, None)

    def find_code_verifier(self) -> Optional[str]:
        """Return the PKCE verifier the client most recently stored, if any."""
        for key, value in self._data.items():
            if key.endswith("-code-verifier"):
                return value
        return None


class PendingFlows:
    """Server-side memory of sign-in attempts that are in progress.

    Maps a random flow id -> (code verifier, time created). The flow id travels
    through the provider and back in the redirect URL (?flow=...); the verifier
    itself never leaves the server. Each entry can be used once and expires.
    """

    def __init__(self, ttl: int = FLOW_TTL_SECONDS, limit: int = MAX_PENDING_FLOWS) -> None:
        self._ttl = ttl
        self._limit = limit
        self._items: Dict[str, Tuple[str, float]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def new_flow_id() -> str:
        return secrets.token_urlsafe(16)

    def _purge(self, now: float) -> None:
        expired = [fid for fid, (_, created) in self._items.items() if now - created > self._ttl]
        for fid in expired:
            del self._items[fid]
        # If somehow still over the cap, drop the oldest entries first.
        while len(self._items) >= self._limit:
            oldest = min(self._items, key=lambda fid: self._items[fid][1])
            del self._items[oldest]

    def save(self, flow_id: str, verifier: str, now: Optional[float] = None) -> None:
        now = time.time() if now is None else now
        with self._lock:
            self._purge(now)
            self._items[flow_id] = (verifier, now)

    def take(self, flow_id: str, now: Optional[float] = None) -> Optional[str]:
        """Return the verifier for this flow and forget it (single use)."""
        now = time.time() if now is None else now
        with self._lock:
            entry = self._items.pop(flow_id, None)
        if entry is None:
            return None
        verifier, created = entry
        if now - created > self._ttl:
            return None
        return verifier

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)


def flow_redirect_url(app_url: str, flow_id: str) -> str:
    """Build the URL the visitor is sent back to, carrying only the flow id."""
    return f"{app_url.rstrip('/')}/?flow={flow_id}"
