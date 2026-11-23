from enum import StrEnum


class DriverStatus(StrEnum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"


class DriverAvailability(StrEnum):
    AVAILABLE = "AVAILABLE"
    BUSY = "BUSY"
    UNAVAILABLE = "UNAVAILABLE"


class VehicleType(StrEnum):
    BICYCLE = "BICYCLE"
    MOTORCYCLE = "MOTORCYCLE"
    CAR = "CAR"
    VAN = "VAN"
    TRUCK = "TRUCK"
    OTHER = "OTHER"


class VehicleStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    ASSIGNED = "ASSIGNED"
    MAINTENANCE = "MAINTENANCE"
    UNAVAILABLE = "UNAVAILABLE"


class DeliveryStatus(StrEnum):
    EN_ATTENTE = "EN_ATTENTE"
    AFFECTEE = "AFFECTEE"
    EN_COURS = "EN_COURS"
    LIVREE = "LIVREE"
    ECHEC = "ECHEC"
    ANNULEE = "ANNULEE"


class ProofType(StrEnum):
    RECIPIENT_NAME = "RECIPIENT_NAME"
    SIGNATURE = "SIGNATURE"
    PHOTO = "PHOTO"


class NotificationType(StrEnum):
    # Pour le livreur
    MISSION_ASSIGNED = "MISSION_ASSIGNED"
    MISSION_UPDATED = "MISSION_UPDATED"
    MISSION_UNASSIGNED = "MISSION_UNASSIGNED"
    MISSION_CANCELLED = "MISSION_CANCELLED"
    # Pour le personnel
    MISSION_STARTED = "MISSION_STARTED"
    MISSION_COMPLETED = "MISSION_COMPLETED"
    MISSION_FAILED = "MISSION_FAILED"
    DELIVERY_CANCELLED = "DELIVERY_CANCELLED"
    DELIVERY_LATE = "DELIVERY_LATE"


# RG-06 : la preuve de livraison est la signature OU le nom du réceptionnaire.
COMPLETION_PROOF_TYPES = frozenset({ProofType.RECIPIENT_NAME, ProofType.SIGNATURE})