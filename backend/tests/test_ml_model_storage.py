"""Private object-store contracts; no remote requests or school-data writes."""
import json

import httpx
from pydantic import SecretStr
import pytest

from backend.config.settings import settings
from backend.ml import model_storage as storage


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setattr(settings, "SUPABASE_STORAGE_URL", "https://models.example.test")
    monkeypatch.setattr(settings, "SUPABASE_STORAGE_SERVICE_KEY", SecretStr("server-only-test-key"))
    monkeypatch.setattr(settings, "ML_MODEL_BUCKET", "ames-ml-models")
    original_client = httpx.Client

    def connect(handler):
        transport = httpx.MockTransport(handler)
        monkeypatch.setattr(storage.httpx, "Client", lambda **kwargs: original_client(transport=transport, **kwargs))

    return connect


def test_private_bucket_upload_download_delete_and_no_overwrite(provider):
    requests = []

    def handler(request):
        requests.append(request)
        assert request.headers["apikey"] == "server-only-test-key"
        assert request.headers["authorization"] == "Bearer server-only-test-key"
        if "/bucket/" in request.url.path:
            return httpx.Response(200, json={"public": False})
        if request.method == "POST":
            assert request.headers["x-upsert"] == "false"
            assert request.headers["content-type"] == "application/octet-stream"
            assert request.content == b"trusted-model"
        if request.method == "DELETE":
            assert json.loads(request.content) == {"prefixes": ["candidate.joblib"]}
        return httpx.Response(200, content=b"trusted-model")

    provider(handler)
    storage.upload_artifact("candidate.joblib", b"trusted-model")
    assert storage.download_artifact("candidate.joblib") == b"trusted-model"
    storage.delete_artifact("candidate.joblib")
    assert len(requests) == 6
    assert requests[3].url.path == "/storage/v1/object/authenticated/ames-ml-models/candidate.joblib"


@pytest.mark.parametrize("status,body", [(200, {"public": True}), (404, {}), (503, {})])
def test_public_missing_or_unavailable_bucket_fails_before_object_access(provider, status, body):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(status, json=body)

    provider(handler)
    with pytest.raises(storage.ModelStorageUnavailable):
        storage.upload_artifact("candidate.joblib", b"trusted-model")
    assert len(requests) == 1


@pytest.mark.parametrize("origin", ["http://models.example.test", "https://models.example.test/path",
                                    "https://user:secret@models.example.test", "https://models.example.test:invalid"])
def test_invalid_origins_are_rejected_without_requests(provider, monkeypatch, origin):
    monkeypatch.setattr(settings, "SUPABASE_STORAGE_URL", origin)
    provider(lambda request: pytest.fail("Unexpected provider request"))
    with pytest.raises(storage.ModelStorageUnavailable, match="not configured"):
        storage.check_bucket()


def test_oversized_download_is_bounded(provider, monkeypatch):
    monkeypatch.setattr(storage, "MAX_MODEL_BYTES", 8)
    provider(lambda request: httpx.Response(200, json={"public": False}) if "/bucket/" in request.url.path
             else httpx.Response(200, content=b"x" * 9))
    with pytest.raises(storage.ModelStorageUnavailable, match="exceeds"):
        storage.download_artifact("candidate.joblib")


def test_provider_errors_do_not_expose_secrets_or_response_body(provider):
    provider(lambda request: httpx.Response(200, json={"public": False}) if "/bucket/" in request.url.path
             else httpx.Response(500, text="private-provider-response"))
    with pytest.raises(storage.ModelStorageUnavailable) as error:
        storage.upload_artifact("candidate.joblib", b"trusted-model")
    assert "server-only-test-key" not in str(error.value)
    assert "private-provider-response" not in str(error.value)


@pytest.mark.parametrize("filename", ["../model.joblib", "/model.joblib", "model.joblib?x", "model.csv"])
def test_object_keys_cannot_escape_bucket(provider, filename):
    provider(lambda request: pytest.fail("Unexpected provider request"))
    with pytest.raises(ValueError, match="artifact path"):
        storage.upload_artifact(filename, b"trusted-model")
