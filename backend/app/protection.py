import logging
import math
import os
from collections import deque
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from functools import lru_cache
from threading import Lock
from time import monotonic

from fastapi import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


def positive_env(name: str, default: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        raise ValueError(f"{name} must be a positive integer no greater than {maximum}") from None
    if not 1 <= value <= maximum:
        raise ValueError(f"{name} must be a positive integer no greater than {maximum}")
    return value


@dataclass(frozen=True)
class ProtectionLimits:
    body_bytes: int
    request_chars: int
    answer_chars: int
    answer_count: int
    choice_count: int
    ai_user_requests: int
    ai_global_calls: int
    ai_daily_calls: int
    ai_concurrency: int
    gemini_timeout_ms: int


@lru_cache(maxsize=1)
def limits() -> ProtectionLimits:
    return ProtectionLimits(
        body_bytes=positive_env("BRIEFREADY_PROJECT_BODY_BYTES", 262144, 2097152),
        request_chars=positive_env("BRIEFREADY_REQUEST_CHARS", 20000, 20000),
        answer_chars=positive_env("BRIEFREADY_ANSWER_CHARS", 4000, 20000),
        answer_count=positive_env("BRIEFREADY_ANSWER_COUNT", 100, 500),
        choice_count=positive_env("BRIEFREADY_CHOICE_COUNT", 32, 100),
        ai_user_requests=positive_env("BRIEFREADY_AI_USER_PER_MINUTE", 12, 1000),
        ai_global_calls=positive_env("BRIEFREADY_AI_CALLS_PER_MINUTE", 40, 10000),
        ai_daily_calls=positive_env("BRIEFREADY_AI_CALLS_PER_DAY", 400, 1000000),
        ai_concurrency=positive_env("BRIEFREADY_AI_CONCURRENCY", 3, 100),
        gemini_timeout_ms=positive_env("BRIEFREADY_GEMINI_TIMEOUT_MS", 30000, 180000),
    )


# Reserve the maximum SDK calls per workflow, including explicit retries.
AI_CALLS = {"analysis": 4, "reanalysis": 2, "blueprint": 1}


class RequestBudget:
    def __init__(self, duration: int):
        self.duration = duration
        self.events: deque[tuple[float, int]] = deque()
        self.used = 0

    def prune(self, now: float) -> None:
        while self.events and self.events[0][0] <= now - self.duration:
            _, cost = self.events.popleft()
            self.used -= cost

    def wait(self, now: float, cap: int, cost: int) -> int:
        if cost > cap:
            return self.duration
        excess = self.used + cost - cap
        if excess <= 0:
            return 0
        for timestamp, used in self.events:
            excess -= used
            if excess <= 0:
                return max(1, math.ceil(timestamp + self.duration - now))
        return self.duration

    def add(self, now: float, cost: int) -> None:
        self.events.append((now, cost))
        self.used += cost


def rate_limited(wait: int) -> HTTPException:
    return HTTPException(
        status_code=429,
        detail={"code": "rate_limited", "message": "AI is temporarily busy or your usage limit was reached."},
        headers={"Retry-After": str(wait), "Cache-Control": "no-store"},
    )


class AiProtection:
    """Atomic in-process admission. Replace the coordinator as a unit for shared deployments."""

    def __init__(self, policy: ProtectionLimits):
        self.policy = policy
        self.lock = Lock()
        self.projects: set[str] = set()
        self.users: dict[str, RequestBudget] = {}
        self.minute = RequestBudget(60)
        self.day = RequestBudget(86400)

    @contextmanager
    def admit(self, owner: str, project: str, operation: str):
        cost = AI_CALLS[operation]
        # Reserve one additional backup attempt per primary call.
        if os.getenv("GROQ_API_KEY", "").strip() and os.getenv("GROQ_MODEL", "").strip():
            cost *= 2

        with self.lock:
            if project in self.projects:
                raise HTTPException(
                    status_code=409,
                    detail={"code": "ai_in_progress", "message": "AI is already working on this project."},
                )
            now = monotonic()
            self.minute.prune(now)
            self.day.prune(now)
            for key, budget in list(self.users.items()):
                budget.prune(now)
                if not budget.used:
                    del self.users[key]
            user = self.users.get(owner) or RequestBudget(60)
            wait = max(
                user.wait(now, self.policy.ai_user_requests, 1),
                self.minute.wait(now, self.policy.ai_global_calls, cost),
                self.day.wait(now, self.policy.ai_daily_calls, cost),
                1 if len(self.projects) >= self.policy.ai_concurrency else 0,
            )
            if wait:
                raise rate_limited(wait)
            user.add(now, 1)
            self.users[owner] = user
            self.minute.add(now, cost)
            self.day.add(now, cost)
            self.projects.add(project)
        try:
            yield
        finally:
            with self.lock:
                self.projects.remove(project)


@lru_cache(maxsize=1)
def ai_protection() -> AiProtection:
    return AiProtection(limits())


def ai_admission():
    # Hold the admission through result persistence, including failure cleanup.
    with ExitStack() as stack:
        yield lambda owner, project, operation: stack.enter_context(ai_protection().admit(owner, project, operation))


class ProjectBodyLimit:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        if (scope["type"] != "http" or scope.get("method") not in {"POST", "PATCH"}
                or not (path == "/api/projects" or path.startswith("/api/projects/"))):
            await self.app(scope, receive, send)
            return

        maximum = limits().body_bytes
        headers = dict(scope["headers"])
        length = headers.get(b"content-length", b"")
        too_large = length.isdigit() and (len(length) > 10 or int(length) > maximum)
        chunks = bytearray()
        while not too_large:
            event = await receive()
            if event["type"] == "http.disconnect":
                return
            chunk = event.get("body", b"")
            too_large = len(chunks) + len(chunk) > maximum
            if too_large:
                break
            chunks.extend(chunk)
            if not event.get("more_body"):
                break
        if too_large:
            response = JSONResponse(
                {"detail": {"code": "request_too_large", "message": "This request exceeds the size limit."}},
                status_code=413, headers={"Cache-Control": "no-store"},
            )
            await response(scope, receive, send)
            return

        replayed = False

        async def replay():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": bytes(chunks), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


class SafeAccessLog(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Uvicorn's access arguments include the raw request target and client address.
        if not isinstance(record.args, tuple) or len(record.args) != 5:
            return False
        _, method, _, protocol, status = record.args
        if method not in {"GET", "HEAD", "POST", "PATCH", "OPTIONS", "PUT", "DELETE"} or not isinstance(status, int):
            return False
        version = protocol if protocol in {"1.0", "1.1", "2", "3"} else "-"
        record.msg = '%s - "%s %s HTTP/%s" %d'
        record.args = ("-", method, "[redacted]", version, status)
        return True


safe_access_log = SafeAccessLog()
