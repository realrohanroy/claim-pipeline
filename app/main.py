from fastapi import FastAPI

from app.routes import router
from services.logs import configure_logging

configure_logging()

app = FastAPI(title="Claim Processing Pipeline")

app.include_router(router)
