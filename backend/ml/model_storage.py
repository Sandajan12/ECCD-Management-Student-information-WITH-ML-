"""Backend-only access to immutable model files in a private Supabase bucket."""
import re
from contextlib import contextmanager
from urllib.parse import urlsplit

import httpx

from backend.config.settings import settings

MAX_MODEL_BYTES = 50 * 1024 * 1024


class ModelStorageUnavailable(OSError):
    """Safe diagnostic without provider responses or credentials."""


def validate_filename(filename: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.joblib", filename):
        raise ValueError("Invalid registered artifact path")


@contextmanager
def storage_client():
    origin = settings.SUPABASE_STORAGE_URL.rstrip("/")
    try:
        parsed = urlsplit(origin)
        port = parsed.port
    except ValueError:
        raise ModelStorageUnavailable("Private model storage is not configured.") from None
    secret = settings.SUPABASE_STORAGE_SERVICE_KEY
    if (parsed.scheme != "https" or not parsed.hostname or port not in (None, 443)
            or parsed.path or parsed.username or parsed.password or parsed.query or parsed.fragment
            or not secret or not secret.get_secret_value().strip()):
        raise ModelStorageUnavailable("Private model storage is not configured.")
    headers = {"apikey": secret.get_secret_value(),
               "Authorization": "Bearer " + secret.get_secret_value()}
    try:
        with httpx.Client(base_url=origin + "/storage/v1/", headers=headers,
                          timeout=60, follow_redirects=False) as client:
            response = client.get("bucket/" + settings.ML_MODEL_BUCKET)
            response.raise_for_status()
            bucket = response.json()
            if not isinstance(bucket, dict) or bucket.get("public") is not False:
                raise ModelStorageUnavailable("Model storage bucket must exist and be private.")
            yield client
    except (httpx.HTTPError, ValueError):
        raise ModelStorageUnavailable("Private model storage is unavailable; no model change was confirmed.") from None


def check_bucket() -> None:
    with storage_client():
        pass


def upload_artifact(filename: str, content: bytes) -> None:
    validate_filename(filename)
    if not content or len(content) > MAX_MODEL_BYTES:
        raise ModelStorageUnavailable("Trained model exceeds the 50 MiB storage limit or is empty.")
    with storage_client() as client:
        response = client.post(f"object/{settings.ML_MODEL_BUCKET}/{filename}", content=content,
                               headers={"Content-Type": "application/octet-stream", "x-upsert": "false"})
        response.raise_for_status()


def download_artifact(filename: str) -> bytes:
    validate_filename(filename)
    with (storage_client() as client,
          client.stream("GET", f"object/authenticated/{settings.ML_MODEL_BUCKET}/{filename}") as response):
        response.raise_for_status()
        chunks, size = [], 0
        for chunk in response.iter_bytes():
            size += len(chunk)
            if size > MAX_MODEL_BYTES:
                raise ModelStorageUnavailable("Stored model exceeds the 50 MiB limit.")
            chunks.append(chunk)
        return b"".join(chunks)


def delete_artifact(filename: str) -> None:
    validate_filename(filename)
    with storage_client() as client:
        response = client.request("DELETE", f"object/{settings.ML_MODEL_BUCKET}", json={"prefixes": [filename]})
        if response.status_code != 404:
            response.raise_for_status()


def training_csv_key(key: str) -> str:
    if not re.fullmatch(r"training-[a-f0-9]{32}\.csv", key):
        raise ValueError("Invalid private training CSV key")
    return f"object/{settings.ML_MODEL_BUCKET}/{key}"


def upload_training_csv(key: str, content: bytes) -> None:
    from backend.ml.dataset_encoder import MAX_CSV_BYTES

    path = training_csv_key(key)
    if not content or len(content) > MAX_CSV_BYTES:
        raise ValueError("CSV exceeds the 5 MiB limit or is empty.")
    with storage_client() as client:
        client.post(path, content=content, headers={"Content-Type": "text/csv", "x-upsert": "false"}).raise_for_status()


def download_training_csv(key: str) -> bytes:
    from backend.ml.dataset_encoder import MAX_CSV_BYTES

    path = training_csv_key(key).replace("object/", "object/authenticated/", 1)
    with storage_client() as client, client.stream("GET", path) as response:
        response.raise_for_status()
        chunks, size = [], 0
        for chunk in response.iter_bytes():
            size += len(chunk)
            if size > MAX_CSV_BYTES:
                raise ModelStorageUnavailable("Stored training CSV exceeds the 5 MiB limit.")
            chunks.append(chunk)
        return b"".join(chunks)


def delete_training_csv(key: str) -> None:
    training_csv_key(key)
    with storage_client() as client:
        response = client.request("DELETE", f"object/{settings.ML_MODEL_BUCKET}", json={"prefixes": [key]})
        if response.status_code != 404:
            response.raise_for_status()
