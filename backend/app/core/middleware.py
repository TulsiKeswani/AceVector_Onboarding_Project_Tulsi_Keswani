import json
import logging
import re
import time
import uuid
from contextvars import ContextVar

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("app.request")
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

MAX_BODY_BYTES = 64 * 1024
# Only for uploading a file. The route checks the exact size as it reads.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
UPLOAD_PATH = re.compile(
    r"/api/(manager/joiners/[0-9a-f-]{36}/files|me/tasks/[0-9a-f-]{36}/files"
    r"|tasks/[0-9a-f-]{36}/materials/file|(hr|manager)/templates/[a-z0-9_]{1,64}/files"
    r"|hr/company-documents(/[0-9a-f-]{36})?/file|hr/candidate-sheets/read)"
)
# A long list of people is more than other requests send.
MAX_LIST_BYTES = 512 * 1024
LIST_PATHS = {"/api/hr/candidate-sheets/check", "/api/hr/candidate-sheets/add"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Cache-Control": "no-store",
}


def error_body(code: str, message: str, details: list[dict[str, str]] | None = None) -> bytes:
    error = {"code": code, "message": message, "details": details or []}
    return json.dumps({"error": error, "request_id": request_id_var.get()}).encode()


class RequestGuard:
    """Request id, security headers, size limit, cross-site check and one log line."""

    def __init__(self, app: ASGIApp, allowed_origins: list[str]) -> None:
        self.app = app
        self.allowed_origins = set(allowed_origins)

    def _problem(self, method: str, path: str, headers: Headers) -> tuple[int, bytes] | None:
        if method in SAFE_METHODS:
            return None
        origin = headers.get("origin")
        if origin is not None and origin not in self.allowed_origins:
            return 403, error_body("FORBIDDEN", "Requests from this website are not allowed.")
        if "transfer-encoding" in headers:
            return 411, error_body("LENGTH_REQUIRED", "The request must state its size.")
        length = headers.get("content-length", "0")
        most = MAX_LIST_BYTES if path in LIST_PATHS else MAX_BODY_BYTES
        if UPLOAD_PATH.fullmatch(path):
            if not length.isdigit() or int(length) > MAX_UPLOAD_BYTES:
                return 413, error_body("TOO_LARGE", "Files can be up to 10 MB.")
        elif not length.isdigit() or int(length) > most:
            return 413, error_body("TOO_LARGE", "That is too much text to send at once.")
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid.uuid4().hex
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status = 500

        async def send_with_headers(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                for name, value in SECURITY_HEADERS.items():
                    headers[name] = value
            await send(message)

        try:
            problem = self._problem(scope["method"], scope["path"], Headers(scope=scope))
            if problem:
                code, body = problem
                content_type = [(b"content-type", b"application/json")]
                await send_with_headers(
                    {"type": "http.response.start", "status": code, "headers": content_type}
                )
                await send_with_headers({"type": "http.response.body", "body": body})
            else:
                await self.app(scope, receive, send_with_headers)
        finally:
            logger.info(
                "%s %s %s %dms id=%s",
                scope["method"],
                scope["path"],
                status,
                (time.perf_counter() - started) * 1000,
                request_id,
            )
            request_id_var.reset(token)
