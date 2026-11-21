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