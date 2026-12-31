"""Files are locked before they are stored, and leave no copy behind when deleted."""

import httpx
import pytest

from app.core.errors import UnavailableError
from app.storage.client import Storage

KEY, PDF = "documents/1/abc", b"%PDF-1.7 a private paper"
SECRET = "a" * 32
VERSIONS = (
    '<ListVersionsResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Name>b</Name>'
    "<Version><Key>documents/1/abc</Key><VersionId>v1</VersionId></Version>"
    "<Version><Key>documents/1/abcd</Key><VersionId>other</VersionId></Version>"
    "<DeleteMarker><Key>documents/1/abc</Key><VersionId>v2</VersionId></DeleteMarker>"
    "</ListVersionsResult>"
)


@pytest.fixture
def store(settings):
    kept, calls = {}, []

    def answer(request):
        calls.append(request)
        if request.method == "PUT":
            kept[request.url.path] = request.content
        if "versions" in request.url.params:
            return httpx.Response(200, text=VERSIONS)
        return httpx.Response(200, content=kept.get(request.url.path, b""))

    def make(secret):
        changes = {
            "storage_endpoint": "https://s3.test-1.example.com",
            "storage_bucket": "test-bucket",
            "storage_key_id": "key-id",
            "storage_secret_key": "storage-secret",
            "document_key": secret,
        }
        config = type(settings)(**(settings.model_dump() | changes))
        return Storage(httpx.Client(transport=httpx.MockTransport(answer)), config)

    return make, kept, calls


def test_the_storage_service_never_sees_the_file(store):
    make, kept, _ = store
    make(SECRET).save(KEY, PDF)
    (stored,) = kept.values()
    assert b"private" not in stored and b"PDF" not in stored
    assert make(SECRET).read(KEY) == PDF


@pytest.mark.parametrize("secret", [None, "b" * 32])
def test_without_the_right_key_nothing_opens(store, secret):
    make, _, _ = store
    make(SECRET).save(KEY, PDF)
    with pytest.raises(UnavailableError, match="cannot be opened"):
        make(secret).read(KEY)


def test_a_changed_or_swapped_file_does_not_open(store):
    make, kept, _ = store
    make(SECRET).save(KEY, PDF)
    (path, stored) = next(iter(kept.items()))
    kept[f"{path}2"] = stored
    with pytest.raises(UnavailableError):
        make(SECRET).read(f"{KEY}2")
    kept[path] = stored[:-1] + bytes([stored[-1] ^ 1])
    with pytest.raises(UnavailableError):
        make(SECRET).read(KEY)


def test_files_from_before_the_lock_still_open(store):
    make, _, _ = store
    make(None).save(KEY, PDF)
    assert make(SECRET).read(KEY) == PDF


def test_deleting_takes_every_copy_and_no_other_file(store):
    make, _, calls = store
    assert make(SECRET).delete(KEY)
    gone = [r.url.params["versionId"] for r in calls if r.method == "DELETE"]
    assert gone == ["v1", "v2"]


def test_a_short_key_stops_the_app(settings):
    with pytest.raises(ValueError, match="32"):
        type(settings)(**(settings.model_dump() | {"document_key": "short"}))
