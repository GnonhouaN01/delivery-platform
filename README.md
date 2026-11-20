# Delivery & Fleet Management Platform

A centralized platform to plan, assign, track and control deliveries and fleet
usage, from the office as well as from the field.

## Overview

The platform is made of three components sharing a single versioned API (`/api/v1`):

- **Backend API**: FastAPI (Python), business rules, authentication, WebSockets
- **Web app**: React.js, for administrators and dispatchers
- **Mobile app**: React Native, for drivers on the road

## Key features

- Authentication and role-based access control (admin, dispatcher, driver)
- Driver and vehicle management with availability tracking
- Customer and address management
- Delivery lifecycle enforced server-side (pending → assigned → in progress → delivered / failed / cancelled)
- Driver and vehicle assignment with conflict prevention
- Proof of delivery (photo, signature, comment)
- GPS tracking with timestamps and accuracy, only during active missions
- Real-time fleet map via WebSocket
- Notifications (internal + Firebase Cloud Messaging push)
- Dashboard, reports and audit log

## Tech stack

| Layer      | Technologies                                  |
|------------|-----------------------------------------------|
| Backend    | FastAPI, Pydantic, SQLAlchemy, Alembic        |
| Database   | PostgreSQL, PostGIS                           |
| Web        | React.js, TypeScript                          |
| Mobile     | React Native, TypeScript                      |
| Tooling    | uv, pytest, Docker Compose                    |

## Project status

🚧 Under active development. The backend is built use case by use case
(vertical slices: model → migration → schemas → service → endpoint → tests).

## Roadmap

- [x] UC-00: Backend foundation (config, DB, migrations, first test)
- [ ] UC-01 → UC-08: Auth, RBAC, drivers, vehicles, customers, deliveries, assignment, mission execution
- [ ] UC-09 → UC-14: Proofs, GPS, real-time tracking, notifications, dashboard, audit log
- [ ] Web application (React)
- [ ] Mobile application (React Native)
