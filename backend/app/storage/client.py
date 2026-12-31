"""Private file storage. Works with any S3-style service, such as Backblaze B2.

Files are never public: only the API holds the keys, and it checks who is asking first.
"""

import hashlib
import hmac
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import quote, urlsplit
from xml.etree.ElementTree import ParseError

import httpx
from defusedxml.ElementTree import fromstring  # type: ignore[import-untyped]

from app.core.errors import NotFoundError, UnavailableError
from app.core.settings import STORAGE_ADDRESS, Settings
from app.storage.cipher import CannotUnlock, lock, unlock

logger = logging.getLogger("app.storage")

_NO_STORAGE = "Files cannot be uploaded yet. Share a link instead."
_LOCKED = "This file cannot be opened right now. Please tell HR."
_TRY_LATER = "The file storage is not answering. Try again in a few minutes."


def _hmac(key: bytes, text: str) -> bytes:
    return hmac.new(key, text.encode(), hashlib.sha256).digest()


@dataclass
class Storage:
    http: httpx.Client
    settings: Settings

    @property
    def ready(self) -> bool:
        return self.settings.can_store_files

    @property
    def _secret(self) -> str | None:
        found = self.settings.document_key
        return found.get_secret_value() if found else None

    def save(self, key: str, content: bytes) -> None:
        if self._secret is not None:
            content = lock(content, self._secret, key)
        # Saving the same file under the same key twice is harmless, so one retry is safe.
        self._call("PUT", key, content, attempts=2)

    def read(self, key: str) -> bytes:
        content = self._call("GET", key, attempts=2)
        try:
            return unlock(content, self._secret, key)
        except CannotUnlock:
            logger.error("storage: a file does not open with this DOCUMENT_KEY")
            raise UnavailableError(_LOCKED) from None

    def delete(self, key: str) -> bool:
        """Says whether it worked. A file left behind can no longer be opened by anyone."""
        try:
            for version in self._versions(key):
                self._call("DELETE", key, query={"versionId": version} if version else {})
        except (UnavailableError, NotFoundError):
            return False
        return True

    def _versions(self, key: str) -> list[str]:
        """Every copy the service keeps. Some, like Backblaze, only hide a deleted file."""
        try:
            found = fromstring(self._call("GET", "", query={"prefix": key, "versions": ""}))
        except (UnavailableError, NotFoundError, ParseError):
            # The key may not list files. Then only the newest copy is deleted.
            return [""]
        kept = []
        for item in found:
            fields = {part.tag.rpartition("}")[2]: part.text or "" for part in item}
            if fields.get("Key") == key:
                kept.append(fields.get("VersionId", ""))
        return kept

    def _call(
        self,
        method: str,
        key: str,
        content: bytes = b"",
        *,
        attempts: int = 1,
        query: dict[str, str] | None = None,
    ) -> bytes:
        if not self.ready:
            raise UnavailableError(_NO_STORAGE)
        # Sorted and encoded in the one way that the signature also uses.
        asked = "&".join(f"{k}={quote(v, safe='')}" for k, v in sorted((query or {}).items()))
        address = self._address(key) + (f"?{asked}" if asked else "")
        for _ in range(attempts):
            # Log the kind of problem only, never the key or the address.
            try:
                response = self.http.request(
                    method,
                    address,
                    headers=self._sign(method, address, content),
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
        path = f"{self.settings.storage_endpoint}/{self.settings.storage_bucket}"
        return f"{path}/{key}" if key else path

    def _sign(self, method: str, target: str, content: bytes) -> dict[str, str]:
        """AWS Signature Version 4, which S3-style services check on every request."""
        settings = self.settings
        found = STORAGE_ADDRESS.match(settings.storage_endpoint)
        if settings.storage_secret_key is None or found is None:
            raise UnavailableError(_NO_STORAGE)
        address = urlsplit(target)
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
        request = "\n".join([method, address.path, address.query, lines, names, digest])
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
