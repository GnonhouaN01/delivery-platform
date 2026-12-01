from fastapi import APIRouter

from app.api.v1.endpoints import (
    addresses,
    auth,
    customers,
    deliveries,
    drivers,
    health,
    users,
    vehicles,
    missions,
    fleet,
    locations,
    realtime,
    notifications,
    dashboard,
    reports,
    audit_logs
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(drivers.router)
api_router.include_router(vehicles.router)
api_router.include_router(customers.router)
api_router.include_router(addresses.router)
api_router.include_router(deliveries.router)
api_router.include_router(missions.router)
api_router.include_router(locations.router)
api_router.include_router(fleet.router)
api_router.include_router(realtime.router)
api_router.include_router(notifications.router)
api_router.include_router(dashboard.router)
api_router.include_router(reports.router)
api_router.include_router(audit_logs.router)