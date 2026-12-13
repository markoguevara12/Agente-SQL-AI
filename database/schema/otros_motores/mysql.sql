-- Distribuidora Pura Vida: esquema de la base de prueba (MySQL).
-- Mismas tablas que ../01_tablas.sql. Lo aplica database/seed/generate.py --motor mysql.
-- MySQL no admite un CHECK sobre una columna AUTO_INCREMENT: falta jefe_id <> id.

CREATE TABLE provincias (
    id      integer AUTO_INCREMENT PRIMARY KEY,
    nombre  varchar(40) NOT NULL UNIQUE,
    region  varchar(40) NOT NULL
);

CREATE TABLE sucursales (
    id              integer AUTO_INCREMENT PRIMARY KEY,
    nombre          varchar(80) NOT NULL UNIQUE,
    provincia_id    integer NOT NULL,
    fecha_apertura  date NOT NULL,
    FOREIGN KEY (provincia_id) REFERENCES provincias (id)
);

CREATE TABLE empleados (
    id             integer AUTO_INCREMENT PRIMARY KEY,
    nombre         varchar(120) NOT NULL,
    puesto         varchar(40) NOT NULL,
    sucursal_id    integer NOT NULL,
    jefe_id        integer,
    salario        numeric(12, 2) NOT NULL CHECK (salario > 0),
    fecha_ingreso  date NOT NULL,
    FOREIGN KEY (sucursal_id) REFERENCES sucursales (id),
    FOREIGN KEY (jefe_id) REFERENCES empleados (id)
);

CREATE TABLE clientes (
    id              integer AUTO_INCREMENT PRIMARY KEY,
    nombre          varchar(120) NOT NULL,
    tipo            varchar(30) NOT NULL
        CHECK (tipo IN ('Pulpería', 'Minisúper', 'Supermercado', 'Soda', 'Restaurante', 'Hotel')),
    provincia_id    integer NOT NULL,
    fecha_registro  date NOT NULL,
    FOREIGN KEY (provincia_id) REFERENCES provincias (id)
);

CREATE TABLE categorias (
    id      integer AUTO_INCREMENT PRIMARY KEY,
    nombre  varchar(40) NOT NULL UNIQUE
);

CREATE TABLE proveedores (
    id                   integer AUTO_INCREMENT PRIMARY KEY,
    nombre               varchar(120) NOT NULL UNIQUE,
    pais                 varchar(40) NOT NULL,
    tiempo_entrega_dias  integer NOT NULL CHECK (tiempo_entrega_dias > 0)
);

CREATE TABLE productos (
    id            integer AUTO_INCREMENT PRIMARY KEY,
    nombre        varchar(120) NOT NULL UNIQUE,
    categoria_id  integer NOT NULL,
    proveedor_id  integer NOT NULL,
    precio        numeric(12, 2) NOT NULL CHECK (precio > 0),
    costo         numeric(12, 2) NOT NULL CHECK (costo > 0),
    codigo        varchar(20) NOT NULL UNIQUE,
    FOREIGN KEY (categoria_id) REFERENCES categorias (id),
    FOREIGN KEY (proveedor_id) REFERENCES proveedores (id)
);

CREATE TABLE inventario (
    producto_id  integer NOT NULL,
    sucursal_id  integer NOT NULL,
    existencias  integer NOT NULL CHECK (existencias >= 0),
    minimo       integer NOT NULL CHECK (minimo >= 0),
    PRIMARY KEY (producto_id, sucursal_id),
    FOREIGN KEY (producto_id) REFERENCES productos (id),
    FOREIGN KEY (sucursal_id) REFERENCES sucursales (id)
);

CREATE TABLE ventas (
    id           bigint AUTO_INCREMENT PRIMARY KEY,
    cliente_id   integer NOT NULL,
    empleado_id  integer NOT NULL,
    sucursal_id  integer NOT NULL,
    fecha        datetime NOT NULL,
    estado       varchar(20) NOT NULL CHECK (estado IN ('completada', 'pendiente', 'anulada')),
    total        numeric(14, 2) NOT NULL CHECK (total >= 0),
    FOREIGN KEY (cliente_id) REFERENCES clientes (id),
    FOREIGN KEY (empleado_id) REFERENCES empleados (id),
    FOREIGN KEY (sucursal_id) REFERENCES sucursales (id)
);

CREATE TABLE detalle_venta (
    id               bigint AUTO_INCREMENT PRIMARY KEY,
    venta_id         bigint NOT NULL,
    producto_id      integer NOT NULL,
    cantidad         integer NOT NULL CHECK (cantidad > 0),
    precio_unitario  numeric(12, 2) NOT NULL CHECK (precio_unitario > 0),
    descuento        numeric(5, 2) NOT NULL DEFAULT 0 CHECK (descuento BETWEEN 0 AND 100),
    -- También sirve de índice para la llave foránea venta_id
    UNIQUE (venta_id, producto_id),
    FOREIGN KEY (venta_id) REFERENCES ventas (id),
    FOREIGN KEY (producto_id) REFERENCES productos (id)
);

CREATE TABLE pagos (
    id        bigint AUTO_INCREMENT PRIMARY KEY,
    venta_id  bigint NOT NULL,
    metodo    varchar(20) NOT NULL CHECK (metodo IN ('efectivo', 'tarjeta', 'sinpe', 'credito')),
    monto     numeric(14, 2) NOT NULL CHECK (monto > 0),
    fecha     datetime NOT NULL,
    FOREIGN KEY (venta_id) REFERENCES ventas (id)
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
