from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete
from uuid import uuid4
from datetime import time, date

from app.core.config import settings
from app.core.db import engine, init_db
from app.main import app
from app.models import Item, Contacto, User, UsuarioCanal, ChatSession, ChatMessage, OrdenServicio, DetalleOrdenServicio
from app.models.empresa import Empresa
from app.models.servicio import Servicio
from app.models.zona_geografica import ZonaGeografica
from app.models.servicio_asignado import ServicioAsignado
from app.tests.utils.user import authentication_token_from_email
from app.schemas.empresa import EmpresaCreate
from app.schemas.servicio import ServicioCreate
from app.schemas.zona_geografica import ZonaGeograficaCreate
from app.schemas.recurso import RecursoCreate
from app.schemas.tipo_servicio_recurso import TipoServicioRecursoCreate
from app.schemas.servicio_asignado import ServicioAsignadoCreate, EstadoValidacion, EstadoConfirmacion
from app.schemas.user import UserCreate
from app.crud.empresa import crud_empresa
from app.crud.servicio import crud_servicio
from app.crud.zona_geografica import crud_zona_geografica
from app.crud.recurso import crud_recurso
from app.crud.servicio_asignado import crud_servicio_asignado
from app.crud.tipo_servicio_recurso import crud_tipo_servicio_recurso
from app import crud



@pytest.fixture(scope="session", autouse=True)
def db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        init_db(session)
        yield session

        # # Cleanup after tests
        # session.execute(delete(DetalleOrdenServicio))
        # session.execute(delete(OrdenServicio))
        # session.execute(delete(ChatMessage))
        # session.execute(delete(ChatSession))
        # session.execute(delete(UsuarioCanal))
        # session.execute(delete(Item))
        # session.execute(delete(Contacto))
        # session.execute(delete(User))

        # session.commit()


@pytest.fixture(scope="module")
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def admin_token_headers(client: TestClient, db: Session) -> tuple[dict[str, str], str]:
    # 1. Crear empresa
    empresa_in = EmpresaCreate(
        nombre="Empresa Test",
        dominio=f"test-{uuid4()}",
        email_contacto="admin@test.com",
    )
    empresa = crud_empresa.create(db, empresa_in)

    # 2. Crear usuario asociado a empresa
    email = "admin@test.com"
    password = "admin1234"
    user_in = UserCreate(email=email, password=password)
    crud.user.create_user(session=db, user_create=user_in, empresa_id=empresa.id)

    # 3. Autenticarse y devolver token + dominio
    token = authentication_token_from_email(
        client=client, email=email, password=password, dominio=empresa.dominio
    )
    return token, empresa.dominio


@pytest.fixture(scope="module")
def operador_token_headers(client: TestClient, db: Session, create_empresa) -> dict[str, str]:
    empresa = create_empresa()
    email = "operador@test.com"
    password = "operador1234"

    user_in = UserCreate(email=email, password=password)
    crud.user.create_user(session=db, user_create=user_in, empresa_id=empresa.id)

    return authentication_token_from_email(
        client=client, email=email, password=password, dominio=empresa.dominio
    )


@pytest.fixture(scope="module")
def cliente_token_headers(client: TestClient, db: Session, create_empresa) -> dict[str, str]:
    empresa = create_empresa()
    email = "cliente@test.com"
    password = "cliente1234"

    user_in = UserCreate(email=email, password=password)
    crud.user.create_user(session=db, user_create=user_in, empresa_id=empresa.id)

    return authentication_token_from_email(
        client=client, email=email, password=password, dominio=empresa.dominio
    )


@pytest.fixture
def create_empresa(db: Session):
    def _create():
        db.rollback()  # Ensure a clean state for each test
        empresa_in = EmpresaCreate(
            nombre="Empresa Test",
            dominio=f"test-{uuid4()}",
            email_contacto="test@empresa.com",
            telefono=None,
            logo_url=None,
            color_primario=None,
            restricciones_generales_cobertura=None,
            whatsapp_phone_number_id=None,
            whatsapp_business_account_id=None,
            whatsapp_access_token=None,
            facebook_page_id=None,
            facebook_access_token=None,
            instagram_account_id=None,
            instagram_access_token=None,
        )
        return crud_empresa.create(db, empresa_in)
    return _create

@pytest.fixture
def create_servicio(db, create_empresa):
    def _create(empresa_id=None):
        # Crear empresa si no se proporciona
        if empresa_id is None:
            empresa = create_empresa()
            empresa_id = empresa.id

        servicio_in = ServicioCreate(
            nombre="Servicio Test",
            descripcion="Descripción de prueba",
            empresa_id=empresa_id,
        )

        return crud_servicio.create(db=db, obj_in=servicio_in, empresa_id=empresa_id)

    return _create


@pytest.fixture
def create_zona(db, create_empresa):
    def _create(empresa_id=None):
        # Crear empresa si no se proporciona
        if empresa_id is None:
            empresa = create_empresa()
            empresa_id = empresa.id

        zona_in = ZonaGeograficaCreate(
            nombre="Zona Test",
            jornada_inicio=time(8, 0),
            jornada_fin=time(17, 0),
            empresa_id=empresa_id,
        )

        return crud_zona_geografica.create(db=db, obj_in=zona_in, empresa_id=empresa_id)

    return _create

@pytest.fixture
def create_recurso(db, create_empresa, create_zona):
    def _create(empresa_id=None, zona_id=None):
        # Crear empresa si no se pasa
        if empresa_id is None:
            empresa = create_empresa()
            empresa_id = empresa.id

        # Crear zona si no se pasa
        if zona_id is None:
            zona = create_zona(empresa_id=empresa_id)
            zona_id = zona.id

        recurso_in = RecursoCreate(
            nombre="Recurso Test",
            tipo_recurso="tecnico",
            zona_id=zona_id,
            periodo_inicio=date(2025, 1, 1),
            periodo_fin=date(2025, 12, 31)
        )

        return crud_recurso.create(db=db, obj_in=recurso_in, empresa_id=empresa_id)
    return _create

@pytest.fixture
def create_servicio_asignado(db: Session, create_empresa, create_zona, create_servicio):
    def _create(
        empresa_id=None,
        zona_id=None,
        tipo_servicio_id=None,
        fecha=date(2025, 9, 1),
        hora_inicio=time(9, 0),
        duracion_total=120,
    ):
        # 1) Empresa
        empresa = db.get(Empresa, empresa_id) if empresa_id else create_empresa()

        # 2) Zona (si no la pasan, crear una para esa empresa)
        zona = db.get(ZonaGeografica, zona_id) if zona_id else create_zona(empresa_id=empresa.id)

        # 3) Tipo de servicio (si no lo pasan, crear uno para esa empresa)
        servicio = db.get(Servicio, tipo_servicio_id) if tipo_servicio_id else create_servicio(empresa_id=empresa.id)

        # 4) Build del schema (sin empresa_id)
        asignacion_in = ServicioAsignadoCreate(
            zona_id=zona.id,
            tipo_servicio_id=servicio.id,
            fecha=fecha,
            hora_inicio=hora_inicio,
            duracion_total=duracion_total,
            estado_validacion=EstadoValidacion.valido,
            estado_confirmacion=EstadoConfirmacion.pendiente,
        )

        # 5) Crear vía CRUD inyectando empresa_id
        asignacion = crud.crud_servicio_asignado.create(
            db=db,
            obj_in=asignacion_in,
            empresa_id=empresa.id
        )
        return asignacion

    return _create


@pytest.fixture
def create_tipo_servicio_recurso(db, create_empresa, create_servicio):
    def _create(empresa_id=None):
        if empresa_id is None:
            empresa = create_empresa()
            empresa_id = empresa.id

        servicio = create_servicio(empresa_id=empresa_id)

        req_in = TipoServicioRecursoCreate(
            tipo_servicio_id=servicio.id,
            tipo_recurso="tecnico",
            cantidad=1,
            duracion=60,
            buffer=0,
        )
        return crud_tipo_servicio_recurso.create(db, obj_in=req_in)
    return _create