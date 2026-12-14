from fastapi import FastAPI

from app.api.admin import publico as admin_status_router
from app.api.admin import router as admin_router
from app.api.ask import router as ask_router
from app.api.examples import router as examples_router
from app.api.rules import router as rules_router
from app.api.schema import router as schema_router
from app.api.status import router as status_router

app = FastAPI(title="MG Assistant")
app.include_router(status_router)
app.include_router(ask_router)
app.include_router(schema_router)
app.include_router(examples_router)
app.include_router(rules_router)
app.include_router(admin_status_router)
app.include_router(admin_router)
