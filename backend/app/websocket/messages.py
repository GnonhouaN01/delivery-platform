from app.schemas.location import FleetLocationRead, FleetLocationsRead
from app.schemas.realtime import MissionEventData
from app.schemas.notification import NotificationRead


def snapshot_message(data: FleetLocationsRead) -> dict:
    return {"type": "snapshot", "data": data.model_dump(mode="json")}


def location_message(data: FleetLocationRead) -> dict:
    return {"type": "location", "data": data.model_dump(mode="json")}


def mission_message(data: MissionEventData) -> dict:
    return {"type": "mission", "data": data.model_dump(mode="json")}

def notification_message(data: NotificationRead) -> dict:
    return {"type": "notification", "data": data.model_dump(mode="json")}