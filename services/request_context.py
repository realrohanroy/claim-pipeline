"""The ID of the HTTP request being served, for log lines and traces.

Stored in a ContextVar: FastAPI runs sync endpoints in a worker thread with a
copy of the request's context, so code anywhere under a request sees its ID.
"""

import re
import uuid
from contextvars import ContextVar

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)

# A caller-supplied ID is reused only if it is short and plain, so it is safe to log.
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def new_request_id(supplied: str | None = None) -> str:
    if supplied and _SAFE_ID.match(supplied):
        return supplied
    return uuid.uuid4().hex
