# Demo pública: despliegue y cómo recrear Pura Vida en Neon

Frontend en Vercel, backend en Render y PostgreSQL en Neon, todo en planes gratis. Las
credenciales van en las variables de entorno de cada servicio, nunca en el repositorio.

## Qué hace la demo (`DEMO_MODE=true`)

- Solo se ven las bases de `DEMO_BASES`: Pura Vida (la que se abre) y RNAcentral. No se pueden
  agregar: Conexiones, «Conectar base» y «Conectar otra base» se ven apagados con un candado y
  solo abren un aviso, sin cargar la pantalla. El backend no usa el usuario de Conexiones, y las
  reglas de negocio no se guardan.
- Modo administrador sin clave, con un aviso visible. Lo aprobado se ejecuta en una transacción
  que siempre termina en `ROLLBACK`, con tiempo máximo (`DEMO_ADMIN_TIMEOUT_SECONDS`), espera por
  bloqueo (`DEMO_LOCK_TIMEOUT_SECONDS`) y corte si queda inactiva (`DEMO_IDLE_TIMEOUT_SECONDS`).
  `VACUUM` y lo que no se revierte quedan solo como propuesta. La auditoría lo registra como
  `revertida`. Lo único que avanza son las secuencias (un `INSERT` revertido gasta números).
- Tope de la IA: 10 preguntas por hora y 30 por día por visitante, y `DEMO_LLAMADAS_POR_DIA`
  llamadas al modelo para todo el sitio. Los contadores van en `agente_app.uso_ia` y se borran a
  los 2 días. De cada visitante se guarda un HMAC-SHA256 de su IP con la sal secreta
  `DEMO_IP_SALT`, nunca la IP: sin la sal, el hash no se puede revertir probando todas las IP.
  La demo no arranca sin esa sal. Si se cambia, los topes por visitante vuelven a cero. Revisá el límite gratuito actual del modelo en AI Studio y
  dejá el tope global por debajo.
- La IP del visitante: el backend ve la de Vercel, así que Next la reenvía junto con
  `DEMO_PROXY_SECRET`. Sin ese secreto (o si no coincide), todos cuentan como un mismo visitante.
- Las preguntas de ejemplo del inicio tienen su SQL guardado: se ejecutan sin llamar a la IA y no
  cuentan para el tope. Igual pasan por la validación de `security/` y quedan auditadas.
- RNAcentral es una base pública del EBI, de solo lectura, que no acepta conexiones cifradas:
  Render se conecta a ella sin cifrar. Sus credenciales son las que publica RNAcentral.

## 1. Crear las bases en Neon

1. Creá un proyecto con PostgreSQL 17 y, en la consola, una base `pura_vida`. Anotá el host
   (el directo, no el `-pooler`), el usuario dueño y su contraseña.
2. Armá un archivo `.env.neon` en la raíz (lo ignora git) con las mismas variables que `.env`,
   pero apuntando a Neon y con contraseñas nuevas:
   - `PGHOST=<host de Neon>`, `PGPORT=5432`, `PGSSLMODE=require`, `PGUSER=<dueño>`,
     `PGDATABASE=pura_vida`, `PGPASSWORD=<contraseña del dueño>` (sin `PGUSER`, psql entra
     como `root`)
   - `POSTGRES_USER=<dueño>`, `POSTGRES_DB=pura_vida`, `APP_DB=agente_app`,
     `POSTGRES_HOST_PORT=5432`
   - Los usuarios y contraseñas de lectura, auditoría, reglas, conexiones y administrador.
3. Corré los scripts del esquema con el cliente de PostgreSQL de Docker:

   ```powershell
   docker run --rm -it --env-file .env.neon -v "${PWD}/database/schema:/schema:ro" postgres:17 bash
   # adentro del contenedor:
   psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /schema/01_tablas.sql
   for f in /schema/0[2-9]_*.sh /schema/1[0-9]_*.sh; do echo "$f"; bash "$f" || break; done
   ```

   `03_base_app.sh` crea `agente_app` en el mismo proyecto: no hace falta crearla a mano. En Neon
   el dueño no es superusuario; `04_administrador.sh` ya lo contempla.

4. Apuntá los perfiles a Neon y agregá RNAcentral (en `agente_app`, como dueño):

   ```sql
   UPDATE perfiles SET host = '<host de Neon>', puerto = 5432, etiqueta = 'Distribuidora Pura Vida'
    WHERE nombre = 'postgresql';
   DELETE FROM perfiles WHERE nombre IN ('oracle', 'mysql', 'sqlserver');
   INSERT INTO perfiles (nombre, etiqueta, motor, host, puerto, base, esquema, usuario, clave_env,
                         modo, orden, sin_cifrar)
   VALUES ('rnacentral', 'RNAcentral', 'postgresql', 'hh-pgsql-public.ebi.ac.uk', 5432,
           'pfmegrnargs', 'rnacen', 'reader', 'RNACENTRAL_PASSWORD', 'consulta', 2, true);
   ```

## 2. Cargar los datos y las preguntas de ejemplo

Desde PowerShell, con las variables de Neon solo en esa sesión:

```powershell
$env:PGSSLMODE = "require"
$env:POSTGRES_HOST = "<host de Neon>"; $env:POSTGRES_PORT = "5432"
# Las tablas son del administrador (04_administrador.sh): la carga va con ese usuario
$env:POSTGRES_USER = "agente_admin"; $env:POSTGRES_PASSWORD = "<contraseña del administrador>"
cd backend
uv run python ../database/seed/generate.py           # cerca de 1 minuto

# El SQL de las preguntas de ejemplo (las nuevas gastan IA: una o dos llamadas por pregunta)
$env:POSTGRES_AUDIT_PASSWORD = "..."; $env:POSTGRES_RULES_PASSWORD = "..."
$env:POSTGRES_READONLY_PASSWORD = "..."; $env:RNACENTRAL_PASSWORD = "..."
$env:DEMO_MODE = "false"
uv run python -m app.preparar_demo postgresql --preguntas ../database/demo/pura_vida.txt
uv run python -m app.preparar_demo rnacentral --preguntas ../database/demo/rnacentral.txt
```

Las dos bases usan preguntas elegidas en `database/demo/`: las de RNAcentral lucen el esquema
grande (una de ellas, sobre pseudogenes, se responde con varias consultas) y ninguna devuelve un
resultado vacío. Cada consulta se valida y se ejecuta una vez antes de guardarla; si una parte
falla, esa pregunta queda sin SQL y en la demo usa la IA. Las que ya tienen SQL guardado solo se
vuelven a probar, sin IA (`--rehacer` las genera de nuevo). Si cambia el esquema, se vuelve a
correr. Para no gastar IA dos veces, también se puede correr en local y copiar las filas de
`preguntas_ejemplo` a Neon. Desde Git Bash, en la raíz (cambiá `postgresql` por `rnacentral` para la otra base):

```bash
docker compose exec -T postgres sh -c 'psql -U $POSTGRES_USER -d $APP_DB -At -c "SELECT format(\$\$UPDATE preguntas_ejemplo SET preguntas = %L, esquema = %L, consultas = %L WHERE base = %L;\$\$, preguntas, esquema, consultas, base) FROM preguntas_ejemplo WHERE base = \$\$postgresql\$\$"' > preguntas.sql
MSYS_NO_PATHCONV=1 docker run --rm -i --env-file .env.neon postgres:17 psql -v ON_ERROR_STOP=1 -d agente_app < preguntas.sql
rm preguntas.sql
```

Para empezar de cero: borrá las bases `pura_vida` y `agente_app` (y los usuarios) en la consola
de Neon y repetí desde el paso 1.

## 3. Backend en Render

El backend se construye con `backend/Dockerfile` (Python 3.12, uv fijado y las dependencias
exactas de `uv.lock`, sin root) y se describe en `render.yaml`: plan gratis, zona Ohio, despliegue
automático cuando cambia `backend/` en main y chequeo de salud en `/ping`.

Para probar la imagen en local: `cd backend && docker build -t mg-assistant-backend .` y
`docker run --rm -p 8010:8010 -e PORT=8010 --env-file <variables> mg-assistant-backend`. Dentro
del contenedor, `127.0.0.1` es el propio contenedor: las bases de Docker se ven en
`host.docker.internal`, y como no tienen SSL, la app solo se conecta si el perfil acepta
conexiones sin cifrar (Neon sí tiene SSL).

`/ping` responde sin tocar ninguna base. cron-job.org lo llama cada 10 minutos para que Render no
se duerma; si llamara a `/health`, despertaría a Neon cada vez y gastaría sus horas de cómputo
gratis, que alcanzan porque Neon apaga la base a los 5 minutos sin uso.

## 4. Variables de cada servicio

Render (backend): `DEMO_MODE=true`, `DEMO_BASES=postgresql,rnacentral`, `DEMO_PROXY_SECRET`,
`DEMO_IP_SALT` (distinta del secreto; generala con
`uv run python -c "import secrets; print(secrets.token_urlsafe(32))"`),
`ADMIN_ENABLED=true`, `PGSSLMODE=require`, `POSTGRES_HOST`, `POSTGRES_PORT`, `APP_DB`, los
usuarios y contraseñas de auditoría, reglas, lectura y administrador, `RNACENTRAL_PASSWORD`,
`LLM_PROVIDER`, `LLM_MODEL`, `GEMINI_API_KEY` y, si se quieren cambiar, los topes `DEMO_*`.
`ADMIN_KEY`, `CONNECTIONS_KEY` y el usuario de Conexiones no hacen falta en la demo.

Vercel (frontend): `API_URL` (la dirección de Render) y `DEMO_PROXY_SECRET`, el mismo que en
Render.

## 5. Versión privada (completa, solo para el dueño)

Un segundo despliegue con todo lo de la versión local (`DEMO_MODE=false`): administrador con
clave que ejecuta de verdad, Conexiones y reglas que se guardan. No comparte nada con la demo.
Direcciones: ver `.env.neon-privado`.

- Neon: proyecto aparte, `mg-assistant-privado` (PostgreSQL 18, AWS us-east-2), con su propia `pura_vida` y su
  `agente_app`. En el mismo proyecto chocarían los usuarios de la app, y el administrador cambiaría
  los datos de la demo. Se arma igual que en los pasos 1 y 2, con `.env.neon-privado` en lugar
  de `.env.neon` (git también lo ignora).
- Render: un Web Service creado a mano desde el panel (no desde `render.yaml`, que describe solo
  la demo), con Docker, `backend/Dockerfile`, contexto `backend`, plan gratis en Ohio y chequeo de
  salud en `/ping`. Sin cron: se duerme y el primer pedido tarda cerca de un minuto.
- Vercel: un proyecto aparte desde el mismo repositorio, con carpeta raíz `frontend`.
- El backend en Render es público: con `PRIVATE_PROXY_SECRET` solo le responde al servidor de
  Next, que manda el secreto en `X-Private-Proxy` (nunca el navegador). `/ping` queda libre.
- `NOINDEX=true` en Vercel: `robots.txt` bloquea todo y cada respuesta lleva
  `X-Robots-Tag: noindex, nofollow`. No hace privado el sitio: quien tenga la dirección entra.

Variables de Render: `DEMO_MODE=false` (sin ella, en Render arranca en demo), `ADMIN_ENABLED=true`,
`ADMIN_KEY` (16 caracteres o más), `PGSSLMODE=require`, `POSTGRES_HOST`, `POSTGRES_PORT`,
`APP_DB`, los usuarios y contraseñas de auditoría, reglas, lectura, administrador y conexiones,
`CONNECTIONS_KEY`, `RNACENTRAL_PASSWORD`, `LLM_PROVIDER`, `LLM_MODEL`, `GEMINI_API_KEY` y
`PRIVATE_PROXY_SECRET`.

Variables de Vercel: `API_URL` (la dirección del servicio privado de Render), `NOINDEX=true` y
`PRIVATE_PROXY_SECRET`, el mismo que en Render.
