from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import ProofType


class DeliveryProof(Base):
    __tablename__ = "delivery_proofs"
    __table_args__ = (
        CheckConstraint(
            "type <> 'RECIPIENT_NAME' OR recipient_name IS NOT NULL",
            name="ck_delivery_proofs_name_required",
        ),
        CheckConstraint(
           "type NOT IN ('SIGNATURE', 'PHOTO') OR "
            "(file_key IS NOT NULL AND content_type IS NOT NULL AND size_bytes IS NOT NULL)",
            name="ck_delivery_proofs_file_required",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    delivery_id: Mapped[int] = mapped_column(ForeignKey("deliveries.id"), index=True)
    type: Mapped[ProofType] = mapped_column(Enum(ProofType, native_enum=False, length=20))
    # Donnée personnelle : visible du livreur concerné et du personnel, jamais journalisée.
    recipient_name: Mapped[str | None] = mapped_column(String(150))
    # Clé du fichier dans le stockage privé (jamais une URL).
    file_key: Mapped[str | None] = mapped_column(String(64))
    content_type: Mapped[str | None] = mapped_column(String(50))
    size_bytes: Mapped[int | None]
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @property
    def has_file(self) -> bool:
        return self.file_key is not None