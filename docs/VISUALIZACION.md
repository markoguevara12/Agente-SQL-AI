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

## 6. Distribución de la respuesta

Orden dentro de cada respuesta: la pregunta como título, la frase de respuesta, la fila de tarjetas KPI, la tarjeta del gráfico y la tarjeta de la tabla. Debajo, en una fila discreta: ver y editar el SQL, analizar rendimiento y exportar.

En pantallas anchas, la columna de la conversación puede crecer hasta unos 1100 px para que el dashboard respire. Cuando hay gráfico y tabla cortos, pueden ir lado a lado.

## Al terminar

- Pruebas, lint y build.
- Revisá en ancho y celular, en claro y oscuro, con estas preguntas: ventas por mes de los últimos dos años, ventas por categoría, los 10 productos con más margen, total vendido este año y los clientes inactivos.
- Commit: «Resultados con estilo de dashboard: tarjetas, KPI y gráficos nuevos».
