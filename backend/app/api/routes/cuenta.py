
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
from app.schemas.cuenta import (
    CuentaCreate,
    CuentaOut,
    CuentaUpdate,
    CuentaConContactoCreate,
)
from app.schemas.contacto import ContactoCreate
from app.crud.cuenta import crud_cuenta
from app.crud.contacto import crud_contacto

# Rutas principales de cuentas de facturación
router = APIRouter(prefix="/cuentas", tags=["cuentas"])


@router.get("/", response_model=List[CuentaOut])
def listar_cuentas(
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    return crud_cuenta.get_all(db, empresa.id)


@router.get("/documento/{numero_documento}", response_model=CuentaOut)
def obtener_cuenta_by_doc(
    numero_documento: str,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cuenta = crud_cuenta.get_by_doc(db, numero_documento, empresa.id)
    if not cuenta:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")
    return cuenta


@router.get("/{cuenta_id}", response_model=CuentaOut)
def obtener_cuenta(
    cuenta_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cuenta = crud_cuenta.get(db, cuenta_id, empresa.id)
    if not cuenta:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")
    return cuenta


@router.post("/", response_model=CuentaOut)
def crear_cuenta(
    cuenta_in: CuentaCreate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    # Verificación por documento
    existente = crud_cuenta.get_by_doc(db, cuenta_in.numero_documento, empresa.id)
    if existente:
        raise HTTPException(
            status_code=409,
            detail="Ya existe una cuenta con ese documento",
        )

    if not empresa:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")

    # --- TELÉFONO: normalizar / validar con tus helpers ---
    if cuenta_in.telefono is not None:
        try:
            cuenta_in.telefono = normalize_phone_for_storage(
                cuenta_in.telefono,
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

    return crud_cuenta.create(db, cuenta_in, empresa.id)

 
@router.put("/{cuenta_id}", response_model=CuentaOut)
def actualizar_cuenta(
    cuenta_id: UUID,
    cuenta_in: CuentaUpdate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cuenta = crud_cuenta.get(db, cuenta_id, empresa.id)
    if not cuenta:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")

    # --- NORMALIZACIÓN LIGERA: TRIM y "" -> None, PERO **NO** BORRAR POR factura_oficial ---
    def _none_if_blank(v):
        if v is None:
            return None
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

    incoming = cuenta_in.model_dump(exclude_unset=True)
    for campo, valor in incoming.items():
        if isinstance(valor, str) or valor is None:
            setattr(cuenta_in, campo, _none_if_blank(valor))

    # >>> OJO: ya NO hacemos:
    # if not cuenta_in.factura_oficial:
    #     cuenta_in.tipo_documento = None
    #     cuenta_in.numero_documento = None
    # Queremos permitir guardar identificadores aunque no facture.
        # --- TELÉFONO: solo si viene en el payload ---
    if "telefono" in incoming:
        try:
            cuenta_in.telefono = normalize_phone_for_storage(
                cuenta_in.telefono,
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
    if cuenta_in.numero_documento:
        existente = crud_cuenta.get_by_doc(
            db,
            cuenta_in.numero_documento,
            empresa.id,
            getattr(cuenta_in, "tipo_documento", None),
        )
        if existente and existente.id != cuenta.id:
            raise HTTPException(
                status_code=409,
                detail="Ya existe una cuenta con ese documento",
            )

    # --- Persistir usando tu CRUD ---
    try:
        actualizado = crud_cuenta.update(db, db_obj=cuenta, cuenta_in=cuenta_in)
    except IntegrityError as e:
        db.rollback()
        s = str(getattr(e, "orig", e))
        if "2627" in s or "2601" in s or "UNIQUE KEY" in s.upper():
            raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese documento")
        raise

    return actualizado

@router.delete("/{cuenta_id}", status_code=204)
def eliminar_cuenta(
    cuenta_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cuenta = crud_cuenta.get(db, cuenta_id, empresa.id)
    if not cuenta:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")
    try:
        crud_cuenta.remove(db, cuenta)
    except IntegrityError as e:
        db.rollback()
        s = str(getattr(e, "orig", e)).lower()
        if "orden_servicio" in s or "direccion_id" in s or "cuenta_id" in s:
            raise HTTPException(
                status_code=409,
                detail="No se puede eliminar la cuenta porque tiene órdenes o direcciones asociadas.",
            )
        raise HTTPException(
            status_code=409,
            detail="No se puede eliminar la cuenta porque tiene datos asociados.",
        )
    except SQLAlchemyError:
        db.rollback()
        raise
    # FastAPI devolverá 204 por el decorador
    return None


@router.get("/usuario/{user_id}", response_model=List[CuentaOut])
def obtener_cuentas_por_usuario(
    user_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    # Compatibilidad con ambos nombres de método en el CRUD
    if hasattr(crud_cuenta, "get_multi_by_user_id"):
        return crud_cuenta.get_multi_by_user_id(db, user_id, empresa.id)
    return crud_cuenta.get_by_user_id(db, user_id, empresa.id)


@router.post("/crear_con_contacto", response_model=CuentaOut, status_code=status.HTTP_201_CREATED)
def crear_cuenta_con_contacto(
    datos: CuentaConContactoCreate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    try:
        # Verificación por documento
        existente = crud_cuenta.get_by_doc(db, datos.numero_documento, empresa.id)
        if existente:
            raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese documento")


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

        # Crear cuenta
        datos_sin_user = datos.model_dump(exclude={"user_id"})
        
        if "telefono" in datos_sin_user:
            datos_sin_user["telefono"] = telefono_normalizado

        cuenta_in = CuentaCreate(**datos_sin_user)
        cuenta = crud_cuenta.create(db, cuenta_in, empresa.id)

        # Crear contacto principal a partir de user_id
        contacto_data = ContactoCreate(
            cuenta_id=cuenta.id,
            user_id=datos.user_id,
            principal=True,
        )
        crud_contacto.create_contacto(db, contacto_data)

        db.commit()
        return cuenta

    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail="Error al crear cuenta y contacto: " + str(e))


@router.delete("/{cuenta_id}/contacto/{contacto_id}", status_code=204)
def quitar_contacto_de_cuenta(
    cuenta_id: UUID,
    contacto_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    cuenta = crud_cuenta.get(db, cuenta_id, empresa.id)
    if not cuenta:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")

    contacto = crud_contacto.get_contacto(db, contacto_id)
    if not contacto or contacto.cuenta_id != cuenta_id:
        raise HTTPException(status_code=404, detail="Contacto no asociado a esta cuenta")

    crud_contacto.delete_contacto(db, contacto)
    if getattr(contacto, "principal", False):
        # Baja lógica de la cuenta si tu CRUD lo implementa
        crud_cuenta.dar_de_baja(db, cuenta)

    db.commit()
    return None
