from sqlalchemy.orm import Session

from app.core.database import engine
from app.services import notification_service


def main() -> None:
    with Session(engine) as session:
        count = notification_service.detect_late_deliveries(session)
    print(f"{count} nouvelle(s) livraison(s) en retard signalée(s).")


if __name__ == "__main__":
    main()