-- =============================================================================
-- RELIEF360 (RESQ-X) — Phase 2.4: Assign Group Roles to Developer Accounts
-- Mapping:
--   * resqx_dev1 -> relief360_readwrite
--   * resqx_dev2 -> relief360_readonly
--   * resqx_dev3 -> relief360_readonly
--   * resqx_dev4 -> relief360_readonly
--   * resqx_dev5 -> relief360_readonly
-- Owner (resqx_admin) retains all existing administrative privileges.
-- =============================================================================

\set ON_ERROR_STOP on

REVOKE relief360_readonly FROM resqx_dev1;
GRANT relief360_readwrite TO resqx_dev1;

REVOKE relief360_readwrite FROM resqx_dev2, resqx_dev3, resqx_dev4, resqx_dev5;
GRANT relief360_readonly TO resqx_dev2, resqx_dev3, resqx_dev4, resqx_dev5;

