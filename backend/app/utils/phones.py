import re

_SEPARATORS = re.compile(r"[ .\-()]")
_PHONE = re.compile(r"\+?\d{8,15}")


def compact_phone(value: str) -> str:
    """Retire espaces, points, tirets et parenthèses (tolérant, sert aussi à la recherche)."""
    return _SEPARATORS.sub("", value)


def normalize_phone(value: str) -> str:
    """Forme enregistrée en base. Lève ValueError si le format est invalide."""
    phone = compact_phone(value)
    if not _PHONE.fullmatch(phone):
        raise ValueError("Invalid phone number")
    return phone