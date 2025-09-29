# app/crud/crud_festivo_zona.py
from sqlalchemy.orm import Session
from sqlalchemy import select, or_, and_, case
from datetime import date
from uuid import UUID
from app.models.festivo_zona import FestivoZona
from app.schemas.festivo_zona import FestivoZonaCreate, FestivoZonaUpdate

class CRUDFestivoZona:
    def list_by_zona(self, db: Session, empresa_id: UUID, zona_id: UUID | None):
        q = select(FestivoZona).where(
            FestivoZona.empresa_id == empresa_id,
            FestivoZona.activo == True,
            or_(FestivoZona.zona_id == zona_id, FestivoZona.zona_id.is_(None)),
        ).order_by(case((FestivoZona.zona_id.is_(None), 1), else_=0))  # primero los específicos
        return db.execute(q).scalars().all()

    def create(self, db: Session, empresa_id: UUID, obj: FestivoZonaCreate):
        data = obj.model_dump()
        data["empresa_id"] = empresa_id
        db_obj = FestivoZona(**data)
        db.add(db_obj); db.commit(); db.refresh(db_obj)
        return db_obj

    def update(self, db: Session, festivo_id: UUID, obj: FestivoZonaUpdate):
        db_obj = db.get(FestivoZona, festivo_id)
        if not db_obj: return None
        for k, v in obj.model_dump(exclude_unset=True).items():
            setattr(db_obj, k, v)
        db.add(db_obj); db.commit(); db.refresh(db_obj)
        return db_obj

    def delete(self, db: Session, festivo_id: UUID):
        db_obj = db.get(FestivoZona, festivo_id)
        if not db_obj: return None
        db.delete(db_obj); db.commit()
        return db_obj

    def get_for_date(self, db: Session, empresa_id: UUID, zona_id: UUID | None, d: date):
        q = select(FestivoZona).where(
            FestivoZona.empresa_id == empresa_id,
            FestivoZona.activo == True,
            or_(FestivoZona.zona_id == zona_id, FestivoZona.zona_id.is_(None)),
            or_(
                and_(FestivoZona.recurrente == False, FestivoZona.fecha == d),
                and_(FestivoZona.recurrente == True, FestivoZona.dia == d.day, FestivoZona.mes == d.month),
            ),
        ).order_by(case((FestivoZona.zona_id.is_(None), 1), else_=0))  # prioriza festivo específico
        return db.execute(q).scalars().first()

crud_festivo_zona = CRUDFestivoZona()
