from sqlalchemy.orm import Session
from sqlalchemy import select
from uuid import UUID
from datetime import datetime, timedelta

from app.models.servicio_asignado import ServicioAsignado
from app.models.tipo_servicio_recurso import TipoServicioRecurso
from app.models.recurso import Recurso
from app.schemas.servicio_asignado import ServicioAsignadoCreate, ServicioAsignadoUpdate, EstadoValidacion


class CRUDServicioAsignado:
    def get(self, db: Session, id: UUID):
        return db.get(ServicioAsignado, id)

    def get_multi_by_empresa(self, db: Session, empresa_id: UUID):
        return db.execute(
            select(ServicioAsignado).where(ServicioAsignado.empresa_id == empresa_id)
        ).scalars().all()

    def create(self, db: Session, obj_in: ServicioAsignadoCreate, empresa_id: UUID):
        db_obj = ServicioAsignado(**obj_in.model_dump(), empresa_id=empresa_id)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def update(self, db: Session, db_obj: ServicioAsignado, obj_in: ServicioAsignadoUpdate):
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, id: UUID):
        obj = db.get(ServicioAsignado, id)
        if obj:
            db.delete(obj)
            db.commit()
        return obj

    def validar_asignacion(self, db: Session, empresa_id: UUID, asignacion: ServicioAsignadoCreate) -> EstadoValidacion:
        """
        Valida si la asignación cumple con la disponibilidad de recursos para el tipo de servicio y zona.
        """

        # 1. Obtener requerimientos del tipo de servicio
        requerimientos = db.execute(
            select(TipoServicioRecurso).where(
                TipoServicioRecurso.tipo_servicio_id == asignacion.tipo_servicio_id
            )
        ).scalars().all()

        if not requerimientos:
            return EstadoValidacion.advertencia

        # 2. Calcular rango horario ocupado
        fecha = asignacion.fecha
        hora_inicio = datetime.combine(fecha, asignacion.hora_inicio)
        hora_fin = hora_inicio + timedelta(minutes=asignacion.duracion_total)

        for req in requerimientos:
            # 3. Obtener recursos disponibles del tipo en esa zona y fecha
            recursos_disponibles = db.execute(
                select(Recurso).where(
                    Recurso.empresa_id == empresa_id,
                    Recurso.zona_id == asignacion.zona_id,
                    Recurso.tipo_recurso == req.tipo_recurso,
                    Recurso.periodo_inicio <= fecha,
                    Recurso.periodo_fin >= fecha
                )
            ).scalars().all()

            if not recursos_disponibles:
                return EstadoValidacion.conflicto

            recursos_ocupados = 0

            otras_asignaciones = db.execute(
                select(ServicioAsignado).where(
                    ServicioAsignado.empresa_id == empresa_id,
                    ServicioAsignado.zona_id == asignacion.zona_id,
                    ServicioAsignado.fecha == fecha,
                    ServicioAsignado.hora_inicio != asignacion.hora_inicio
                )
            ).scalars().all()

            for recurso in recursos_disponibles:
                for otra in otras_asignaciones:
                    otra_inicio = datetime.combine(otra.fecha, otra.hora_inicio)
                    otra_fin = otra_inicio + timedelta(minutes=otra.duracion_total)

                    # Verificar solapamiento
                    if not (hora_fin <= otra_inicio or hora_inicio >= otra_fin):
                        recursos_ocupados += 1
                        break

            recursos_libres = len(recursos_disponibles) - recursos_ocupados

            if recursos_libres < req.cantidad:
                return EstadoValidacion.conflicto
            elif recursos_libres == req.cantidad:
                return EstadoValidacion.advertencia

        return EstadoValidacion.valido


crud_servicio_asignado = CRUDServicioAsignado()
