"""Migration smoke test: `alembic upgrade head` creates the expected schema.

Uses TEST_DATABASE_URL when set; otherwise starts a throwaway local PostgreSQL
cluster (initdb/pg_ctl must be on PATH) and removes it afterwards.

Requirements: 6.1, 6.2, 6.3, 6.6
"""
import os
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def database_url():
    explicit = os.environ.get("TEST_DATABASE_URL")
    if explicit:
        yield explicit
        return
    if not (shutil.which("initdb") and shutil.which("pg_ctl")):
        pytest.skip("PostgreSQL binaries not available and TEST_DATABASE_URL not set")
    tmp = tempfile.mkdtemp(prefix="pg_migration_test_")
    data = os.path.join(tmp, "data")
    port = _free_port()
    subprocess.run(
        ["initdb", "-D", data, "-U", "postgres", "--auth=trust", "-E", "UTF8"],
        check=True, capture_output=True,
    )
    subprocess.run(
        ["pg_ctl", "-D", data, "-w", "-l", os.path.join(tmp, "log"),
         "-o", f"-p {port} -k {tmp} -c listen_addresses=127.0.0.1", "start"],
        check=True, capture_output=True,
    )
    try:
        yield f"postgresql+psycopg://postgres@127.0.0.1:{port}/postgres"
    finally:
        subprocess.run(["pg_ctl", "-D", data, "-m", "immediate", "stop"],
                       capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope="module")
def engine(database_url):
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    eng = create_engine(database_url)
    yield eng
    eng.dispose()


def _columns(engine, table):
    return {c["name"]: c for c in inspect(engine).get_columns(table)}


def test_tables_exist(engine):
    assert {"profile", "profile_photo", "user_account"} <= set(inspect(engine).get_table_names())


def test_profile_columns(engine):
    cols = _columns(engine, "profile")
    assert {
        "id", "name", "description", "height", "location", "price",
        "cover_photo_url", "phone", "active", "created_at", "updated_at",
    } <= set(cols)
    assert cols["price"]["nullable"] is True
    assert cols["phone"]["nullable"] is False


def test_profile_photo_columns_and_cascade_fk(engine):
    assert {"id", "profile_id", "url", "position"} <= set(_columns(engine, "profile_photo"))
    fks = inspect(engine).get_foreign_keys("profile_photo")
    assert any(
        fk["referred_table"] == "profile"
        and fk["constrained_columns"] == ["profile_id"]
        and fk["options"].get("ondelete", "").upper() == "CASCADE"
        for fk in fks
    )


def test_user_account_columns(engine):
    assert {"id", "username", "password_hash"} <= set(_columns(engine, "user_account"))


def test_username_is_unique(engine):
    insp = inspect(engine)
    unique_cols = [u["column_names"] for u in insp.get_unique_constraints("user_account")]
    unique_cols += [i["column_names"] for i in insp.get_indexes("user_account") if i["unique"]]
    assert ["username"] in unique_cols

    insert = "INSERT INTO user_account (username, password_hash) VALUES ('dup', 'x')"
    from sqlalchemy import text
    with engine.begin() as conn:
        conn.execute(text(insert))
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(text(insert))
