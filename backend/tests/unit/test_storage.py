import re
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.integrations import storage


def test_saved_files_get_unpredictable_names_inside_the_storage_dir():
    key = storage.save(b"data", "png")
    assert re.fullmatch(r"[0-9a-f]{32}\.png", key)

    path = storage.path_for(key)
    assert path.read_bytes() == b"data"
    assert path.parent == Path(get_settings().storage_dir) / "proofs"

    storage.delete(key)
    assert not path.exists()


@pytest.mark.parametrize(
    "key",
    [
        "../../etc/passwd",
        "..\\secret.png",
        "a.png",
        "0123456789abcdef0123456789abcdef.exe",
        "/abs/path.png",
        "",
    ],
)
def test_invalid_keys_are_rejected(key):
    with pytest.raises(ValueError):
        storage.path_for(key)