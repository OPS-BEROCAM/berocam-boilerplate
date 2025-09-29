# app/api/routes/festivos.py
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID
from app.api.deps import get_db, get_empresa_actual
from app.schemas.festivo_zona import FestivoZonaCreate, FestivoZonaUpdate, FestivoZonaRead
from app.crud.festivo_zona import crud_festivo_zona

router = APIRouter(prefix="/festivos", tags=["festivos"])

@router.get("/", response_model=list[FestivoZonaRead])
def listar_festivos(zona_id: UUID | None = None, db: Session = Depends(get_db), empresa=Depends(get_empresa_actual)):
    return crud_festivo_zona.list_by_zona(db, empresa.id, zona_id)

@router.post("/", response_model=FestivoZonaRead)
def crear_festivo(body: FestivoZonaCreate, db: Session = Depends(get_db), empresa=Depends(get_empresa_actual)):
    # validación mínima: o fecha, o (recurrente+dia+mes)
    if not (body.fecha or (body.recurrente and body.dia and body.mes)):
        raise HTTPException(400, "Indica fecha o bien marca 'recurrente' con día y mes.")
    return crud_festivo_zona.create(db, empresa.id, body)

@router.put("/{festivo_id}", response_model=FestivoZonaRead)
def actualizar_festivo(festivo_id: UUID, body: FestivoZonaUpdate, db: Session = Depends(get_db), empresa=Depends(get_empresa_actual)):
    r = crud_festivo_zona.update(db, festivo_id, body)
    if not r: raise HTTPException(404, "Festivo no encontrado")
    return r

@router.delete("/{festivo_id}")
def eliminar_festivo(festivo_id: UUID, db: Session = Depends(get_db), empresa=Depends(get_empresa_actual)):
    r = crud_festivo_zona.delete(db, festivo_id)
    if not r: raise HTTPException(404, "Festivo no encontrado")
    return {"ok": True}
