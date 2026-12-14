# Resultados con estilo de dashboard

Hacelo después de terminar y commitear `docs/PULIDO_UI.md`. Referencia visual: `docs/assets/referencias/referencia_dashboard.png` (no está en el repo; es solo para que veas el estilo). La idea es que cada respuesta se vea como un pequeño dashboard: tarjetas que contrastan con el fondo, cifras grandes y gráficos más vistosos. Inspirado en la referencia, no una copia.

## 1. Tarjetas (cards)

- Todo resultado va dentro de tarjetas que contrastan con el fondo de la página:
  - Oscuro: fondo de página muy oscuro y tarjeta un escalón más clara (por ejemplo, página `#161616` y tarjeta `#1f2023`).
  - Claro: página `#FAF9F6` y tarjeta blanca.
- Esquinas de 16 px, borde de 1 px muy suave, padding de 20 px y sombra casi imperceptible.
- Cada tarjeta lleva un encabezado: título a la izquierda (en Inter, semibold) y acciones a la derecha (cambiar tipo de gráfico, exportar CSV, ver SQL).

## 2. Tarjetas de cifras (KPI)

Arriba del gráfico, una fila de 2 a 4 tarjetas chicas con las cifras clave, calculadas en el backend a partir del resultado, sin enviar datos a Gemini (regla 7):

- Etiqueta corta en mayúsculas pequeñas y gris (TOTAL, PROMEDIO, MÁXIMO, VARIACIÓN).
- La cifra grande (unos 28 px), con el formato de la columna (₡, %, separador de miles).
- Si hay serie en el tiempo: la variación contra el periodo anterior con flecha ↑ en verde o ↓ en rojo, y una mini gráfica de línea (sparkline) a la derecha.
- Si el resultado es una sola cifra, la respuesta es solo una tarjeta KPI grande, sin gráfico.
- En celular, las tarjetas pasan a dos por fila.

## 3. Elección automática del gráfico

| Forma del resultado | Gráfico |
| --- | --- |
| Una sola cifra | Tarjeta KPI grande |
| Fechas o meses + una medida | Área con curva suave y degradado, con tarjetas de total, promedio, máximo y variación |
| Fechas + varias medidas | Líneas suaves, una por medida, con leyenda |
| Categorías que forman un total (hasta 6) | Dona con el porcentaje de cada parte y la leyenda al lado |
| Categorías (más de 6) o nombres largos | Barras horizontales ordenadas de mayor a menor |
| Categorías + dos o más medidas | Barras agrupadas o apiladas (apiladas solo si suman un total) |
| Listado de registros sin medida clara | Solo tabla |

El usuario puede cambiar el tipo de gráfico desde el encabezado de la tarjeta.

## 4. Estilo de los gráficos

- Paleta de 5 o 6 colores vivos pero armónicos sobre fondo oscuro, partiendo del azul de la marca (#3b82f6) y el amarillo del avatar (#facc15), más un verde agua, un coral y un violeta. Validala para daltonismo y para contraste en claro y oscuro.
- Áreas con degradado del color al transparente, líneas de 2,5 px con curva suave.
- Barras con esquinas superiores redondeadas y un poco de espacio entre ellas.
- Dona con grosor medio, porcentajes dentro de cada parte si caben, y el total al centro.
- Cuadrícula horizontal muy tenue, ejes sin línea y etiquetas en gris.
- Tooltip en una tarjetita redondeada con sombra, con el mismo formato de números.
- Animación de entrada corta, que respete reducir movimiento.

## 5. Tabla en su tarjeta

- La tabla de resultados también va en tarjeta, con encabezado en gris y en mayúsculas pequeñas, filas con separador tenue y hover suave.
- Columnas de estado (por ejemplo: pagada, pendiente, anulada) como etiquetas de color: verde, amarillo y rojo apagados, con texto legible.
- Números alineados a la derecha con el formato de su columna.

## 6. Distribución de la respuesta (sin cortar nada)

Lo que se busca es el **estilo** de las tarjetas, no una cuadrícula tipo bento de alto fijo. **Ninguna tarjeta puede cortar su contenido ni tener scroll interno.**

Orden dentro de cada respuesta: la pregunta como título, la frase de respuesta, la fila de tarjetas KPI, la tarjeta del gráfico y la tarjeta de la tabla. Debajo, en una fila discreta: ver y editar el SQL, analizar rendimiento y exportar.

Reglas:

- **Alto automático:** las tarjetas crecen según su contenido (`height: auto`, sin `max-height` ni `overflow: auto/hidden` en las tarjetas). Solo el área del gráfico tiene un alto definido (por ejemplo, 280–320 px), porque los gráficos lo necesitan.
- **Uno al lado del otro solo si cabe:** el gráfico y la tabla van lado a lado únicamente cuando la tabla es corta (hasta unas 8 filas y 4 columnas) y el ancho disponible de la conversación es suficiente (por ejemplo, 900 px o más, medido con container queries, no con el ancho de la ventana). Si no se cumple, la tabla pasa **abajo, a todo el ancho**, en su propia tarjeta.
- **Columnas de la tabla:** nunca se cortan los textos con puntos suspensivos si eso esconde datos. Si la tabla tiene muchas columnas, la tarjeta va a todo el ancho y, solo como último recurso, la tabla puede tener scroll horizontal con la primera columna fija.
- **Tablas largas:** en vez de scroll interno, se muestran las primeras 10 filas y un botón «Ver todas (N)» que expande la tarjeta hacia abajo; también se puede paginar. Exportar CSV siempre trae todo.
- **Tarjetas KPI:** usan una cuadrícula que se adapta sola (`repeat(auto-fit, minmax(200px, 1fr))`), así pasan a la línea de abajo cuando no caben, sin achicar las cifras. Las cifras grandes no se parten en dos líneas.
- **Dona y leyenda:** si no hay espacio para la leyenda al lado, la leyenda pasa debajo de la dona.
- En pantallas anchas, la columna de la conversación puede crecer hasta unos 1100 px.

### El ancho es lo más importante

El problema principal hoy es que el contenido se corta **a lo ancho** (columnas, textos y números que no entran en la tarjeta). Reglas:

- **Primero se mide, después se acomoda:** antes de poner el gráfico y la tabla lado a lado, calculá el ancho que necesita la tabla (número de columnas y largo de los textos). Si la tabla necesita más ancho que la mitad disponible, va abajo a todo el ancho. Ante la duda, abajo.
- **Las tarjetas nunca son más angostas que su contenido:** en la grilla usá `minmax(0, 1fr)` solo junto con la regla anterior; ninguna columna de la grilla puede forzar a una tabla a encogerse hasta cortarse.
- **Texto en celdas:** los textos largos (nombres de clientes, productos, descripciones) se parten en varias líneas dentro de la celda (`white-space: normal`, `overflow-wrap: anywhere`), no se cortan ni se esconden. Los números, montos, fechas y etiquetas de estado no se parten (`white-space: nowrap`).
- **Muchas columnas:** si aun a todo el ancho la tabla no cabe, scroll horizontal dentro de la tabla con la primera columna fija y una sombra suave al borde que indique que hay más. Nunca corte silencioso.
- **Gráficos:** las etiquetas largas del eje se acortan con «…» solo en el eje y se ven completas en el tooltip; si son muchas categorías o nombres largos, usar barras horizontales. Los números del eje usan la forma corta (1,2 M).
- **Tarjetas KPI:** la cifra nunca se corta ni se parte; si no cabe, la tarjeta pasa a la fila siguiente (grilla `auto-fit`).
- **Probalo a 1440 px, 1024 px y 375 px** con una pregunta que devuelva muchas columnas (por ejemplo, «mostrame las últimas 20 ventas con cliente, vendedor, sucursal, provincia, método de pago, total y estado»).

## Al terminar

- Pruebas, lint y build.
- Revisá en ancho y celular, en claro y oscuro, con estas preguntas: ventas por mes de los últimos dos años, ventas por categoría, los 10 productos con más margen, total vendido este año y los clientes inactivos.
- Commit: «Resultados con estilo de dashboard: tarjetas, KPI y gráficos nuevos».
