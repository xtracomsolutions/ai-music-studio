import os
import tempfile

import pytest
from moto import mock_aws

from app.core.config import get_settings
from app.services.storage import LocalStorage, S3Storage


@pytest.fixture
def payload() -> bytes:
    return bytes(range(256)) * 40  # 10 KB of known bytes


def _roundtrip(storage, payload: bytes) -> None:
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(payload)
    try:
        storage.put_file("users/u/projects/p/sources/s.wav", f.name, "audio/wav")
    finally:
        os.unlink(f.name)
    key = "users/u/projects/p/sources/s.wav"
    assert storage.exists(key)
    assert storage.size(key) == len(payload)
    assert b"".join(storage.iter_range(key, 0, len(payload) - 1)) == payload
    assert b"".join(storage.iter_range(key, 1000, 1099)) == payload[1000:1100]
    storage.delete(key)
    assert not storage.exists(key)


def test_local_storage(payload: bytes, tmp_path) -> None:
    storage = LocalStorage(str(tmp_path))
    _roundtrip(storage, payload)
    with pytest.raises(ValueError):
        storage.exists("../../etc/passwd")  # path traversal blocked


def test_s3_storage(payload: bytes, monkeypatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "s3_bucket", "test-bucket")
    monkeypatch.setattr(s, "s3_create_bucket", True)
    monkeypatch.setattr(s, "s3_endpoint_url", None)
    monkeypatch.setattr(s, "s3_access_key_id", "testing")
    monkeypatch.setattr(s, "s3_secret_access_key", "testing")
    with mock_aws():
        _roundtrip(S3Storage(), payload)
