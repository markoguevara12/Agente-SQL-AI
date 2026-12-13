# Mejoras: rediseño, nombre y pantalla de conexiones

Instrucciones para Claude Code. Antes de empezar, asegurate de que la etapa 8 tenga su commit. Hacé estas mejoras en este orden y mostrame el plan antes de programar cada parte.

## 1. Nombre de la app

- La app se llama **MG Assistant**. Su identidad visual es el avatar animado de la sección 7 (no hay logo aparte). Cambiá el título de la barra superior, el `<title>` de la página y cualquier texto visible que diga "Agente SQL con IA".
- Subtítulo opcional, discreto: "Preguntale a tu base de datos".
- El repositorio y las carpetas no se renombran.

## 2. Rediseño minimalista

Estilo limpio y con acabados finos, inspirado en Claude, sin copiar su marca ni sus fuentes propietarias.

**Tipografía** (Google Fonts con `next/font`):

- *Source Serif 4* (o *Newsreader*) para el texto de las respuestas y los títulos.
- *Inter* para la interfaz, los botones, los menús y las tablas.
- *JetBrains Mono* para el SQL, con colores de sintaxis suaves.

**Colores:**

- Fondo del área de chat en blanco cálido (tipo `#FAF9F6`).
- Panel izquierdo del historial en un tono cálido un poco más oscuro (tipo `#F0EEE8`), para que se note el contraste con el chat.
- Texto gris muy oscuro, no negro puro; texto secundario en gris medio.
- Un solo color de acento, suave, para botones principales y estados.
- Modo oscuro con la misma lógica (panel izquierdo más oscuro que el chat).

**Acabados:**

- Mucho espacio en blanco y una columna de chat centrada con ancho máximo cómodo de leer.
- Bordes de 1 px muy suaves, esquinas redondeadas de 10–12 px, sombras casi imperceptibles.
- Transiciones cortas y suaves al pasar el mouse y al abrir paneles.
- Caja de pregunta grande y redondeada abajo, con el botón de enviar integrado.
- Tablas de resultados limpias: encabezado sutil, filas con separador tenue, sin cuadrícula dura.
- Íconos de línea finos y consistentes (por ejemplo, Lucide).

**Gráficos (Recharts):**

- Barras con esquinas redondeadas.
- Líneas con curva suave (`type="monotone"`) y un degradado tenue debajo.
- Cuadrícula muy tenue o solo horizontal; sin bordes ni ejes pesados.
- Tooltips redondeados con sombra leve.
- Paleta de colores apagados que combine con el diseño.
- Animación de entrada corta.

Aplicá el mismo estilo a todas las pantallas: Preguntar, Explorar la base (diagrama de React Flow), Reglas y Administrar.

## 3. Navegación en un menú lateral izquierdo

Sacá la navegación de la barra superior y pasala a un menú lateral izquierdo, al estilo de Claude, pegado al borde y de alto completo:

- **Arriba:** el nombre **MG Assistant**.
- **Opciones de navegación**, con ícono y texto: Preguntar, Explorar la base, Reglas. En modo administrador aparecen además Conexiones y Administrar.
- **Debajo, contenido según la pantalla:**
  - En Preguntar: el historial de conversaciones.
  - En Explorar la base: el buscador y la lista de tablas.
  - En Reglas: los grupos o filtros de reglas.
- **Abajo del todo:** el selector de base conectada con su motor (hoy está arriba a la derecha), el indicador de modo (consulta o administrador) y el cambio de tema claro/oscuro.
- El menú usa el tono cálido más oscuro del panel lateral, se puede contraer a solo íconos con un botón, y en pantallas angostas se abre como panel deslizable.
- La barra superior desaparece o queda mínima (solo el título de la pantalla actual), para ganar espacio vertical.

## 4. Pantalla "Explorar la base" a todo el ancho

Hoy la página está encerrada en una columna centrada: sobra mucho margen a los lados y el diagrama queda pequeño. Cambiala a un diseño de pantalla completa, que use todo el ancho y alto de la ventana:

- **Izquierda:** el menú lateral, que en esta pantalla muestra el buscador y la lista de tablas (ver sección 3).
- **Centro, todo el espacio restante:** el diagrama de React Flow, ocupando el ancho y el alto disponibles (alto = ventana menos la barra superior). Al cargar o al elegir una tabla, encuadrá el diagrama automáticamente (`fitView`) para que se vea grande y centrado.
- **Derecha, pegada al borde:** el panel de detalle de la tabla elegida (Explicar con IA, relaciones y columnas), con un ancho fijo (unos 340 px) y su propio scroll.
- Los paneles laterales se separan del diagrama con un borde fino, sin márgenes grandes.
- Opcional: botones para ocultar los paneles laterales y dejar el diagrama aún más grande.
- En pantallas angostas, el panel derecho pasa a ser un panel deslizable.

Aplicá el mismo criterio de ancho completo a las demás pantallas donde tenga sentido.

## 5. Pantalla "Conexiones"

Hoy conectar otra base requiere un `INSERT` en `perfiles` de `agente_app`. Agregá una pantalla para hacerlo desde la web:

- Lista de bases conectadas con su nombre, motor, estado de la conexión y si están habilitadas para MCP.
- Botón **"Conectar base"** con un formulario: nombre, motor (PostgreSQL, Oracle, MySQL, SQL Server), servidor, puerto, base (o servicio en Oracle), usuario y contraseña.
- Botón **"Probar conexión"** antes de guardar. Si el usuario tiene permisos de escritura, mostrar una advertencia clara, porque el modo consulta debe usar un usuario de solo lectura.
- Al guardar, el agente lee el esquema automáticamente y la base aparece para preguntar y explorar.
- Editar y desactivar perfiles. El interruptor de MCP sigue apagado por defecto y pide confirmación al encenderlo, explicando que los resultados llegarán al asistente conectado.
- Las contraseñas se guardan cifradas en `agente_app`, con una llave de cifrado en el `.env` (por ejemplo, Fernet). Nunca se devuelven al navegador ni aparecen en logs. Los perfiles que ya usan `clave_env` siguen funcionando.
- La pantalla solo está disponible en modo administrador. En la demo pública se ve pero no conecta (ver sección 6).

## 6. Preparación para la demo pública

Para que la versión de Render deje buena impresión, el modo administrador y la pantalla de Conexiones **se ven** en la demo, pero protegidos y sin riesgo:

- **Botón "Modo administrador"** visible en el menú lateral. Al tocarlo pide una contraseña.
  - La contraseña sale de una variable de entorno (`ADMIN_KEY`), configurada en Render. Nunca escrita en el código ni en el repositorio, porque el repo es público.
  - Límite de intentos (por ejemplo, 5 por IP cada 15 minutos) para evitar que la adivinen.
- **Modo demostración** (`DEMO_MODE=true` en Render):
  - En modo administrador, el agente propone el SQL, explica qué hace y su impacto, y al aprobar lo ejecuta **dentro de una transacción que siempre se revierte** (`ROLLBACK`). Se muestra el resultado y un aviso claro: "Demo: los cambios se revirtieron". Así se ve el flujo completo sin modificar la base.
  - Las operaciones que no se pueden revertir en una transacción (por ejemplo, algunas de DDL en ciertos motores) se muestran solo como propuesta, sin ejecutar.
  - La pantalla **Conexiones** se ve con su lista y su formulario, pero "Probar conexión" y "Guardar" quedan deshabilitados con el mensaje "Disponible en la versión local". El servidor no se conecta a bases externas en la demo.
  - Como respaldo, la base de la demo se restaura sola una vez al día.
- En la versión local (`DEMO_MODE=false`), todo funciona de verdad, como hasta ahora.
- `.env.example` documenta `DEMO_MODE`, `ADMIN_ENABLED`, `ADMIN_KEY` y `CONNECTIONS_UI_ENABLED`, sin valores reales.
- En la pantalla de inicio, 4 o 5 preguntas sugeridas sobre Distribuidora Pura Vida que se ejecutan con un clic.
- Mensajes de error amables y en español (por ejemplo, cuando Gemini llega a su límite o una pregunta no se puede responder con la base).

## 7. Avatar animado (identidad de la app)

En lugar de un logo, la app usa el avatar pixel art animado de Marko, **sin fondo**. Los archivos están en `docs/assets/avatar/`:

- `AvatarPixel.tsx`: componente listo para React (canvas, sin dependencias). Props: `state` (`"idle" | "thinking" | "done"`), `size` en px y `className`.
- `avatar_48.png` y `avatar_384.png`: el avatar estático, para el favicon y el README.
- `vista_previa.html`: muestra cómo se ve y se mueve cada estado.

Integración:

- Copiá el componente a `frontend/src/components/AvatarPixel.tsx`.
- **Menú lateral:** el avatar (unos 32–36 px) a la izquierda del nombre MG Assistant, donde dejaste el espacio para el logo.
- **Pantalla de inicio de Preguntar:** cuando no hay conversación, la caja de pregunta va centrada en la pantalla, con el avatar grande arriba (unos 96–120 px), un saludo como "¿Qué querés saber de tus datos?" y las preguntas sugeridas debajo. Al enviar la primera pregunta, la caja baja al fondo y empieza la conversación, como en Claude.
- **Estados:** `thinking` mientras el agente genera o ejecuta el SQL, `done` por unos 2 segundos cuando llega la respuesta, y luego vuelve a `idle`. Si hay error, vuelve a `idle` sin chispas.
- **Favicon:** generalo desde `avatar_48.png`.
- Mantené `image-rendering: pixelated` para que no se vea borroso, y que respete la opción de reducir movimiento (ya lo hace).

## Al terminar

- Corré las pruebas del backend y del frontend, y el lint.
- Actualizá CLAUDE.md y docs/PLAN.md con el nombre MG Assistant, la pantalla de conexiones y las variables nuevas.
- Resumí qué archivos cambiaste, cómo probarlo a mano y sugerí el mensaje del commit.
