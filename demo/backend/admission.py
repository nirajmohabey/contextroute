"""Shared admission for the two public ASGI entry points."""
import hashlib
import os
import threading
import time

import httpx
from starlette.datastructures import Headers
from starlette.responses import JSONResponse


class Quota:
    def __init__(self):
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(2)
        self.minute = -1
        self.counts = {}
        self.total = 0

    def allow(self, client):
        # At most 120 client keys survive until the minute rolls over.
        with self.lock:
            minute = int(time.monotonic() // 60)
            if self.minute != minute:
                self.minute, self.total, self.counts = minute, 0, {}
            if self.total >= 120 or self.counts.get(client, 0) >= 30:
                return False
            self.total += 1
            self.counts[client] = self.counts.get(client, 0) + 1
            return True


quota = Quota()
RESERVE = """
local count = redis.call('INCR',KEYS[1])
if count == 1 then redis.call('EXPIRE',KEYS[1],60) end
if count > 30 then return 0 end
local total = redis.call('INCR',KEYS[2])
if total == 1 then redis.call('EXPIRE',KEYS[2],60) end
if total > 120 then return 0 end
return 1
"""


async def shared_allow(client):
    url = os.getenv("UPSTASH_REDIS_REST_URL", "")
    token = os.getenv("UPSTASH_REDIS_REST_TOKEN")
    if not (url or token or os.getenv("VERCEL")):
        return True  # Single-process local demo.
    if not url.startswith("https://") or not token:
        raise ValueError("Missing shared quota configuration")
    key = hashlib.sha256(client.encode()).hexdigest()
    async with httpx.AsyncClient(timeout=2.0) as session:
        response = await session.post(url, headers={"Authorization": f"Bearer {token}"},
                                      json=["EVAL", RESERVE, 2, "context:{search}:" + key, "context:{search}:all"])
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict) or result.get("result") not in (0, 1):
            raise ValueError("Unexpected quota response")
        return result["result"] == 1


class WorkLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        if os.getenv("VERCEL") == "1":
            client = Headers(scope=scope).get("x-vercel-forwarded-for", "unknown").split(",")[0].strip()
        else:
            client = (scope.get("client") or ("unknown",))[0]

        async def reject(code=429):
            reply = JSONResponse({"error": "Search is busy. Try again shortly."}, status_code=code,
                                 headers={"Retry-After": "60", "Cache-Control": "no-store"})
            await reply(scope, receive, send)

        if not quota.allow(client) or not quota.slots.acquire(blocking=False):
            return await reject()
        try:
            try:
                allowed = await shared_allow(client)
            except (ValueError, httpx.HTTPError):
                return await reject(503)
            if not allowed:
                return await reject()
            await self.app(scope, receive, send)
        finally:
            quota.slots.release()
