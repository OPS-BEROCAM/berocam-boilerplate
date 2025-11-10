
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List
from sqlalchemy.exc import SQLAlchemyError,IntegrityError
from app.utils.phone  import normalize_phone_for_storage

from app.utils.phone import (
    normalize_phone_for_storage,
    PhoneNumberError,
)

from app.api.deps import get_empresa_actual, get_db
from app.models.empresa import Empresa
from app.schemas.cliente import (
    ClienteCreate,
    ClienteOut,
    ClienteUpdate,
    ClienteConContactoCreate,
)
from app.schemas.contacto import ContactoCreate
from app.crud.cliente import crud_cliente
from app.crud.contacto import crud_contacto

router = APIRouter(prefix="/clientes", tags=["clientes"])


@router.get("/", response_model=List[ClienteOut])
def listar_clientes(
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    return crud_cliente.get_all(db, empresa.id)


@router.get("/documento/{numero_documento}", response_model=ClienteOut)
def obtener_cliente_by_doc(
    numero_documento: str,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cliente = crud_cliente.get_by_doc(db, numero_documento, empresa.id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return cliente


@router.get("/{cliente_id}", response_model=ClienteOut)
def obtener_cliente(
    cliente_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cliente = crud_cliente.get(db, cliente_id, empresa.id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return cliente


@router.post("/", response_model=ClienteOut)
def crear_cliente(
    cliente_in: ClienteCreate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    # Verificación por documento
    existente = crud_cliente.get_by_doc(db, cliente_in.numero_documento, empresa.id)
    if existente:
        raise HTTPException(
            status_code=409,
            detail="Ya existe un cliente con ese documento",
        )

    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")

    # --- TELÉFONO: normalizar / validar con tus helpers ---
    if cliente_in.telefono is not None:
        try:
            cliente_in.telefono = normalize_phone_for_storage(
                cliente_in.telefono,
                default_region="DO",  # o empresa.pais si algún día lo tienes
            )
        except PhoneNumberError:
            # devolvemos 422 con formato "tipo FastAPI" para enganchar en el front
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=[
                    {
                        "loc": ["body", "telefono"],
                        "msg": "PHONE_INVALID",
                        "type": "value_error.phone",
                    }
                ],
            )

    return crud_cliente.create(db, cliente_in, empresa.id)

 
@router.put("/{cliente_id}", response_model=ClienteOut)
def actualizar_cliente(
    cliente_id: UUID,
    cliente_in: ClienteUpdate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cliente = crud_cliente.get(db, cliente_id, empresa.id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")

    # --- NORMALIZACIÓN LIGERA: TRIM y "" -> None, PERO **NO** BORRAR POR factura_oficial ---
    def _none_if_blank(v):
        if v is None:
            return None
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

    incoming = cliente_in.model_dump(exclude_unset=True)
    for campo, valor in incoming.items():
        if isinstance(valor, str) or valor is None:
            setattr(cliente_in, campo, _none_if_blank(valor))

    # >>> OJO: ya NO hacemos:
    # if not cliente_in.factura_oficial:
    #     cliente_in.tipo_documento = None
    #     cliente_in.numero_documento = None
    # Queremos permitir guardar identificadores aunque no facture.
        # --- TELÉFONO: solo si viene en el payload ---
    if "telefono" in incoming:
        try:
            cliente_in.telefono = normalize_phone_for_storage(
                cliente_in.telefono,
                default_region="DO",
            )
        except PhoneNumberError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=[
                    {
                        "loc": ["body", "telefono"],
                        "msg": "PHONE_INVALID",
                        "type": "value_error.phone",
                    }
                ],
            )
        
    # --- DUPLICADOS: solo si viene numero_documento (no nulo/ vacío) ---
    if cliente_in.numero_documento:
        existente = crud_cliente.get_by_doc(
            db,
            cliente_in.numero_documento,
            empresa.id,
            getattr(cliente_in, "tipo_documento", None),
        )
        if existente and existente.id != cliente.id:
            raise HTTPException(
                status_code=409,
                detail="Ya existe un cliente con ese documento",
            )

    # --- Persistir usando tu CRUD ---
    try:
        actualizado = crud_cliente.update(db, db_obj=cliente, cliente_in=cliente_in)
    except IntegrityError as e:
        db.rollback()
        s = str(getattr(e, "orig", e))
        if "2627" in s or "2601" in s or "UNIQUE KEY" in s.upper():
            raise HTTPException(status_code=409, detail="Ya existe un cliente con ese documento")
        raise

    return actualizado

@router.delete("/{cliente_id}", status_code=204)
def eliminar_cliente(
    cliente_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cliente = crud_cliente.get(db, cliente_id, empresa.id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    crud_cliente.remove(db, cliente)
    # FastAPI devolverá 204 por el decorador
    return None


@router.get("/usuario/{user_id}", response_model=List[ClienteOut])
def obtener_clientes_por_usuario(
    user_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    # Compatibilidad con ambos nombres de método en el CRUD
    if hasattr(crud_cliente, "get_multi_by_user_id"):
        return crud_cliente.get_multi_by_user_id(db, user_id, empresa.id)
    return crud_cliente.get_by_user_id(db, user_id, empresa.id)


@router.post("/crear_con_contacto", response_model=ClienteOut, status_code=status.HTTP_201_CREATED)
def crear_cliente_con_contacto(
    datos: ClienteConContactoCreate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    try:
        # Verificación por documento
        existente = crud_cliente.get_by_doc(db, datos.numero_documento, empresa.id)
        if existente:
            raise HTTPException(status_code=409, detail="Ya existe un cliente con ese documento")


                # --- TELÉFONO: normalizar antes de crear ClienteCreate ---
        telefono_normalizado = None
        if datos.telefono is not None:  # si el schema ClienteConContactoCreate lo incluye
            try:
                telefono_normalizado = normalize_phone_for_storage(datos.telefono)
            except PhoneNumberError:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=[
                        {
                            "loc": ["body", "telefono"],
                            "msg": "PHONE_INVALID",
                            "type": "value_error.phone",
                        }
                    ],
                )

        # Crear cliente
        datos_sin_user = datos.model_dump(exclude={"user_id"})
        
        if "telefono" in datos_sin_user:
            datos_sin_user["telefono"] = telefono_normalizado

        cliente_in = ClienteCreate(**datos_sin_user)
        cliente = crud_cliente.create(db, cliente_in, empresa.id)

        # Crear contacto principal a partir de user_id
        contacto_data = ContactoCreate(
            cliente_id=cliente.id,
            user_id=datos.user_id,
            principal=True,
        )
        crud_contacto.create_contacto(db, contacto_data)

        db.commit()
        return cliente

    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail="Error al crear cliente y contacto: " + str(e))


@router.delete("/{cliente_id}/contacto/{contacto_id}", status_code=204)
def quitar_contacto_de_cliente(
    cliente_id: UUID,
    contacto_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cliente = crud_cliente.get(db, cliente_id, empresa.id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")

    contacto = crud_contacto.get_contacto(db, contacto_id)
    if not contacto or contacto.cliente_id != cliente_id:
        raise HTTPException(status_code=404, detail="Contacto no asociado a este cliente")

    crud_contacto.delete_contacto(db, contacto)
    if getattr(contacto, "principal", False):
        # Baja lógica del cliente si tu CRUD lo implementa
        crud_cliente.dar_de_baja(db, cliente)

    db.commit()
    return None
