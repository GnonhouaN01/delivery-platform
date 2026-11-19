from collections.abc import Iterator
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.core.config import get_settings

engine = create_engine(
    get_settings().database_url,
    connect_args={"connect_timeout": 5},
)

def get_session()->Iterator[Session]:
    with Session(engine) as session:
        yield session