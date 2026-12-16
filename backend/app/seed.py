from sqlalchemy import text

from app.db import engine


def seed():
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO p00_offering(id, name) VALUES ('identity', 'Identity Access'), "
            "('developer', 'Developer Platforms') ON CONFLICT (id) DO NOTHING"
        ))
        connection.execute(text(
            "INSERT INTO p00_work_item(id, offering_id, kind, state) VALUES "
            "('SYN-INC-101','identity','incident','open'), ('SYN-CSE-201','identity','case','open'), "
            "('SYN-INC-102','developer','incident','closed'), ('SYN-CSE-202','developer','case','open') "
            "ON CONFLICT (id) DO NOTHING"
        ))
        connection.execute(text(
            "INSERT INTO p00_job(id, kind, status) VALUES ('p00-probe','probe','queued') "
            "ON CONFLICT (id) DO NOTHING"
        ))


if __name__ == "__main__":
    seed()
