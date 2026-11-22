from pydantic import BaseModel

from app.models.enums import DeliveryStatus


class WsTicketRead(BaseModel):
    ticket: str
    expires_in: int  # secondes


class MissionEventData(BaseModel):
    delivery_id: int
    reference: str
    status: DeliveryStatus
    driver_id: int