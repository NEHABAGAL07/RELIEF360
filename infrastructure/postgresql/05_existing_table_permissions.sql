-- =============================================================================
-- RELIEF360 (RESQ-X) — Phase 2.5: Existing Database, Schema, Table & Sequence Grants
-- Discovered database: resqx | Discovered master & Alembic owner: resqx_admin
-- Execute connected to database 'resqx' as: resqx_admin
--
-- Safety guarantees:
--   * Preserves existing ownership of all tables (resqx_admin) and PostGIS
--     extension objects (rdsadmin).
--   * Preserves existing privileges of resqx_admin.
--   * Revokes PUBLIC CONNECT on database 'resqx' and PUBLIC schema CREATE.
--   * Never grants TRUNCATE or CREATE on production schemas to developers.
-- =============================================================================

\set ON_ERROR_STOP on

DO $$
BEGIN
    IF current_database() <> 'resqx' THEN
        RAISE EXCEPTION 'Refusing to run: connected to database "%", expected "resqx".', current_database();
    END IF;
END
$$;

-- Database access isolation
REVOKE ALL ON DATABASE resqx FROM PUBLIC;
GRANT CONNECT ON DATABASE resqx TO relief360_readonly;
GRANT CONNECT ON DATABASE resqx TO relief360_readwrite;

-- Schema USAGE isolation (no CREATE on public schema for developer roles)
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM relief360_readonly;
REVOKE ALL ON SCHEMA public FROM relief360_readwrite;
GRANT USAGE ON SCHEMA public TO relief360_readonly;
GRANT USAGE ON SCHEMA public TO relief360_readwrite;

-- Existing tables, views, and sequences in schema 'public'
DO $$
DECLARE
    tbl RECORD;
    vw RECORD;
    seq RECORD;
BEGIN
    FOR tbl IN
        SELECT schemaname, tablename, tableowner
        FROM pg_tables
        WHERE schemaname = 'public'
        ORDER BY tablename
    LOOP
        IF tbl.tableowner = 'resqx_admin' THEN
            EXECUTE format('REVOKE ALL ON TABLE %I.%I FROM PUBLIC', tbl.schemaname, tbl.tablename);
            EXECUTE format('REVOKE ALL ON TABLE %I.%I FROM relief360_readonly', tbl.schemaname, tbl.tablename);
            EXECUTE format('REVOKE ALL ON TABLE %I.%I FROM relief360_readwrite', tbl.schemaname, tbl.tablename);
            EXECUTE format('GRANT SELECT ON TABLE %I.%I TO relief360_readonly', tbl.schemaname, tbl.tablename);
            EXECUTE format(
                'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE %I.%I TO relief360_readwrite',
                tbl.schemaname,
                tbl.tablename
            );
        ELSE
            -- RDS extension metadata tables (e.g., rdsadmin-owned spatial_ref_sys): read-only if permitted
            BEGIN
                EXECUTE format('GRANT SELECT ON TABLE %I.%I TO relief360_readonly', tbl.schemaname, tbl.tablename);
                EXECUTE format('GRANT SELECT ON TABLE %I.%I TO relief360_readwrite', tbl.schemaname, tbl.tablename);
            EXCEPTION WHEN insufficient_privilege THEN
                RAISE NOTICE 'Skipping non-grantable extension table %.% (owner: %)',
                    tbl.schemaname, tbl.tablename, tbl.tableowner;
            END;
        END IF;
    END LOOP;

    FOR vw IN
        SELECT schemaname, viewname, viewowner
        FROM pg_views
        WHERE schemaname = 'public'
        ORDER BY viewname
    LOOP
        BEGIN
            EXECUTE format('GRANT SELECT ON TABLE %I.%I TO relief360_readonly', vw.schemaname, vw.viewname);
            EXECUTE format('GRANT SELECT ON TABLE %I.%I TO relief360_readwrite', vw.schemaname, vw.viewname);
        EXCEPTION WHEN insufficient_privilege THEN
            RAISE NOTICE 'Skipping non-grantable view %.% (owner: %)', vw.schemaname, vw.viewname, vw.viewowner;
        END;
    END LOOP;

    FOR seq IN
        SELECT schemaname, sequencename, sequenceowner
        FROM pg_sequences
        WHERE schemaname = 'public'
        ORDER BY sequencename
    LOOP
        IF seq.sequenceowner = 'resqx_admin' THEN
            EXECUTE format('REVOKE ALL ON SEQUENCE %I.%I FROM PUBLIC', seq.schemaname, seq.sequencename);
            EXECUTE format('GRANT SELECT ON SEQUENCE %I.%I TO relief360_readonly', seq.schemaname, seq.sequencename);
            EXECUTE format('GRANT USAGE, SELECT ON SEQUENCE %I.%I TO relief360_readwrite', seq.schemaname, seq.sequencename);
        END IF;
    END LOOP;
END
$$;

