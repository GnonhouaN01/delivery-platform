import re

_SEPARATORS = re.compile(r"[ .\-]")
_PLATE = re.compile(r"[A-Z0-9]{3,15}")


def compact_plate(value: str) -> str:
    """Majuscules, sans espaces, points ni tirets (tolérant, sert aussi à la recherche)."""
    return _SEPARATORS.sub("", value).upper()


def normalize_plate(value: str) -> str:
    """Forme enregistrée en base. Lève ValueError si le format est invalide."""
    plate = compact_plate(value)
    if not _PLATE.fullmatch(plate):
        raise ValueError("Invalid registration number")
    return plate