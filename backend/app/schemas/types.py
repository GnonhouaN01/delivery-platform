from typing import Annotated

from pydantic import AfterValidator, Field, StringConstraints

from app.utils.phones import normalize_phone

# Format international souple (8 à 15 chiffres, "+" optionnel) : le pays
# d'exploitation n'est pas encore confirmé (annexe B du cahier des charges).
Phone = Annotated[str, Field(max_length=30), AfterValidator(normalize_phone)]
SearchText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]