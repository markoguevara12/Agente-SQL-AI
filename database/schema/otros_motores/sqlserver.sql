-- Distribuidora Pura Vida: esquema de la base de prueba (SQL Server).
-- Mismas tablas que ../01_tablas.sql. Lo aplica database/seed/generate.py --motor sqlserver.

CREATE TABLE provincias (
    id      integer IDENTITY PRIMARY KEY,
    nombre  nvarchar(40) NOT NULL UNIQUE,
    region  nvarchar(40) NOT NULL
);

CREATE TABLE sucursales (
    id              integer IDENTITY PRIMARY KEY,
    nombre          nvarchar(80) NOT NULL UNIQUE,
    provincia_id    integer NOT NULL REFERENCES provincias (id),
    fecha_apertura  date NOT NULL
);

CREATE TABLE empleados (
    id             integer IDENTITY PRIMARY KEY,
    nombre         nvarchar(120) NOT NULL,
    puesto         nvarchar(40) NOT NULL,
    sucursal_id    integer NOT NULL REFERENCES sucursales (id),
    jefe_id        integer REFERENCES empleados (id),
    salario        numeric(12, 2) NOT NULL CHECK (salario > 0),
    fecha_ingreso  date NOT NULL,
    CHECK (jefe_id <> id)
);

CREATE TABLE clientes (
    id              integer IDENTITY PRIMARY KEY,
    nombre          nvarchar(120) NOT NULL,
    tipo            nvarchar(30) NOT NULL
        CHECK (tipo IN (N'Pulpería', N'Minisúper', N'Supermercado', N'Soda', N'Restaurante', N'Hotel')),
    provincia_id    integer NOT NULL REFERENCES provincias (id),
    fecha_registro  date NOT NULL
);

CREATE TABLE categorias (
    id      integer IDENTITY PRIMARY KEY,
    nombre  nvarchar(40) NOT NULL UNIQUE
);

CREATE TABLE proveedores (
    id                   integer IDENTITY PRIMARY KEY,
    nombre               nvarchar(120) NOT NULL UNIQUE,
    pais                 nvarchar(40) NOT NULL,
    tiempo_entrega_dias  integer NOT NULL CHECK (tiempo_entrega_dias > 0)
);

CREATE TABLE productos (
    id            integer IDENTITY PRIMARY KEY,
    nombre        nvarchar(120) NOT NULL UNIQUE,
    categoria_id  integer NOT NULL REFERENCES categorias (id),
    proveedor_id  integer NOT NULL REFERENCES proveedores (id),
    precio        numeric(12, 2) NOT NULL CHECK (precio > 0),
    costo         numeric(12, 2) NOT NULL CHECK (costo > 0),
    codigo        nvarchar(20) NOT NULL UNIQUE
);

CREATE TABLE inventario (
    producto_id  integer NOT NULL REFERENCES productos (id),
    sucursal_id  integer NOT NULL REFERENCES sucursales (id),
    existencias  integer NOT NULL CHECK (existencias >= 0),
    minimo       integer NOT NULL CHECK (minimo >= 0),
    PRIMARY KEY (producto_id, sucursal_id)
);

CREATE TABLE ventas (
    id           bigint IDENTITY PRIMARY KEY,
    cliente_id   integer NOT NULL REFERENCES clientes (id),
    empleado_id  integer NOT NULL REFERENCES empleados (id),
    sucursal_id  integer NOT NULL REFERENCES sucursales (id),
    fecha        datetime2(0) NOT NULL,
    estado       nvarchar(20) NOT NULL CHECK (estado IN (N'completada', N'pendiente', N'anulada')),
    total        numeric(14, 2) NOT NULL CHECK (total >= 0)
);

CREATE TABLE detalle_venta (
    id               bigint IDENTITY PRIMARY KEY,
    venta_id         bigint NOT NULL REFERENCES ventas (id),
    producto_id      integer NOT NULL REFERENCES productos (id),
    cantidad         integer NOT NULL CHECK (cantidad > 0),
    precio_unitario  numeric(12, 2) NOT NULL CHECK (precio_unitario > 0),
    descuento        numeric(5, 2) NOT NULL DEFAULT 0 CHECK (descuento BETWEEN 0 AND 100),
    -- También sirve de índice para la llave foránea venta_id
    UNIQUE (venta_id, producto_id)
);

CREATE TABLE pagos (
    id        bigint IDENTITY PRIMARY KEY,
    venta_id  bigint NOT NULL REFERENCES ventas (id),
    metodo    nvarchar(20) NOT NULL CHECK (metodo IN (N'efectivo', N'tarjeta', N'sinpe', N'credito')),
    monto     numeric(14, 2) NOT NULL CHECK (monto > 0),
    fecha     datetime2(0) NOT NULL
);

CREATE INDEX ix_sucursales_provincia ON sucursales (provincia_id);
CREATE INDEX ix_empleados_sucursal   ON empleados (sucursal_id);
CREATE INDEX ix_empleados_jefe       ON empleados (jefe_id);
CREATE INDEX ix_clientes_provincia   ON clientes (provincia_id);
CREATE INDEX ix_productos_categoria  ON productos (categoria_id);
CREATE INDEX ix_productos_proveedor  ON productos (proveedor_id);
CREATE INDEX ix_inventario_sucursal  ON inventario (sucursal_id);
CREATE INDEX ix_ventas_cliente       ON ventas (cliente_id);
CREATE INDEX ix_ventas_empleado      ON ventas (empleado_id);
CREATE INDEX ix_ventas_sucursal      ON ventas (sucursal_id);
CREATE INDEX ix_detalle_producto     ON detalle_venta (producto_id);
CREATE INDEX ix_pagos_venta          ON pagos (venta_id);
