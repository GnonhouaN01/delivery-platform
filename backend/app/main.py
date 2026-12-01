import asyncio
import uuid
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.rate_limit import limiter
from app.core.request_context import RequestContext, reset_request_context, set_request_context
from app.tasks.delays import run_delay_checks

settings = get_settings()
setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Avant le yield : démarrage. Après le yield : arrêt.
    task = None
    interval = get_settings().delay_check_interval_seconds
    if interval > 0:
        task = asyncio.create_task(run_delay_checks(interval))
    yield
    if task is not None:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.include_router(api_router, prefix="/api/v1")


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    """Associe chaque requête à un identifiant pour l'audit et les logs."""
    context = RequestContext(request_id=uuid.uuid4().hex)
    token = set_request_context(context)
    try:
        response = await call_next(request)
    finally:
        reset_request_context(token)
    response.headers["X-Request-ID"] = context.request_id
    return response
