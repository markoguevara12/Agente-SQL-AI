from fastapi import FastAPI

from app.api.status import router as status_router

app = FastAPI(title="Agente SQL con IA")
app.include_router(status_router)
