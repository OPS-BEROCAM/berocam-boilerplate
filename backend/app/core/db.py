from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import User
from app.schemas import UserCreate
from app import crud

# Crear el engine de SQLAlchemy (modo síncrono)
engine = create_engine(
    str(settings.SQLALCHEMY_DATABASE_URI),
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    pool_timeout=30,
    pool_recycle=1800,
    future=True,
)


def init_db(session: Session) -> None:
    """
    Inicializa la base de datos creando el superusuario si no existe.
    Las tablas deben crearse previamente mediante migraciones Alembic.
    """

    stmt = select(User).where(User.email == settings.FIRST_SUPERUSER)
    user = session.execute(stmt).scalar_one_or_none()

    if not user:
        user_in = UserCreate(
            email=settings.FIRST_SUPERUSER,
            password=settings.FIRST_SUPERUSER_PASSWORD,
            is_superuser=True,
        )
        user = crud.create_user(session=session, user_create=user_in, empresa_id=None)  # Asumiendo que empresa_id no es necesario aquí


from sqlalchemy.orm import sessionmaker

# Motor ya definido previamente en tu archivo
#from app.core.db import engine  # solo si estás en otro archivo, no lo pongas si ya estás en `db.py`

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)