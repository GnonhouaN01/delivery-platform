from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.integrations import storage
from app.repositories import proof_repository


def resolve_proof_file(session: Session, delivery_id: int, proof_id: int) -> tuple[Path, str]:
    """Retourne (chemin, type MIME) du fichier d'une preuve.

    La preuve doit appartenir à la livraison de l'URL : sans cette vérification,
    on pourrait lire n'importe quelle preuve en changeant seulement son identifiant.
    """
    proof = proof_repository.get_by_id(session, proof_id)
    if proof is None or proof.delivery_id != delivery_id or proof.file_key is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proof file not found")
    path = storage.path_for(proof.file_key)
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proof file not found")
    return path, proof.content_type