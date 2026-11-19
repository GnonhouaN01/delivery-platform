from fastapi import APIRouter,HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import SessionDep


router = APIRouter(prefix="/health",tags=["health"])

@router.get("")
async def health():
    return {"status":"ok"}

@router.get("/db")
def health_db(session:SessionDep):
    try:
        session.execute(select(1)).scalar_one()
    except SQLAlchemyError:
        raise HTTPException(status_code=503,detail="Database unavailable")
    return {"status":"ok","database":"up"}