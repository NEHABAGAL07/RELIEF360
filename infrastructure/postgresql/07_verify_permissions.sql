-- =============================================================================
-- RELIEF360 (RESQ-X) — Phase 2.7: Read-Only Permission Matrix & Leak Verification
-- Target database: resqx | Safe to run anytime (zero writes)
-- =============================================================================

-- 1. Verify developer roles have NO elevated privileges (all privileged flags = false)
SELECT
    rolname,
    rolcanlogin,
    rolinherit,
    rolsuper,
    rolcreatedb,
    rolcreaterole,
    rolreplication,
    rolbypassrls
FROM pg_roles
WHERE rolname IN (
    'resqx_admin',
    'relief360_readonly',
    'relief360_readwrite',
    'resqx_dev1',
    'resqx_dev2',
    'resqx_dev3',
    'resqx_dev4',
    'resqx_dev5'
)
ORDER BY rolname;

-- 2. Verify group role memberships
SELECT
    m.rolname AS developer_account,
    r.rolname AS assigned_group_role
FROM pg_auth_members am
JOIN pg_roles m ON am.member = m.oid
JOIN pg_roles r ON am.roleid = r.oid
WHERE m.rolname IN ('resqx_dev1', 'resqx_dev2', 'resqx_dev3', 'resqx_dev4', 'resqx_dev5')
ORDER BY m.rolname, r.rolname;

-- 3. Confirm existing production table ownership remains intact under resqx_admin
SELECT
    tableowner,
    COUNT(*) AS table_count
FROM pg_tables
WHERE schemaname = 'public'
GROUP BY tableowner
ORDER BY table_count DESC;

-- 4. Detect any unintended PUBLIC grants on database, schema, or domain tables
SELECT
    'database' AS object_type,
    datname AS object_name,
    'CONNECT' AS checked_privilege,
    has_database_privilege('public', datname, 'CONNECT') AS public_has_priv
FROM pg_database
WHERE datname = 'resqx';

SELECT
    table_schema,
    table_name,
    grantee,
    privilege_type
FROM information_schema.table_privileges
WHERE table_schema = 'public'
  AND grantee = 'PUBLIC'
  AND table_name NOT IN (
      'spatial_ref_sys',
      'geography_columns',
      'geometry_columns',
      'raster_columns',
      'raster_overviews'
  )
ORDER BY table_name, privilege_type;

-- 5. Verify effective inherited permission matrix on representative table
SELECT
    u AS account,
    has_database_privilege(u, 'resqx', 'CONNECT') AS can_connect,
    has_schema_privilege(u, 'public', 'USAGE') AS schema_usage,
    has_schema_privilege(u, 'public', 'CREATE') AS schema_create,
    has_table_privilege(u, 'public.disaster_incidents', 'SELECT') AS "SELECT",
    has_table_privilege(u, 'public.disaster_incidents', 'INSERT') AS "INSERT",
    has_table_privilege(u, 'public.disaster_incidents', 'UPDATE') AS "UPDATE",
    has_table_privilege(u, 'public.disaster_incidents', 'DELETE') AS "DELETE",
    has_table_privilege(u, 'public.disaster_incidents', 'TRUNCATE') AS "TRUNCATE"
FROM unnest(ARRAY['resqx_dev1', 'resqx_dev2', 'resqx_dev3', 'resqx_dev4', 'resqx_dev5']) AS u
ORDER BY u;

-- 6. Verify sequence privileges (if any sequences exist in public)
SELECT
    u AS account,
    s.sequence_name,
    has_sequence_privilege(u, format('%I.%I', s.sequence_schema, s.sequence_name), 'USAGE') AS seq_usage,
    has_sequence_privilege(u, format('%I.%I', s.sequence_schema, s.sequence_name), 'SELECT') AS seq_select
FROM information_schema.sequences s
CROSS JOIN unnest(ARRAY['resqx_dev1', 'resqx_dev2', 'resqx_dev3', 'resqx_dev4', 'resqx_dev5']) AS u
WHERE s.sequence_schema = 'public'
ORDER BY s.sequence_name, u;

-- 7. Verify future-table & sequence default privileges for resqx_admin
SELECT
    pg_get_userbyid(defaclrole) AS object_creator_role,
    defaclobjtype AS object_type,
    defaclacl::text AS default_acl
FROM pg_default_acl
WHERE pg_get_userbyid(defaclrole) = 'resqx_admin'
ORDER BY object_type;

