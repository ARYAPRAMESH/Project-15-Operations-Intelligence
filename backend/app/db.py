import os

from sqlalchemy import URL, create_engine


def database_url():
    if os.getenv("OPS_MODE", "local-synthetic") != "local-synthetic":
        raise RuntimeError("P00 supports only local-synthetic mode")
    return URL.create(
        "postgresql+psycopg", username=os.getenv("PGUSER", "ops"),
        password=os.getenv("PGPASSWORD", "local-demo-only"),
        host=os.getenv("PGHOST", "127.0.0.1"), port=int(os.getenv("PGPORT", "5432")),
        database=os.getenv("PGDATABASE", "ops"),
    )


engine = create_engine(database_url(), pool_pre_ping=True, hide_parameters=True,
                       connect_args={"connect_timeout": 3})
