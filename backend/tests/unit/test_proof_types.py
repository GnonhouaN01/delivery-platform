from app.models.enums import COMPLETION_PROOF_TYPES, ProofType


def test_signature_or_recipient_name_proves_a_delivery():
    assert ProofType.RECIPIENT_NAME in COMPLETION_PROOF_TYPES
    assert ProofType.SIGNATURE in COMPLETION_PROOF_TYPES
    assert ProofType.PHOTO not in COMPLETION_PROOF_TYPES  # la photo seule ne suffit pas