from contextvars import ContextVar, Token
from dataclasses import dataclass


@dataclass(frozen=True)
class RequestContext:
    request_id: str


_current: ContextVar[RequestContext | None] = ContextVar("request_context", default=None)


def get_request_context() -> RequestContext | None:
    return _current.get()


def set_request_context(context: RequestContext) -> Token:
    return _current.set(context)


def reset_request_context(token: Token) -> None:
    _current.reset(token)
