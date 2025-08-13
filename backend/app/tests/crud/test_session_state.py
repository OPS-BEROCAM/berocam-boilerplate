# tests/test_session_state_crud.py
"""
Pruebas del CRUD de snapshots de estado (LangGraph) con SQLAlchemy 2.x y pytest.

Qué cubre:
- upsert/get/update/delete del snapshot (dict <-> JSON).
- Recorte del historial corto en el snapshot (messages).
- Conservación de metadatos (empresa_id, user_id, canal, lang).
- Comportamiento cuando NO hay soporte de rowversion (levanta NotImplementedError).

No requiere SQL Server:
- Se usa SQLite en memoria + un modelo de pruebas con GUID (TypeDecorator) para UUID.
- No se testea la concurrencia real por ROWVERSION (es propia de SQL Server).
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Optional

import pytest
from sqlalchemy import DateTime, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.types import TypeDecorator, CHAR

# ---- GUID para SQLite (adapta uuid.UUID <-> str(36)) ----
class GUID(TypeDecorator):
    """Tipo portable para UUID en SQLite (almacena como CHAR(36))."""
    impl = CHAR(36)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, uuid.UUID):
            return str(value)
        return str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return uuid.UUID(value)


# ---- Modelo de pruebas (compatible con el CRUD real) ----
class TestingBase(DeclarativeBase):
    __test__ = False  # evita que pytest la trate como test class
    pass


class TestingSessionState(TestingBase):
    """
    Versión SQLite-safe del modelo SessionState de producción.
    - session_id / empresa_id / user_id como UUID reales (via GUID).
    - sin ROWVERSION (para estas pruebas no es necesario).
    - mismos nombres de columnas que el modelo real.
    """
    __test__ = False  # evita que pytest la trate como test class
    __tablename__ = "sesiones"

    session_id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True)
    empresa_id: Mapped[Optional[uuid.UUID]] = mapped_column(GUID(), nullable=True)
    user_id:    Mapped[Optional[uuid.UUID]] = mapped_column(GUID(), nullable=True)
    canal:      Mapped[Optional[str]]       = mapped_column(String(30), nullable=True)
    lang:       Mapped[Optional[str]]       = mapped_column(String(10), default="es")

    state_json: Mapped[str] = mapped_column(Text, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ---- Imports de tu app real ----
from app.crud.session_state import SessionStateCRUD
from app.schemas.session_state import SessionStateCreate, SessionStateUpdate


# =======================
# Fixtures BD y CRUD
# =======================

@pytest.fixture(scope="session")
def engine():
    eng = create_engine("sqlite+pysqlite:///:memory:", future=True)
    TestingBase.metadata.create_all(eng)
    return eng


@pytest.fixture()
def db(engine):
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    with SessionLocal() as s:
        yield s


@pytest.fixture()
def crud():
    # Instanciamos el CRUD apuntando al modelo de pruebas
    return SessionStateCRUD(model=TestingSessionState, max_messages=20)


# =======================
# Helpers
# =======================

def make_state_with_messages(n: int) -> dict:
    return {
        "messages": [
            {"role": "user", "content": f"m{i}", "ts": "2025-01-01T00:00:00Z", "channel": "whatsapp"}
            for i in range(n)
        ],
        "session": {"channel": "whatsapp", "lang": "es"},
        "flow": {"phase": "inicio", "slots": {}},
    }


# =======================
# Tests
# =======================

def test_upsert_insert_and_get_roundtrip(db, crud):
    session_id = uuid.uuid4()
    empresa_id = uuid.uuid4()
    user_id = uuid.uuid4()

    initial_state = {"messages": [], "session": {"channel": "whatsapp", "lang": "es"}, "flow": {"phase": "inicio", "slots": {}}}

    data = SessionStateCreate(
        session_id=session_id,
        empresa_id=empresa_id,
        user_id=user_id,
        canal="whatsapp",
        lang="es",
        state=initial_state,
    )

    # upsert (insert)
    crud.upsert_state(db, data)

    # get
    got = crud.get_state(db, session_id=session_id)
    assert isinstance(got, dict)
    assert got["flow"]["phase"] == "inicio"
    assert got["session"]["channel"] == "whatsapp"

    # y los metadatos están en la tabla
    row = db.execute(
        select(TestingSessionState).where(TestingSessionState.session_id == session_id)
    ).scalar_one()
    assert row.canal == "whatsapp"
    assert row.lang == "es"
    assert row.empresa_id == empresa_id
    assert row.user_id == user_id


def test_upsert_update_overwrites_state_and_updates_meta(db, crud):
    sid = uuid.uuid4()
    eid = uuid.uuid4()
    uid = uuid.uuid4()

    # insert
    crud.upsert_state(
        db,
        SessionStateCreate(
            session_id=sid,
            empresa_id=eid,
            user_id=uid,
            canal="whatsapp",
            lang="es",
            state={"messages": [], "session": {"channel": "whatsapp"}, "flow": {"phase": "inicio", "slots": {}}},
        ),
    )

    # update: añadimos un mensaje y metemos mismo meta (puede cambiar lang si quieres)
    crud.upsert_state(
        db,
        SessionStateCreate(
            session_id=sid,
            empresa_id=eid,
            user_id=uid,
            canal="whatsapp",
            lang="es",
            state={"messages": [{"role": "assistant", "content": "hola", "ts": "2025-01-01", "channel": "whatsapp"}],
                   "session": {"channel": "whatsapp", "lang": "es"},
                   "flow": {"phase": "inicio", "slots": {}}}
        ),
    )

    row = db.execute(select(TestingSessionState).where(TestingSessionState.session_id == sid)).scalar_one()
    data = json.loads(row.state_json)
    assert data["messages"][-1]["role"] == "assistant"
    assert data["messages"][-1]["content"] == "hola"


def test_update_state_replaces_or_creates(db, crud):
    sid = uuid.uuid4()

    # reemplaza creando si no existe
    new_state = {"messages": [{"role": "assistant", "content": "nuevo", "ts": "y", "channel": "whatsapp"}],
                 "session": {"channel": "whatsapp"}, "flow": {"phase": "otra", "slots": {}}}
    crud.update_state(db, session_id=sid, patch=SessionStateUpdate(state=new_state))

    got = crud.get_state(db, session_id=sid)
    assert got["flow"]["phase"] == "otra"
    assert got["messages"][-1]["content"] == "nuevo"

    # reemplazo sobre existente
    newer_state = {"messages": [], "session": {"channel": "web"}, "flow": {"phase": "inicio", "slots": {}}}
    crud.update_state(db, session_id=sid, patch=SessionStateUpdate(state=newer_state))
    got2 = crud.get_state(db, session_id=sid)
    assert got2["session"]["channel"] == "web"
    assert got2["messages"] == []


def test_delete_state(db, crud):
    sid = uuid.uuid4()
    crud.upsert_state(
        db,
        SessionStateCreate(session_id=sid, state={"messages": [], "session": {"channel": "whatsapp"}, "flow": {"phase": "inicio", "slots": {}}})
    )
    assert crud.delete_state(db, session_id=sid) is True
    assert crud.get_state(db, session_id=sid) is None
    # segunda vez no existe
    assert crud.delete_state(db, session_id=sid) is False


def test_messages_are_trimmed_in_snapshot(db, crud):
    sid = uuid.uuid4()
    state = make_state_with_messages(30)  # 30 mensajes

    crud.upsert_state(
        db,
        SessionStateCreate(session_id=sid, state=state)
    )

    got = crud.get_state(db, session_id=sid)
    assert len(got["messages"]) == 20  # por defecto max_messages=20
    assert got["messages"][0]["content"] == "m10"
    assert got["messages"][-1]["content"] == "m29"


def test_rowversion_methods_raise_without_rowver_column(db):
    """
    El modelo de pruebas no define `row_ver`.
    Los métodos de concurrencia deben avisar claramente.
    """
    sid = uuid.uuid4()
    crud_no_rowver = SessionStateCRUD(model=TestingSessionState)

    with pytest.raises(NotImplementedError):
        crud_no_rowver.get_state_with_rowver(db, session_id=sid)

    with pytest.raises(NotImplementedError):
        crud_no_rowver.save_state_if_rowver_matches(db, session_id=sid, state={}, expected_rowver=b"xxx")
