from sqlalchemy.orm import Session

from app.core.database import engine
from app.services import notification_service


def main() -> None:
    with Session(engine) as session:
        deleted = notification_service.purge_expired(session)
    print(f"{deleted} notification(s) supprimée(s).")


if __name__ == "__main__":
    main()
