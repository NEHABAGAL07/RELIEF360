import os
import sys
from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)


def test_alembic_linear_history_and_head():
    cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND_DIR, "alembic"))
    script = ScriptDirectory.from_config(cfg)

    heads = script.get_heads()
    assert heads == ["0005_production_schema"]

    bases = script.get_bases()
    assert bases == ["0001_initial_schema"]

    revisions = [rev.revision for rev in script.walk_revisions("base", "heads")]
    assert revisions == [
        "0005_production_schema",
        "0004_copilot2",
        "0003_satellite_downloads",
        "0002_backend_extensions",
        "0001_initial_schema",
    ]


def test_migration_0002_guards_optional_pgvector():
    path = os.path.join(BACKEND_DIR, "alembic", "versions", "0002_complete_backend_capabilities.py")
    src = open(path, encoding="utf-8").read()
    assert "pg_available_extensions" in src
