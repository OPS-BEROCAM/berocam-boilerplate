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
from app.tests.utils.user import authentication_token_from_email
from app.tests.utils.utils import get_superuser_token_headers
from app.schemas.empresa import EmpresaCreate
from app.schemas.servicio import ServicioCreate
from app.schemas.zona_geografica import ZonaGeograficaCreate
from app.schemas.recurso import RecursoCreate
from app.schemas.servicio_asignado import ServicioAsignadoCreate, EstadoValidacion, EstadoConfirmacion
from app.crud.empresa import crud_empresa
from app.crud.servicio import crud_servicio
from app.crud.zona_geografica import crud_zona_geografica
from app.crud.recurso import crud_recurso
from app.crud.servicio_asignado import crud_servicio_asignado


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
def superuser_token_headers(client: TestClient) -> dict[str, str]:
    return get_superuser_token_headers(client)


@pytest.fixture(scope="module")
def normal_user_token_headers(client: TestClient, db: Session) -> dict[str, str]:
    return authentication_token_from_email(
        client=client, email=settings.EMAIL_TEST_USER, db=db
    )


@pytest.fixture
def create_empresa(db: Session):
    def _create():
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
        if empresa_id is None:
            empresa = create_empresa()
            empresa_id = empresa.id

        servicio_in = ServicioCreate(
            nombre="Servicio Test",
            descripcion="Descripción de prueba",
            empresa_id=empresa_id
        )

        return crud_servicio.create(db=db, obj_in=servicio_in, empresa_id=empresa_id)
    return _create

@pytest.fixture
def create_zona(db, create_empresa):
    def _create(empresa_id=None):
        if empresa_id is None:
            empresa = create_empresa()
            empresa_id = empresa.id

        zona_in = ZonaGeograficaCreate(
            nombre="Zona Test",
            jornada_inicio=time(8, 0),
            jornada_fin=time(17, 0),
            empresa_id=empresa_id
        )

        return crud_zona_geografica.create(db=db, obj_in=zona_in)
    return _create

@pytest.fixture
def create_recurso(db, create_empresa, create_zona):
    def _create(empresa_id=None, zona_id=None):
        if empresa_id is None:
            empresa = create_empresa()
            empresa_id = empresa.id

        if zona_id is None:
            zona = create_zona(empresa_id=empresa_id)
            zona_id = zona.id

        recurso_in = RecursoCreate(
            nombre="Recurso Test",
            cargo="Técnico",
            empresa_id=empresa.id,
            zona_id=zona.id
        )
        return crud_recurso.create(db=db, obj_in=recurso_in)
    return _create

@pytest.fixture
def create_servicio_asignado(db, create_servicio, create_recurso, create_zona):
    def _create():
        servicio = create_servicio()
        recurso = create_recurso()
        zona = create_zona()
        asignado_in = ServicioAsignadoCreate(
            servicio_id=servicio.id,
            recurso_id=recurso.id,
            zona_id=zona.id,
            fecha=date.today(),
            hora_inicio=time(9, 0),
            duracion_total=120,
            estado_validacion=EstadoValidacion.valido,
            estado_confirmacion=EstadoConfirmacion.pendiente
        )
        return crud_servicio_asignado.create(db=db, obj_in=asignado_in)
    return _create