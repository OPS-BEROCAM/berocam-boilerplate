from typing import List
from uuid import UUID
from sqlalchemy.orm import Session
from app.models.recurso_disponibilidad import RecursoDisponibilidad
from app.schemas.recurso_disponibilidad import RecursoDisponibilidadBase

class CRUDRecursoDisponibilidad:
    def list_by_recurso(self, db: Session, recurso_id: UUID) -> List[RecursoDisponibilidad]:
        return (db.query(RecursoDisponibilidad)
                .filter(RecursoDisponibilidad.recurso_id == recurso_id)
                .order_by(RecursoDisponibilidad.dia_semana)
                .all())

    def upsert_bulk(self, db: Session, empresa_id: UUID, recurso_id: UUID, items: List[RecursoDisponibilidadBase]):
        existing = self.list_by_recurso(db, recurso_id)
        ex_by_day = {e.dia_semana: e for e in existing}
        new_by_day = {i.dia_semana: i for i in items}

        # Asegura 0..6
        for d in range(7):
            data = new_by_day.get(d, None)
            if d in ex_by_day:
                e = ex_by_day[d]
                if data:
                    e.habil = bool(data.habil)
                    e.hora_inicio = data.hora_inicio if data.habil else None
                    e.hora_fin = data.hora_fin if data.habil else None
                else:
                    # si no viene ese día, no lo toco (o decide si deshabilitar)
                    pass
            else:
                # crea registro (si no viene en items, crea deshabilitado)
                payload = data or RecursoDisponibilidadBase(dia_semana=d, habil=False, hora_inicio=None, hora_fin=None)
                db.add(RecursoDisponibilidad(
                    empresa_id=empresa_id,
                    recurso_id=recurso_id,
                    dia_semana=d,
                    habil=bool(payload.habil),
                    hora_inicio=payload.hora_inicio if payload.habil else None,
                    hora_fin=payload.hora_fin if payload.habil else None,
                ))
        db.commit()
        return self.list_by_recurso(db, recurso_id)

crud_recurso_disponibilidad = CRUDRecursoDisponibilidad()
