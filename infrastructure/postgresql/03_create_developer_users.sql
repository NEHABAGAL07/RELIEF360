-- =============================================================================
-- RELIEF360 (RESQ-X) — Phase 2.3: Create Individual Developer Login Accounts
-- Target: Amazon RDS PostgreSQL 16 (instance: resqx-db, database: resqx)
-- Execute via psql as: resqx_admin
--
-- Security:
--   * Passwords are never embedded in SQL or Git; psql \prompt asks securely
--     at runtime. Alternatively pass -v dev1_password=... or PGPASSWORD via
--     an interactive secrets workflow without logging values.
--   * All accounts are created with INHERIT LOGIN NOSUPERUSER NOCREATEDB
--     NOCREATEROLE NOREPLICATION NOBYPASSRLS.
-- =============================================================================

\set ON_ERROR_STOP on

\prompt 'Enter strong password for resqx_dev1 (Read/Write): ' dev1_password
\prompt 'Enter strong password for resqx_dev2 (Read-Only): ' dev2_password
\prompt 'Enter strong password for resqx_dev3 (Read-Only): ' dev3_password
\prompt 'Enter strong password for resqx_dev4 (Read-Only): ' dev4_password
\prompt 'Enter strong password for resqx_dev5 (Read-Only): ' dev5_password

DO $$
DECLARE
    dev_name TEXT;
BEGIN
    FOREACH dev_name IN ARRAY ARRAY['resqx_dev1', 'resqx_dev2', 'resqx_dev3', 'resqx_dev4', 'resqx_dev5'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = dev_name) THEN
            EXECUTE format(
                'CREATE ROLE %I WITH LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',
                dev_name
            );
            RAISE NOTICE 'Created developer login role: %', dev_name;
        ELSE
            RAISE NOTICE 'Developer role already exists (skipping duplicate CREATE; enforcing least-privilege flags): %', dev_name;
        END IF;
    END LOOP;
END
$$;

ALTER ROLE resqx_dev1 WITH LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'dev1_password';
ALTER ROLE resqx_dev2 WITH LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'dev2_password';
ALTER ROLE resqx_dev3 WITH LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'dev3_password';
ALTER ROLE resqx_dev4 WITH LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'dev4_password';
ALTER ROLE resqx_dev5 WITH LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'dev5_password';

