"""Private file storage. Works with any S3-style service, such as Backblaze B2.

Files are never public: only the API holds the keys, and it checks who is asking first.
"""

import hashlib
import hmac
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx

from app.core.errors import NotFoundError, UnavailableError
from app.core.settings import STORAGE_ADDRESS, Settings

logger = logging.getLogger("app.storage")

_NO_STORAGE = "Files cannot be uploaded yet. Share a link instead."
_TRY_LATER = "The file storage is not answering. Try again in a few minutes."


def _hmac(key: bytes, text: str) -> bytes:
    return hmac.new(key, text.encode(), hashlib.sha256).digest()


@dataclass
class Storage:
    http: httpx.Client
    settings: Settings

    @property
    def ready(self) -> bool:
        return self.settings.storage_secret_key is not None

    def save(self, key: str, content: bytes) -> None:
        # Saving the same file under the same key twice is harmless, so one retry is safe.
        self._call("PUT", key, content, attempts=2)

    def read(self, key: str) -> bytes:
        return self._call("GET", key, attempts=2)

    def delete(self, key: str) -> bool:
        """Says whether it worked. A file left behind can no longer be opened by anyone."""
        try:
            self._call("DELETE", key)
        except (UnavailableError, NotFoundError):
            return False
        return True

    def _call(self, method: str, key: str, content: bytes = b"", *, attempts: int = 1) -> bytes:
        if not self.ready:
            raise UnavailableError(_NO_STORAGE)
        for _ in range(attempts):
            # Log the kind of problem only, never the key or the address.
            try:
                response = self.http.request(
                    method,
                    self._address(key),
                    headers=self._sign(method, key, content),
                    content=content,
                )
            except httpx.HTTPError as exc:
                logger.warning("storage: %s", type(exc).__name__)
                continue
            if response.is_success:
                return response.content
            logger.warning("storage: answered %s", response.status_code)
            if response.status_code == 404 and method == "GET":
                raise NotFoundError("This file is no longer available.")
            if response.status_code < 500 and response.status_code != 429:
                break
        raise UnavailableError(_TRY_LATER)

    def _address(self, key: str) -> str:
        return f"{self.settings.storage_endpoint}/{self.settings.storage_bucket}/{key}"

    def _sign(self, method: str, key: str, content: bytes) -> dict[str, str]:
        """AWS Signature Version 4, which S3-style services check on every request."""
        settings = self.settings
        found = STORAGE_ADDRESS.match(settings.storage_endpoint)
        if settings.storage_secret_key is None or found is None:
            raise UnavailableError(_NO_STORAGE)
        address = urlsplit(self._address(key))
        region = found[1]
        moment = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        day = moment[:8]
        digest = hashlib.sha256(content).hexdigest()
        headers = {
            "host": address.netloc,
            "x-amz-content-sha256": digest,
            "x-amz-date": moment,
        }
        names = ";".join(headers)
        lines = "".join(f"{name}:{value}\n" for name, value in headers.items())
        request = "\n".join([method, address.path, "", lines, names, digest])
        scope = f"{day}/{region}/s3/aws4_request"
        hashed = hashlib.sha256(request.encode()).hexdigest()
        text = "\n".join(["AWS4-HMAC-SHA256", moment, scope, hashed])
        secret = f"AWS4{settings.storage_secret_key.get_secret_value()}".encode()
        for part in (day, region, "s3", "aws4_request"):
            secret = _hmac(secret, part)
        signature = _hmac(secret, text).hex()
        headers["authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={settings.storage_key_id}/{scope}, "
            f"SignedHeaders={names}, Signature={signature}"
        )
        return headers
