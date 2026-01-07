from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from uuid import UUID
from typing import List
from fastapi import Header  

from app.schemas.usuario_canal import (
    UsuarioCanalCreate,
    UsuarioCanalRead,
    UsuarioCanalUpdate,
    CanalAcceso,
)
from app.crud.usuario_canal import crud_usuario_canal
from app.api.deps import get_db, get_empresa_actual
from app.models.empresa import Empresa
from app.core.settings_from_db import SettingsFromDB
from app.utils.datetime_tz import convert_datetimes

router = APIRouter(prefix="/canales", tags=["usuario_canal"])


@router.get("/", response_model=List[UsuarioCanalRead],summary="Listar canales de usuario en la empresa")
def listar_canales_empresa(
    # Listar todos los canales de usuario activos de la empresa actual     
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(crud_usuario_canal.get_by_empresa(db, empresa.id), tz)


@router.get("/usuario/{user_id}", response_model=List[UsuarioCanalRead])
def listar_canales_usuario(
    user_id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(
        [
            canal for canal in crud_usuario_canal.get_by_user(db, user_id)
            if canal.empresa_id == empresa.id
        ],
        tz,
    )

# Resolución desde canal + canal_id → usuario en una empresa (caso entrada tipo webhook)
@router.get("/resolver", response_model=UsuarioCanalRead)
def resolver_usuario_por_canal(
    canal: CanalAcceso = Header(..., alias="X-Canal"),
    canal_id: str = Header(..., alias="X-Canal-Id"),
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    obj = crud_usuario_canal.get_by_empresa_and_canal(db, empresa.id, canal, canal_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Usuario no encontrado para ese canal")
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(obj, tz)

@router.get("/{id}", response_model=UsuarioCanalRead)
def obtener_canal(
    id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    obj = crud_usuario_canal.get(db, id)
    if not obj or obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Canal no encontrado")
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(obj, tz)


@router.post("/", response_model=UsuarioCanalRead, status_code=status.HTTP_201_CREATED)
def crear_canal(
    canal_in: UsuarioCanalCreate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    existente = crud_usuario_canal.get_by_empresa_and_canal(
        db, empresa.id, canal_in.canal, canal_in.canal_id
    )
    if existente:
        raise HTTPException(status_code=400, detail="Ya existe este canal para esta empresa")
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(crud_usuario_canal.create(db, canal_in, empresa.id), tz)


@router.put("/{id}", response_model=UsuarioCanalRead)
def actualizar_canal(
    id: UUID,
    canal_in: UsuarioCanalUpdate,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    db_obj = crud_usuario_canal.get(db, id)
    if not db_obj or db_obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Canal no encontrado")
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(crud_usuario_canal.update(db, db_obj, canal_in), tz)


@router.delete("/{id}", response_model=UsuarioCanalRead)
def eliminar_canal(
    id: UUID,
    empresa: Empresa = Depends(get_empresa_actual),
    db: Session = Depends(get_db),
):
    obj = crud_usuario_canal.get(db, id)
    if not obj or obj.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Canal no encontrado")
    tz = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    return convert_datetimes(crud_usuario_canal.remove(db, id), tz)

