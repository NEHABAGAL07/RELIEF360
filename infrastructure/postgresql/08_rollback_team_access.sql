-- =============================================================================
-- RELIEF360 (RESQ-X) — Phase 2.8: Safe Rollback of Team Database Access
-- Target database: resqx | Execute connected to 'resqx' as: resqx_admin
--
-- Safety guarantees:
--   * ONLY removes newly introduced group roles & resqx_dev1..5 accounts.
--   * NEVER drops production tables, schemas, sequences, resqx_admin, or data.
--   * Aborts with an error if any developer role owns objects (requires manual
--     review instead of DROP OWNED BY / CASCADE).
-- =============================================================================

\set ON_ERROR_STOP on

DO $$
BEGIN
    IF current_database() <> 'resqx' THEN
        RAISE EXCEPTION 'Refusing rollback: connected to database "%", expected "resqx".', current_database();
    END IF;
END
$$;

-- 1. Check whether any team role owns tables, views, sequences, or schemas
DO $$
DECLARE
    dep_count INTEGER;
BEGIN
    SELECT COUNT(*) INTO dep_count
    FROM pg_class c
    JOIN pg_roles r ON c.relowner = r.oid
    WHERE r.rolname IN (
        'relief360_readonly', 'relief360_readwrite',
        'resqx_dev1', 'resqx_dev2', 'resqx_dev3', 'resqx_dev4', 'resqx_dev5'
    );
    IF dep_count > 0 THEN
        RAISE EXCEPTION 'Rollback aborted: % relation(s) owned by team roles. Inspect pg_class before dropping.', dep_count;
    END IF;
END
$$;

-- 2. Reverse default privileges for future objects created by resqx_admin
ALTER DEFAULT PRIVILEGES FOR ROLE resqx_admin IN SCHEMA public
    REVOKE ALL ON TABLES FROM relief360_readonly, relief360_readwrite;
ALTER DEFAULT PRIVILEGES FOR ROLE resqx_admin IN SCHEMA public
    REVOKE ALL ON SEQUENCES FROM relief360_readonly, relief360_readwrite;

-- 3. Revoke existing object, schema, and database privileges from team group roles
DO $$
DECLARE
    tbl RECORD;
    vw RECORD;
    seq RECORD;
BEGIN
    FOR tbl IN SELECT schemaname, tablename, tableowner FROM pg_tables WHERE schemaname = 'public' LOOP
        IF tbl.tableowner = 'resqx_admin' THEN
            EXECUTE format('REVOKE ALL ON TABLE %I.%I FROM relief360_readonly, relief360_readwrite', tbl.schemaname, tbl.tablename);
        END IF;
    END LOOP;

    FOR vw IN SELECT schemaname, viewname FROM pg_views WHERE schemaname = 'public' LOOP
        BEGIN
            EXECUTE format('REVOKE ALL ON TABLE %I.%I FROM relief360_readonly, relief360_readwrite', vw.schemaname, vw.viewname);
        EXCEPTION WHEN insufficient_privilege THEN NULL;
        END;
    END LOOP;

    FOR seq IN SELECT schemaname, sequencename, sequenceowner FROM pg_sequences WHERE schemaname = 'public' LOOP
        IF seq.sequenceowner = 'resqx_admin' THEN
            EXECUTE format('REVOKE ALL ON SEQUENCE %I.%I FROM relief360_readonly, relief360_readwrite', seq.schemaname, seq.sequencename);
        END IF;
    END LOOP;
END
$$;

REVOKE ALL ON SCHEMA public FROM relief360_readonly, relief360_readwrite;
REVOKE ALL ON DATABASE resqx FROM relief360_readonly, relief360_readwrite;

-- 4. Revoke memberships and drop developer & group roles cleanly (only if they exist)
DO $$
DECLARE
    rname TEXT;
BEGIN
    FOREACH rname IN ARRAY ARRAY[
        'resqx_dev1', 'resqx_dev2', 'resqx_dev3', 'resqx_dev4', 'resqx_dev5',
        'relief360_readonly', 'relief360_readwrite'
    ] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = rname) THEN
            EXECUTE format('DROP ROLE %I', rname);
            RAISE NOTICE 'Dropped role: %', rname;
        END IF;
    END LOOP;
END
$$;

