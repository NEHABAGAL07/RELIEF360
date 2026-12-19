-- =============================================================================
-- RELIEF360 (RESQ-X) — Phase 2.1: Read-Only Database, Role & Ownership Audit
-- Target: Amazon RDS PostgreSQL 16 (instance: resqx-db, database: resqx)
-- Execute as: resqx_admin (read-only; makes zero modifications)
-- =============================================================================

SELECT current_database() AS database_name,
       current_user AS connected_role,
       version() AS postgresql_version;

-- Existing PostgreSQL roles and privilege flags
SELECT
    rolname,
    rolsuper,
    rolinherit,
    rolcreaterole,
    rolcreatedb,
    rolcanlogin,
    rolreplication,
    rolbypassrls
FROM pg_roles
ORDER BY rolname;

-- Existing schemas
SELECT schema_name
FROM information_schema.schemata
ORDER BY schema_name;

-- Existing non-system tables and their owners
SELECT
    schemaname,
    tablename,
    tableowner
FROM pg_tables
WHERE schemaname NOT IN ('pg_catalog', 'information_schema')
ORDER BY schemaname, tablename;

-- Existing sequences and their owners
SELECT
    s.sequence_schema,
    s.sequence_name,
    ps.sequenceowner
FROM information_schema.sequences s
LEFT JOIN pg_sequences ps
  ON ps.schemaname = s.sequence_schema
 AND ps.sequencename = s.sequence_name
ORDER BY s.sequence_schema, s.sequence_name;

-- Current default privileges
SELECT
    pg_get_userbyid(defaclrole) AS object_creator_role,
    defaclobjtype,
    defaclacl::text AS default_acl
FROM pg_default_acl
ORDER BY object_creator_role, defaclobjtype;

