# Plan: Agente SQL con IA

## Resumen

En pantalla se llama **MG Assistant**.

Un agente que recibe preguntas en lenguaje natural, genera el SQL, lo ejecuta y devuelve el resultado con tabla y gráfico. Funciona sobre cualquier base de datos con solo cambiar la conexión.

Problema que resuelve: la gente de negocio depende de alguien técnico para cada consulta, y los DBA pierden tiempo escribiendo SQL repetitivo o revisando consultas lentas.

Es el proyecto principal de IA del portafolio: junta IA aplicada, bases de datos (incluido Oracle) y seguridad con aprobación humana.

## Funciones

El agente tiene dos modos con permisos distintos.

| Función | Modo consulta | Modo administrador |
| --- | --- | --- |
| Usuario de base de datos | Solo lectura | Con privilegios (DBA) |
| Tipo de SQL | Solo SELECT | SELECT, DDL, DML y mantenimiento |
| Ejecución | Automática | Solo después de confirmar |
| Explicación del SQL | Sí | Sí, con el impacto esperado |
| Gráfico del resultado | Sí | Opcional |
| Registro (auditoría) | Sí | Sí, obligatorio |
| Disponible por MCP | Sí, en los perfiles habilitados | No |
| Visible en el portafolio | Sí | No, o solo como demo grabada |

Otras funciones en ambos modos:

- Historial de preguntas con el SQL generado.
- Ver y editar el SQL antes de correrlo.
- Explicación de planes de ejecución y sugerencias de índices para consultas lentas.
- Exportar el resultado a CSV.

## Arquitectura (flujo)

```
Pregunta → Esquema + descripciones YAML → IA genera SQL (Gemini vía LiteLLM) → Validación (sqlglot + permisos)
   ├── modo consulta → ejecuta con usuario de solo lectura
   └── modo admin    → aprobación humana (ve el SQL y confirma) → ejecuta
Ejecución (límite de tiempo y filas) → Resultado (tabla + gráfico) → Auditoría
```

Toda pregunta pasa por la validación. En modo consulta se ejecuta directo; en modo administrador espera la aprobación antes de tocar la base.

## Stack

| Capa | Herramienta | Para qué |
| --- | --- | --- |
| Frontend | React con Next.js | Chat, tabla de resultados y panel de aprobación |
| Gráficos | Recharts | Barras, líneas o pastel según el resultado |
| Diagrama de la base | React Flow + ELK | Explorador visual de tablas y relaciones |
| Backend | Python con FastAPI | API del agente, validación y ejecución |
| Conexión a bases | SQLAlchemy | Un solo código para PostgreSQL, Oracle, MySQL y SQL Server |
| Validación de SQL | sqlglot | Analizar el SQL generado y bloquear lo no permitido |
| IA | Gemini (capa gratuita) vía LiteLLM | Generar SQL a partir de la pregunta y el esquema. El proveedor se cambia desde el .env: Ollama en local, Groq o Claude |
| Base principal | PostgreSQL (Docker) | Base de prueba generada por Claude Code |
| Bases secundarias | Oracle Database Free, MySQL y SQL Server (Docker) | Probar el soporte para los cuatro motores básicos |
| Servidor MCP | SDK oficial de MCP para Python | Exponer el agente a otros asistentes de IA |
| Despliegue | Vercel (frontend), Render (backend) y Neon (PostgreSQL) | Link público para el portafolio, sin costo y sin tarjeta |

## Seguridad y control

Regla base: la IA propone y una persona aprueba. Nada con riesgo se ejecuta sin confirmación.

- Usuario de base separado por modo. El modo consulta usa un usuario con permisos solo de lectura; aunque la IA genere un DELETE, la base lo rechaza.
- Validación antes de ejecutar: sqlglot bloquea DROP, TRUNCATE, GRANT y múltiples sentencias en modo consulta.
- Límites: tiempo máximo por consulta y tope de filas devueltas.
- Confirmación en modo administrador: se muestra el SQL, una explicación en español de qué hará y las tablas afectadas. Las operaciones destructivas piden escribir una confirmación.
- Registro de auditoría: quién preguntó, qué SQL se generó, si se aprobó y el resultado. Se guarda en la base propia de la app (`agente_app`), nunca en una base conectada.
- Base propia `agente_app` (en el mismo PostgreSQL, separada de `pura_vida`): guarda auditoría, reglas de negocio y perfiles de conexión. Las bases conectadas solo se leen.
- Credenciales fuera del código (variables de entorno). Las contraseñas de las bases agregadas desde la pantalla Conexiones se guardan cifradas en `agente_app`, con la llave en `.env`. Al modelo solo se le envía el esquema y la pregunta, nunca datos sensibles.
- Protección contra prompt injection: el texto de las celdas nunca se trata como instrucciones.

## Soporte multi-base y servidor MCP

- Lectura automática del esquema desde el catálogo (information_schema en PostgreSQL, ALL_TAB_COLUMNS en Oracle).
- Dialecto por motor: el prompt indica el motor para generar SQL correcto (FETCH FIRST en Oracle, LIMIT en PostgreSQL y MySQL, TOP en SQL Server).
- Archivo YAML de descripciones por base para explicar tablas o columnas con nombres poco claros.
- Perfiles de conexión: nombre, cadena de conexión, modo permitido y archivo de descripciones.
- Pantalla Conexiones, siempre en el menú: probar, agregar, editar, desactivar y habilitar para MCP. Decisiones:
  - La prueba lee los permisos del usuario del catálogo, sin intentar escribir, y el servidor decide con eso el modo.
  - Usuario de solo lectura: la base se usa en modo consulta y no pide clave. Habilitar MCP sí la pide; si la conexión pasa a apuntar a otra base, MCP se apaga.
  - Usuario que puede escribir: solo para el modo administrador (`perfiles.solo_administrador`), con la clave. No existe para el modo consulta, las reglas ni MCP, y sin la clave tampoco aparece en la lista.
  - La escritura es solo en PostgreSQL por ahora: en Oracle y MySQL un CREATE, ALTER o DROP no se puede deshacer, y en SQL Server falta calcular el impacto. Tampoco se aceptan superusuarios.
  - Se desactivan en lugar de borrarse, para conservar sus reglas.
  - Fuera de esta máquina se exige conexión cifrada en PostgreSQL, MySQL y SQL Server. En Oracle la pantalla avisa que va sin cifrar.
- Servidor MCP con herramientas: listar bases, ver esquema, generar SQL y ejecutar consulta, con la misma validación, usuario de solo lectura y auditoría que la web. Decisiones:
  - Cada perfil de conexión se habilita para MCP explícitamente, apagado por defecto. Al inicio, solo las cuatro bases de prueba. Habilitarlo autoriza a que los resultados lleguen al asistente conectado.
  - El modo administrador queda fuera de MCP.
  - Tope de 200 filas por consulta, o el del perfil si es menor.
  - La auditoría registra el origen de cada ejecución: `mcp` o `web`.
  - Las herramientas se declaran de solo lectura.

## Explorador visual de la base

Al conectarse a una base, el agente arma un diagrama de tablas y relaciones para que alguien que nunca la ha visto entienda qué hay y cómo se conecta.

- Relaciones: se leen las llaves foráneas del catálogo (information_schema en PostgreSQL, ALL_CONSTRAINTS en Oracle).
- Diagrama interactivo: React Flow muestra cada tabla como tarjeta con sus columnas, con acomodo automático (ELK o Dagre), zoom, arrastre y búsqueda.
- Explicación con IA: al hacer clic en una tabla, el agente explica para qué sirve y propone preguntas de ejemplo que se ejecutan con un clic.
- Relaciones sugeridas: si la base no tiene llaves foráneas declaradas, el agente las deduce por nombres de columnas y las muestra con línea punteada.
- Bases grandes: por defecto se muestra la tabla elegida y sus vecinas directas; el diagrama completo queda como opción.

## Reglas de negocio (opcional)

Datos que la base no dice y que el usuario le enseña al agente, por cada base conectada. Ejemplo: "para deck, próximo a agotarse es menos de 20 unidades".

- Se guardan en la base propia de la app (`agente_app`), nunca en la base conectada (que es de solo lectura).
- Grupos definidos por el usuario: un nombre (por ejemplo "Deck") con una lista de códigos de producto o un patrón (por ejemplo, todos los códigos que empiezan con un prefijo), para que los productos nuevos entren solos.
- Cada regla tiene: base conectada, a qué aplica (grupo o código específico), tipo (por ejemplo, stock mínimo, cliente inactivo, venta grande) y valor. La regla de un código tiene prioridad sobre la de su grupo.
- El agente carga las reglas de la base antes de generar el SQL y las incluye en el prompt junto con el esquema.
- Se crean desde el chat ("para deck, avisame cuando queden menos de 20"): el agente muestra cómo la va a guardar y el usuario confirma. También hay una pantalla para ver, editar y borrar reglas.
- Son totalmente opcionales: sin reglas, el agente usa el mínimo de la base si existe, o calcula los días de inventario con las ventas.

## Base de datos de prueba: Distribuidora Pura Vida

Base diseñada y generada desde cero con un script. Empresa ficticia que vende productos a comercios en las siete provincias de Costa Rica. Unos dos años de datos con patrones realistas (temporadas altas, clientes frecuentes, productos estrella, inventario que se agota) y unas 500 000 filas en ventas para que las consultas lentas y las sugerencias de índices tengan sentido.

| Tabla | Contenido |
| --- | --- |
| provincias | Las 7 provincias y su región |
| sucursales | Nombre, provincia, fecha de apertura |
| empleados | Nombre, puesto, sucursal, jefe, salario, fecha de ingreso |
| clientes | Comercio, tipo, provincia, fecha de registro |
| categorias | Abarrotes, bebidas, limpieza, cuidado personal, otros |
| proveedores | Nombre, país, tiempo de entrega |
| productos | Nombre, categoría, proveedor, precio, costo |
| inventario | Producto, sucursal, existencias, mínimo |
| ventas | Cliente, empleado, sucursal, fecha, estado, total |
| detalle_venta | Venta, producto, cantidad, precio unitario, descuento |
| pagos | Venta, método (efectivo, tarjeta, SINPE, crédito), monto, fecha |

Preguntas de ejemplo para la demo:

- ¿Cuánto se vendió por mes en los últimos dos años?
- ¿Cuáles son los 10 productos con más margen en Guanacaste?
- ¿Qué vendedor tiene el ticket promedio más alto por sucursal?
- ¿Qué productos están por debajo del inventario mínimo?
- ¿Qué clientes no compran desde hace más de 90 días?
- ¿Qué porcentaje de pagos se hace por SINPE en cada provincia?

## Etapas

Cada etapa termina con algo que funciona. Total estimado: unas tres o cuatro semanas en ratos libres.

1. **Base y datos (1–2 días):** proyecto FastAPI + Next.js, PostgreSQL en Docker, diseño y generación de la base de prueba.
   Entregable: la base llena y una API que responde.
2. **Agente básico (2–3 días):** lectura del esquema, prompt al modelo, generación de SQL y ejecución en modo consulta.
   Entregable: preguntar y recibir una tabla.
3. **Seguridad (1–2 días):** usuario de solo lectura, validación con sqlglot, límites y registro de auditoría.
   Entregable: el agente rechaza todo lo que no sea lectura.
4. **Interfaz (2–3 días):** chat, editor del SQL, gráficos con Recharts, historial y exportar a CSV.
   Entregable: demo presentable.
5. **Explorador visual (2–3 días):** diagrama de tablas y relaciones con React Flow, explicación de cada tabla con IA, preguntas sugeridas y relaciones deducidas.
   Entregable: un usuario nuevo entiende la base sin escribir SQL.
6. **Modo administrador (2 días):** panel de aprobación con explicación e impacto, y análisis de planes de ejecución.
   Entregable: proponer, aprobar y ejecutar con registro.
7. **Multi-base y reglas de negocio (4–5 días), en dos partes:**
   - **7a, multi-base:** base propia `agente_app` (se mueve ahí la auditoría desde `pura_vida`), perfiles de conexión, Oracle Database Free (imagen `gvenzl/oracle-free` slim), MySQL y SQL Server en Docker, dialectos y descripciones en YAML. Se levanta y prueba un motor a la vez por memoria.
     Entregable: la misma pregunta funciona en PostgreSQL, Oracle, MySQL y SQL Server (pruebas por turnos).
   - **7b, reglas de negocio:** grupos de códigos, reglas por base guardadas en `agente_app`, creación desde el chat con confirmación y pantalla para editarlas.
     Entregable: una regla creada desde el chat cambia la respuesta de "¿qué está por agotarse?".
8. **Servidor MCP (1–2 días):** herramientas del agente expuestas por MCP, solo en modo consulta y para los perfiles habilitados, y prueba desde Claude.
   Entregable: Claude consulta la base a través del agente.
9. **Despliegue y portafolio (2–3 días):** frontend en Vercel; backend en Render (plan gratis, con Docker o Python); PostgreSQL en Neon (base de prueba `pura_vida` y base propia `agente_app`); despliegue automático desde GitHub; un ping periódico (cron-job.org) para que Render no se duerma; README con capturas, video corto mostrando los cuatro motores y sección tipo Storybook en el portafolio 3D.
   Entregable: link público listo para reclutadores.
   **Despliegue terminado:** la demo está en https://agente-sql-ai.vercel.app (backend en https://mg-assistant-backend.onrender.com), con Pura Vida y RNAcentral, tope de la IA y administrador que revierte. Quedan para otra sesión el README con capturas, el video de los cuatro motores y la sección del portafolio.

## Hosting gratuito

| Pieza | Dónde | Notas |
| --- | --- | --- |
| Frontend | Vercel (plan gratis) | Despliegue automático desde GitHub |
| Backend | Render (plan gratis) | No pide tarjeta; HTTPS incluido. Se duerme tras unos 15 minutos sin uso: se mantiene despierto con un ping de cron-job.org |
| PostgreSQL | Neon (plan gratis) | No pide tarjeta; aloja `pura_vida` (solo lectura para el agente) y `agente_app` |
| IA | Gemini (capa gratuita) | Con límite de consultas por persona en la demo. En la capa gratuita Google puede usar los datos enviados, por eso la base es ficticia |
| Oracle, MySQL y SQL Server | Solo en local | Se muestran en el README con video o capturas; no caben bien en un hosting gratis |
