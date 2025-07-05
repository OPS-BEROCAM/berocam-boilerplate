from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID

from app.api.deps import get_empresa_actual,get_db
from app import crud
from app.schemas.contacto import ContactoCreate, ContactoRead, ContactoUpdate

router = APIRouter(prefix="/contactos", tags=["contactos"])


@router.get("/", response_model=list[ContactoRead])
def listar_contactos(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return crud.get_contactos(db, skip=skip, limit=limit)


@router.get("/{contacto_id}", response_model=ContactoRead)
def obtener_contacto(contacto_id: UUID, db: Session = Depends(get_db)):
    contacto = crud.get_contacto(db, contacto_id)
    if not contacto:
        raise HTTPException(status_code=404, detail="Contacto no encontrado")
    return contacto


@router.post("/", response_model=ContactoRead)
def crear_contacto(contacto_in: ContactoCreate, db: Session = Depends(get_db)):
    return crud.create_contacto(db, contacto_in)


@router.put("/{contacto_id}", response_model=ContactoRead)
def actualizar_contacto(contacto_id: UUID, contacto_in: ContactoUpdate, db: Session = Depends(get_db)):
    contacto = crud.get_contacto(db, contacto_id)
    if not contacto:
        raise HTTPException(status_code=404, detail="Contacto no encontrado")
    return crud.update_contacto(db, contacto, contacto_in)


@router.delete("/{contacto_id}")
def eliminar_contacto(contacto_id: UUID, db: Session = Depends(get_db)):
    contacto = crud.get_contacto(db, contacto_id)
    if not contacto:
        raise HTTPException(status_code=404, detail="Contacto no encontrado")
    crud.delete_contacto(db, contacto)
    return {"ok": True}