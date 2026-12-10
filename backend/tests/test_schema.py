from sqlalchemy import create_engine, inspect, text

from core import database
from models import models  # noqa: F401  registers the tables on Base.metadata


def test_startup_adds_model_columns_missing_from_an_old_table(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id VARCHAR PRIMARY KEY, spotify_token VARCHAR)"))
    monkeypatch.setattr(database, "engine", engine)

    database.startup_db()
    database.startup_db()  # second run must be a no-op, not an error

    columns = {c["name"] for c in inspect(engine).get_columns("users")}
    assert {c.name for c in models.User.__table__.columns} <= columns
