from sqlalchemy.orm import Session

from app.core.database import engine
from app.services import location_service


def main() -> None:
    with Session(engine) as session:
        deleted = location_service.purge_expired_locations(session)
    print(f"{deleted} position(s) supprimée(s).")


if __name__ == "__main__":
    main()