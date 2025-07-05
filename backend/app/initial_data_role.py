import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.role import Role
from app.core.db import engine  # asegúrate de que este engine es de SQLAlchemy


def init_roles():
    role_names = ["admin", "cliente", "operador"]

    with Session(engine) as session:
        for name in role_names:
            stmt = select(Role).where(Role.name == name)
            existing = session.execute(stmt).scalars().first()

            if not existing:
                role = Role(name=name)
                session.add(role)

        session.commit()


if __name__ == "__main__":
    init_roles()
    print("Roles creados correctamente.")

