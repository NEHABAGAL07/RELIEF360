-- =============================================================================
-- RELIEF360 (RESQ-X) — Phase 2.2: Create Least-Privilege Group Roles
-- Target: Amazon RDS PostgreSQL 16 (instance: resqx-db, database: resqx)
-- Execute as: resqx_admin (RDS master / migration owner)
-- Safety: Idempotent; NOLOGIN group roles only, zero schema/table/data changes.
-- =============================================================================

\set ON_ERROR_STOP on

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'relief360_readonly') THEN
        CREATE ROLE relief360_readonly
            NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
        RAISE NOTICE 'Created group role: relief360_readonly';
    ELSE
        ALTER ROLE relief360_readonly
            NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
        RAISE NOTICE 'Verified existing group role: relief360_readonly';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'relief360_readwrite') THEN
        CREATE ROLE relief360_readwrite
            NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
        RAISE NOTICE 'Created group role: relief360_readwrite';
    ELSE
        ALTER ROLE relief360_readwrite
            NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
        RAISE NOTICE 'Verified existing group role: relief360_readwrite';
    END IF;
END
$$;

