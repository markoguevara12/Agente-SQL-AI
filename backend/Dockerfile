# Backend de la demo pública (Render). Desde backend/: docker build -t mg-assistant-backend .
FROM python:3.12-slim

# uv fijado: la misma versión que en local, y las dependencias exactas de uv.lock
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

# Sin root: el proceso no puede cambiar nada fuera de su carpeta. Se instala ya como ese
# usuario: un chown después copiaría toda la capa de dependencias y duplicaría la imagen
RUN useradd --create-home --uid 10001 app && install -d -o app -g app /srv/backend
WORKDIR /srv/backend
USER app

# Primero las dependencias, que cambian poco: la capa queda en caché entre despliegues
COPY --chown=app:app pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache

COPY --chown=app:app app ./app
COPY --chown=app:app descriptions ./descriptions

ENV PATH="/srv/backend/.venv/bin:$PATH"
# Render pone el puerto en $PORT. Sin .env: la configuración llega por variables de entorno.
# Sin --proxy-headers a propósito: quien llame directo a Render podría inventar su IP. La del
# visitante llega desde Next, con el secreto compartido.
EXPOSE 8000
CMD ["sh", "-c", "exec fastapi run app/main.py --host 0.0.0.0 --port ${PORT:-8000}"]
