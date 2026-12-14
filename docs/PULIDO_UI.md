# Pulido final de la interfaz

Revisión hecha en el navegador con la app corriendo: pantalla ancha (1440 px), modo claro y oscuro, celular (375 px), Preguntar, Explorar la base y Reglas. La base general está muy bien; estos son los detalles para dejarla prolija. Hacelos en este orden y mostrame el plan antes.

## 1. El avatar tapa el contenido

Durante la conversación, el avatar parado sobre la caja de preguntas queda encima de la última respuesta (por ejemplo, sobre las filas de la tabla).

- Poné detrás de la caja de preguntas y del avatar un fondo con degradado (del color de fondo a transparente hacia arriba), para que el contenido se desvanezca al pasar por debajo.
- Agregá espacio al final de la conversación (al menos el alto de la caja más el avatar) para que la última respuesta nunca quede tapada al hacer scroll hasta abajo.

## 2. Formato de números coherente

Hoy el gráfico muestra 30,1 y la tabla 30,07 y 28,9 en la misma columna.

- Mismo formato en gráfico y tabla, con la configuración regional de Costa Rica (es-CR).
- Porcentajes: siempre dos decimales y el signo % (30,07 %).
- Montos: separador de miles y símbolo de colones cuando la columna sea de dinero (₡1 250 300,00).
- Cantidades enteras: separador de miles, sin decimales.
- Detectá el tipo por el nombre y el tipo de la columna (porcentaje, monto, total, precio, cantidad).

## 3. Títulos de columnas y ejes

Hoy dice «Porcentaje sinpe». Al convertir el alias del SQL en título, respetá siglas y nombres propios: SINPE, ID, IVA, SQL, y los nombres de provincias. Que quede «Porcentaje SINPE».

## 4. Una línea de respuesta arriba del gráfico

Hoy la respuesta muestra solo el gráfico y la tabla. Agregá una frase corta arriba, calculada **en el backend a partir del resultado, sin enviarle los datos a Gemini** (regla 7). Por ejemplo: «Heredia tiene el mayor porcentaje (30,07 %) y Limón el menor (19,93 %)». Si el resultado es una sola cifra, decí esa cifra; si son muchas filas sin una medida clara, decí cuántas filas devolvió.

## 5. Placeholder y sugerencias por base

Ya pedido: el placeholder «¿Cuánto se vendió en Heredia este año?» y las preguntas sugeridas del inicio están fijos para pura_vida. Generalos por base y guardalos en agente_app, con un texto genérico si no hay.

## 6. Explorar la base: carga del diagrama

Al entrar, el centro queda en blanco con «Acomodando las tablas…» unos 3 segundos.

- Mostrá un esqueleto (tarjetas grises con brillo suave) mientras se calcula la distribución.
- Guardá en memoria la distribución ya calculada de cada base, para que al volver a la pantalla aparezca al instante.

## 7. Reglas: que no se vea vacía en la demo

Hoy dice «Todavía no hay» en reglas y grupos.

- Para pura_vida, cargá 2 o 3 reglas de ejemplo en los datos de prueba (por ejemplo: grupo «Bebidas» con stock mínimo 20, cliente inactivo después de 90 días, venta grande desde ₡500 000).
- Mejorá el estado vacío para otras bases: el avatar chiquito, una frase amable y el botón «Agregar regla».

## 8. Tema claro u oscuro guardado

El botón de tema cambia bien, pero la elección no se guarda: al recargar vuelve al del sistema. Guardala en el navegador (localStorage) y aplicala antes de pintar la página, para que no parpadee al cargar.

## Al terminar

- Corré pruebas, lint y build.
- Revisá Preguntar, Explorar y Reglas en pantalla ancha, en celular y en modo claro y oscuro.
- Commit: «Pulido de la interfaz: avatar, formato de números, resumen de respuesta y estados vacíos».
