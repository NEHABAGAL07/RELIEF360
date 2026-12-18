-- =============================================================================
-- RELIEF360 (RESQ-X) — Phase 2.6: Future Table & Sequence Default Privileges
-- Discovered database: resqx | Discovered Alembic migration owner: resqx_admin
-- Execute connected to database 'resqx' as: resqx_admin
--
-- Important PostgreSQL rule:
--   ALTER DEFAULT PRIVILEGES is scoped to a specific creator role (FOR ROLE).
--   In RESQ-X RDS, Alembic migrations run via DATABASE_URL as 'resqx_admin'
--   (NOT 'resqx' or 'postgres'), so default privileges MUST bind FOR ROLE resqx_admin.
-- =============================================================================

\set ON_ERROR_STOP on

DO $$
BEGIN
    IF current_database() <> 'resqx' THEN
        RAISE EXCEPTION 'Refusing to run: connected to database "%", expected "resqx".', current_database();
    END IF;
END
$$;

-- Future tables created by Alembic / resqx_admin
ALTER DEFAULT PRIVILEGES FOR ROLE resqx_admin IN SCHEMA public
    REVOKE ALL ON TABLES FROM PUBLIC;

ALTER DEFAULT PRIVILEGES FOR ROLE resqx_admin IN SCHEMA public
    GRANT SELECT ON TABLES TO relief360_readonly;

ALTER DEFAULT PRIVILEGES FOR ROLE resqx_admin IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO relief360_readwrite;

-- Future sequences (serial/identity) created by Alembic / resqx_admin
ALTER DEFAULT PRIVILEGES FOR ROLE resqx_admin IN SCHEMA public
    REVOKE ALL ON SEQUENCES FROM PUBLIC;

ALTER DEFAULT PRIVILEGES FOR ROLE resqx_admin IN SCHEMA public
    GRANT SELECT ON SEQUENCES TO relief360_readonly;

ALTER DEFAULT PRIVILEGES FOR ROLE resqx_admin IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO relief360_readwrite;

