"""Permisos de escritura del usuario con el que se conecta una base.

Se leen del catálogo: nunca se intenta una escritura para averiguarlo. Solo se aceptan permisos
de lectura conocidos, así que uno nuevo o raro cuenta como escritura.
"""

import re
from collections.abc import Callable

from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

EJEMPLOS = 3


def _resumir(accion: str, nombres: list[str]) -> list[str]:
    """«Modificar tablas: pagos, ventas y 12 más», o nada si no hay ninguno."""
    if not nombres:
        return []
    resto = len(nombres) - EJEMPLOS
    return [f"{accion}: {', '.join(nombres[:EJEMPLOS])}" + (f" y {resto} más" if resto > 0 else "")]


# --- PostgreSQL --------------------------------------------------------------------------

# Incluye los roles que puede asumir con SET ROLE, aunque no herede sus permisos
ROLES = "pg_roles r WHERE pg_has_role(r.oid, 'MEMBER')"
PROPIOS = ("n.nspname NOT IN ('pg_catalog', 'information_schema') "
           "AND n.nspname !~ '^pg_(toast|temp)'")
ROLES_PELIGROSOS = {"pg_execute_server_program", "pg_write_server_files", "pg_write_all_data"}


def _postgresql(conn: Connection) -> list[str]:
    def nombres(consulta: str) -> list[str]:
        return list(conn.execute(text(consulta)).scalars())

    roles = conn.execute(text(
        f"SELECT r.rolname, r.rolsuper, r.rolcreaterole OR r.rolcreatedb AS crea FROM {ROLES}"
    )).all()
    if any(r.rolsuper for r in roles):
        return ["Es superusuario, o puede actuar como uno"]
    problemas = ["Crear roles o bases de datos"] if any(r.crea for r in roles) else []
    problemas += [f"Rol {r.rolname}" for r in roles if r.rolname in ROLES_PELIGROSOS]
    if nombres(f"SELECT 1 FROM {ROLES} "
               "AND has_database_privilege(r.oid, current_database(), 'CREATE')"):
        problemas.append("Crear esquemas en la base")
    problemas += _resumir("Crear objetos en los esquemas", nombres(f"""
        SELECT n.nspname FROM pg_namespace n WHERE {PROPIOS}
          AND EXISTS (SELECT 1 FROM {ROLES} AND has_schema_privilege(r.oid, n.oid, 'CREATE'))
        ORDER BY 1"""))
    problemas += _resumir("Modificar tablas", nombres(f"""
        SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f') AND {PROPIOS}
          AND EXISTS (SELECT 1 FROM {ROLES} AND (
              r.oid = c.relowner
              OR has_table_privilege(r.oid, c.oid, 'INSERT, UPDATE, DELETE, TRUNCATE')
              OR has_any_column_privilege(r.oid, c.oid, 'INSERT, UPDATE')))
        ORDER BY 1"""))
    # CASE fija el orden: la función falla con objetos que no son secuencias
    return problemas + _resumir("Avanzar secuencias", nombres(f"""
        SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE {PROPIOS} AND CASE WHEN c.relkind = 'S' THEN EXISTS (
              SELECT 1 FROM {ROLES} AND has_sequence_privilege(r.oid, c.oid, 'USAGE, UPDATE'))
              ELSE false END
        ORDER BY 1"""))


def manda_en_el_servidor(conn: Connection) -> bool:
    """Superusuarios de PostgreSQL y similares: alcanzan más que las tablas de la base.

    Pueden ejecutar programas o escribir archivos en el servidor, o darse otros permisos.
    """
    return bool(conn.execute(text(
        f"SELECT EXISTS (SELECT 1 FROM {ROLES} AND (r.rolsuper OR r.rolcreaterole OR r.rolname IN "
        "('pg_execute_server_program', 'pg_write_server_files')))")).scalar())


# --- Oracle ------------------------------------------------------------------------------

LECTURA_ORACLE = re.compile(r"CREATE SESSION|ALTER SESSION|CHANGE NOTIFICATION|"
                            r"(SELECT|READ|VIEW|FLASHBACK) .*")


def _oracle(conn: Connection) -> list[str]:
    def nombres(consulta: str) -> list[str]:
        return list(conn.execute(text(consulta)).scalars())

    problemas = _resumir("Permisos de sistema", [
        p for p in nombres("SELECT privilege FROM session_privs ORDER BY 1")
        if not LECTURA_ORACLE.fullmatch(p)])
    problemas += _resumir("Es dueño de las tablas",
                          nombres("SELECT table_name FROM user_tables ORDER BY 1"))
    # Otorgados al usuario o a todos, y los que llegan por un rol
    problemas += _resumir("Modificar tablas", nombres("""
        SELECT DISTINCT p.table_name FROM (
            SELECT owner, table_name, privilege FROM all_tab_privs_recd
            UNION ALL SELECT owner, table_name, privilege FROM all_col_privs_recd
            UNION ALL SELECT owner, table_name, privilege FROM role_tab_privs) p
        JOIN all_users u ON u.username = p.owner AND u.oracle_maintained = 'N'
        WHERE p.privilege IN ('INSERT', 'UPDATE', 'DELETE', 'ALTER', 'INDEX')
        ORDER BY 1"""))
    try:
        # Desde Oracle 23ai se pueden dar permisos sobre un esquema entero
        de_esquema = conn.execute(text(
            "SELECT DISTINCT privilege, schema FROM session_schema_privs")).all()
    except DBAPIError:
        de_esquema = []  # versión anterior: la vista no existe
    return problemas + _resumir("Permisos de esquema", [
        f"{privilegio} en {esquema}" for privilegio, esquema in de_esquema
        if not LECTURA_ORACLE.fullmatch(privilegio)])


# --- MySQL -------------------------------------------------------------------------------

LECTURA_MYSQL = {"USAGE", "SELECT", "SHOW VIEW", "SHOW DATABASES", "PROCESS", "EXECUTE",
                 "REPLICATION CLIENT", "SHOW_ROUTINE"}


def _mysql(conn: Connection) -> list[str]:
    otorgados = list(conn.execute(text("SHOW GRANTS")).scalars())
    # Un rol aparece sin ON. Se suman todos, aunque no estén activos en esta sesión
    roles = [m[1] for g in otorgados if (m := re.match(r"GRANT (`[^ ]+`) TO ", g))]
    if roles:
        otorgados = list(conn.exec_driver_sql(
            f"SHOW GRANTS FOR CURRENT_USER() USING {', '.join(roles)}").scalars())
    return leer_grants_mysql(otorgados)


def leer_grants_mysql(otorgados: list[str]) -> list[str]:
    problemas = []
    for otorgado in otorgados:
        partes = re.match(r"GRANT (?!`)(.+?) ON (.+?) TO ", otorgado)
        if not partes:
            continue
        # SELECT (columna) es un permiso por columna
        permisos = {p.strip() for p in re.sub(r"\([^)]*\)", "", partes[1]).split(",")}
        problemas += _resumir(f"En {partes[2].replace('`', '')}", sorted(permisos - LECTURA_MYSQL))
    return problemas


# --- SQL Server --------------------------------------------------------------------------

LECTURA_SQLSERVER = re.compile(r"CONNECT.*|SELECT|VIEW .*|SHOWPLAN|REFERENCES|UNMASK|AUTHENTICATE|"
                               r"SUBSCRIBE QUERY NOTIFICATIONS")


def _sqlserver(conn: Connection) -> list[str]:
    """Es el motor donde más importa: no tiene transacciones de solo lectura."""
    def nombres(consulta: str) -> list[str]:
        return list(conn.execute(text(consulta)).scalars())

    if conn.execute(text("SELECT IS_SRVROLEMEMBER('sysadmin')")).scalar():
        return ["Es administrador del servidor (sysadmin)"]
    problemas = _resumir("Permisos en la base", [
        p for p in nombres("SELECT permission_name FROM sys.fn_my_permissions(NULL, 'DATABASE') "
                           "ORDER BY 1") if not LECTURA_SQLSERVER.fullmatch(p)])
    problemas += _resumir("Cambiar objetos o ejecutar procedimientos en los esquemas", nombres("""
        SELECT name FROM sys.schemas
        WHERE HAS_PERMS_BY_NAME(QUOTENAME(name), 'SCHEMA', 'ALTER') = 1
           OR HAS_PERMS_BY_NAME(QUOTENAME(name), 'SCHEMA', 'EXECUTE') = 1
        ORDER BY 1"""))
    return problemas + _resumir("Modificar tablas", nombres("""
        SELECT t.name FROM sys.objects t
        CROSS APPLY (SELECT QUOTENAME(SCHEMA_NAME(t.schema_id)) + '.' + QUOTENAME(t.name) AS n) q
        WHERE t.type IN ('U', 'V') AND t.is_ms_shipped = 0 AND (
            HAS_PERMS_BY_NAME(q.n, 'OBJECT', 'INSERT') = 1
            OR HAS_PERMS_BY_NAME(q.n, 'OBJECT', 'DELETE') = 1
            OR HAS_PERMS_BY_NAME(q.n, 'OBJECT', 'ALTER') = 1
            OR EXISTS (SELECT 1 FROM sys.columns c WHERE c.object_id = t.object_id
                       AND HAS_PERMS_BY_NAME(q.n, 'OBJECT', 'UPDATE', c.name, 'COLUMN') = 1))
        ORDER BY 1"""))


LECTORES: dict[str, Callable[[Connection], list[str]]] = {
    "postgresql": _postgresql, "oracle": _oracle, "mysql": _mysql, "sqlserver": _sqlserver}


def permisos_de_escritura(conn: Connection, motor: str) -> list[str]:
    """Lo que el usuario puede hacer además de leer. Vacío es lo correcto."""
    return LECTORES[motor](conn)


# --- Cómo crear un usuario correcto ------------------------------------------------------


def sql_para_lector(motor: str, base: str, esquema: str | None) -> str:
    """Ejemplo para que el DBA cree un usuario de solo lectura. La app no lo ejecuta."""
    clave = "elegí-una-contraseña"
    if motor == "postgresql":
        esquema = f'"{esquema or "public"}"'
        return (f"CREATE ROLE lector LOGIN PASSWORD '{clave}';\n"
                f'GRANT CONNECT ON DATABASE "{base}" TO lector;\n'
                f"GRANT USAGE ON SCHEMA {esquema} TO lector;\n"
                f"GRANT SELECT ON ALL TABLES IN SCHEMA {esquema} TO lector;\n"
                "-- Solo hace falta en bases creadas antes de PostgreSQL 15:\n"
                f"REVOKE CREATE ON SCHEMA {esquema} FROM PUBLIC;")
    if motor == "oracle":
        return (f'CREATE USER lector IDENTIFIED BY "{clave}";\n'
                "GRANT CREATE SESSION TO lector;\n"
                "-- Una línea por cada tabla:\n"
                f"GRANT READ ON {esquema or 'dueño'}.tabla TO lector;")
    if motor == "mysql":
        return (f"CREATE USER 'lector'@'%' IDENTIFIED BY '{clave}';\n"
                f"GRANT SELECT, SHOW VIEW ON `{base}`.* TO 'lector'@'%';")
    return (f"CREATE LOGIN lector WITH PASSWORD = '{clave}';\n"
            f"USE [{base}];\nCREATE USER lector FOR LOGIN lector;\n"
            "GRANT SELECT ON SCHEMA::dbo TO lector;")
