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
- Bordes de 1 px muy suaves y esquinas bien redondeadas: caja de preguntas 24 px, tarjetas y paneles 16 px, botones y opciones del menú 12 px, botón de enviar circular. Sombras casi imperceptibles.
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

## 3. Navegación en un menú lateral izquierdo (como Claude)

Referencias: `docs/assets/referencias/referencia_claude.png` (cómo debe verse) y `docs/assets/referencias/actual_mg_assistant.png` (cómo se ve hoy, con la navegación todavía arriba). **Eliminá la barra superior por completo**: hoy tiene MG Assistant, Preguntar, Explorar la base, Reglas y el selector de base, y todo eso pasa al menú lateral.

El menú lateral izquierdo, pegado al borde y de alto completo, queda igual que el de Claude:

- **Arriba:** el avatar chiquito con el nombre MG Assistant, y un botón para contraer el menú.
- **Lista de opciones con ícono**, con el mismo estilo que "Crear, Buscar, Proyectos, Tu biblioteca" de Claude (filas de unos 40 px, ícono a la izquierda, fondo redondeado al pasar el mouse y en la opción activa):
  - **Nueva pregunta** (ícono +): abre la pantalla de inicio vacía.
  - **Buscar** (ícono lupa): busca en el historial.
  - **Explorar la base**.
  - **Reglas**.
  - **Conexiones**, siempre. En modo administrador, además: **Administrar**.
- **Sección "Recientes"** (como en Claude, con un título pequeño y plegable): el historial de preguntas. El botón "Borrar historial" pasa a un menú de tres puntos en el título de la sección, no como botón suelto.
- **Abajo del todo:** el indicador de modo (consulta o administrador, con el botón para entrar a administrador) y el cambio de tema claro/oscuro.
- El menú se puede contraer a solo íconos con el botón de arriba, y en pantallas angostas se abre como panel deslizable.
- **Selector de base conectada:** sale de la barra superior y va debajo de la caja de preguntas, a la izquierda, como el "Proyecto o carpeta" de Claude (por ejemplo: «pura_vida · PostgreSQL ▾»).

## 4. Pantalla "Explorar la base" a todo el ancho

Referencia de cómo se ve hoy: `docs/assets/referencias/actual_explorar.png`. Todo está dentro de una columna centrada con ancho máximo, y sobra mucho espacio a la izquierda y a la derecha. Además, el diagrama queda chiquito en medio de su recuadro.

**Causa probable:** un contenedor con ancho máximo y centrado (por ejemplo `max-w-*` con `mx-auto`) en el layout general que envuelve todas las páginas. Quitalo del layout. El único lugar que conserva un ancho máximo cómodo de leer es la columna de la conversación en Preguntar. Explorar, Reglas, Conexiones y Administrar usan todo el ancho de la ventana.

Requisitos que se tienen que cumplir sí o sí:

- El panel izquierdo (menú lateral con la lista de tablas) va pegado al borde izquierdo de la ventana, sin margen.
- El panel de detalle (descripción, preguntas, relaciones, columnas) va pegado al borde derecho de la ventana, sin margen.
- El diagrama ocupa todo el espacio entre los dos paneles, de borde a borde y de arriba abajo (`100vh`), sin recuadro con margen alrededor.
- Al cargar, al cambiar el tamaño de la ventana y al elegir una tabla, el diagrama se encuadra solo (`fitView` con poco padding, por ejemplo 0.1) para que las tablas se vean grandes y legibles. Que se adapte a cualquier pantalla, de laptop a monitor ancho.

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
- Botón **"Probar conexión"** antes de guardar. Si el usuario tiene permisos de escritura, mostrar una advertencia clara: solo se puede guardar para el modo administrador, en PostgreSQL y sin ser superusuario.
- Al guardar, el agente lee el esquema automáticamente y la base aparece para preguntar y explorar.
- Editar y desactivar perfiles. El interruptor de MCP sigue apagado por defecto y pide confirmación al encenderlo, explicando que los resultados llegarán al asistente conectado.
- Las contraseñas se guardan cifradas en `agente_app`, con una llave de cifrado en el `.env` (por ejemplo, Fernet). Nunca se devuelven al navegador ni aparecen en logs. Los perfiles que ya usan `clave_env` siguen funcionando.
- La pantalla está siempre en el menú. Las bases con usuario de solo lectura no piden clave; las que pueden escribir se usan solo en modo administrador, con su clave, y habilitar MCP también la pide. En la demo pública se ve pero no conecta (ver sección 6).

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
- **Pantalla de inicio de Preguntar (como Claude, ver referencia):** cuando no hay conversación, todo va centrado vertical y horizontalmente: una línea con el avatar (unos 56 px) a la izquierda del saludo «¿Qué querés saber de tus datos?» en serifa grande, igual que el ícono y «A darle vueltas» en Claude; justo debajo, la caja de preguntas grande (dos líneas de alto, esquinas de 24 px); debajo de la caja, el selector de base a la izquierda; y más abajo, las preguntas sugeridas como chips o tarjetas redondeadas. Al enviar la primera pregunta, la caja baja al fondo y empieza la conversación.
- **Siempre arriba de la caja de preguntas:** durante toda la conversación, el avatar (unos 44–56 px) va parado justo sobre el borde superior de la caja de preguntas, alineado a la izquierda, como si estuviera sentado encima de ella. Sube y baja con la caja cuando esta crece, y no tapa el texto de la última respuesta (dejá el espacio necesario al final del chat). En la pantalla de inicio sin conversación se ve grande y centrado, y al empezar el chat se pasa a esta posición sobre la caja con una transición suave.
- **Estados:** `thinking` mientras el agente genera o ejecuta el SQL, `done` por unos 2 segundos cuando llega la respuesta, y luego vuelve a `idle`. Si hay error, vuelve a `idle` sin chispas.
- **Favicon:** generalo desde `avatar_48.png`.
- Mantené `image-rendering: pixelated` para que no se vea borroso, y que respete la opción de reducir movimiento (ya lo hace).

## Al terminar

- Corré las pruebas del backend y del frontend, y el lint.
- Actualizá CLAUDE.md y docs/PLAN.md con el nombre MG Assistant, la pantalla de conexiones y las variables nuevas.
- Resumí qué archivos cambiaste, cómo probarlo a mano y sugerí el mensaje del commit.
