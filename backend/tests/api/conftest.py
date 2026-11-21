import pytest
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core import security
from app.services import auth_service

test_password_hash = PasswordHash(
    (Argon2Hasher(time_cost=1, memory_cost=1024, parallelism=1),)
)
test_dummy_hash = test_password_hash.hash("dummypassword")


@pytest.fixture(autouse=True)
def use_test_password_hash(monkeypatch):
    monkeypatch.setattr(security, "password_hash", test_password_hash)
    monkeypatch.setattr(auth_service, "DUMMY_HASH", test_dummy_hash)
