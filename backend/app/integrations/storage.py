import re
import secrets
from pathlib import Path

from app.core.config import get_settings

# Clés générées par le serveur uniquement : 32 caractères hexadécimaux + extension.
_KEY_PATTERN = re.compile(r"[0-9a-f]{32}\.(png|jpg)")


def _root() -> Path:
    root = Path(get_settings().storage_dir) / "proofs"
    root.mkdir(parents=True, exist_ok=True)
    return root


def save(data: bytes, extension: str) -> str:
    """Enregistre le fichier sous un nom imprévisible et retourne sa clé."""
    key = f"{secrets.token_hex(16)}.{extension}"
    (_root() / key).write_bytes(data)
    return key


def path_for(key: str) -> Path:
    """Chemin d'un fichier. Refuse toute clé qui n'a pas la forme attendue."""
    if not _KEY_PATTERN.fullmatch(key):
        raise ValueError("Invalid storage key")
    return _root() / key


def delete(key: str) -> None:
    path_for(key).unlink(missing_ok=True)