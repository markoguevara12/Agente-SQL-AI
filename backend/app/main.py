from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.admin import publico as admin_status_router
from app.api.admin import router as admin_router
from app.api.ask import router as ask_router
from app.api.connections import lista as connections_list_router
from app.api.connections import router as connections_router
from app.api.examples import router as examples_router
from app.api.rules import router as rules_router
from app.api.schema import router as schema_router
from app.api.status import router as status_router

app = FastAPI(title="MG Assistant")


@app.exception_handler(RequestValidationError)
def pedido_invalido(_: Request, error: RequestValidationError) -> JSONResponse:
    """Como el de FastAPI, pero sin repetir lo enviado: podría incluir una contraseña."""
    return JSONResponse({"detail": [{"type": e["type"], "loc": e["loc"], "msg": e["msg"]}
                                    for e in error.errors()]}, status_code=422)


app.include_router(status_router)
app.include_router(ask_router)
app.include_router(schema_router)
app.include_router(examples_router)
app.include_router(rules_router)
app.include_router(admin_status_router)
app.include_router(admin_router)
app.include_router(connections_list_router)
app.include_router(connections_router)
