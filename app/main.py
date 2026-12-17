import logging
import time

from fastapi import FastAPI, Request

from app.routes import router
from services.logs import configure_logging
from services.request_context import new_request_id, request_id
from services.tracing import configure_tracing

configure_logging()
configure_tracing()

logger = logging.getLogger("app")

app = FastAPI(title="Claim Processing Pipeline")


@app.middleware("http")
async def request_id_and_access_log(request: Request, call_next):
    """Give every request an ID (reusing a safe X-Request-ID), log it, and echo it back."""
    rid = new_request_id(request.headers.get("x-request-id"))
    token = request_id.set(rid)
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = rid
        return response
    finally:
        logger.info("request finished", extra={"method": request.method, "path": request.url.path,
                                               "status": status,
                                               "duration_ms": round((time.perf_counter() - start) * 1000)})
        request_id.reset(token)


app.include_router(router)
