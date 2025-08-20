from sqlalchemy.orm import Session
from sqlalchemy import select, and_
from uuid import UUID
from datetime import datetime, timedelta

from app.models.servicio_asignado import ServicioAsignado
from app.models.tipo_servicio_recurso import TipoServicioRecurso
from app.models.recurso import Recurso
from app.schemas.servicio_asignado import (
    ServicioAsignadoCreate,
    ServicioAsignadoUpdate,
    EstadoValidacion,
)

class CRUDServicioAsignado:
    def get(self, db: Session, id: UUID):
        return db.get(ServicioAsignado, id)

    def get_multi_by_empresa(self, db: Session, empresa_id: UUID):
        return db.execute(
            select(ServicioAsignado).where(ServicioAsignado.empresa_id == empresa_id)
        ).scalars().all()

    def get_by_empresa(self, db: Session, asignacion_id: UUID, empresa_id: UUID) -> ServicioAsignado | None:
        return db.query(ServicioAsignado).filter(
            ServicioAsignado.id == asignacion_id,
            ServicioAsignado.empresa_id == empresa_id
        ).first()
        
    def get_by_orden(self, db: Session, orden_id: UUID):
        """Obtener la asignación (si existe) ligada a una orden."""
        return db.execute(
            select(ServicioAsignado).where(ServicioAsignado.orden_id == orden_id)
        ).scalar_one_or_none()

    def create(self, db: Session, obj_in: ServicioAsignadoCreate, empresa_id: UUID) -> ServicioAsignado:
        data = obj_in.model_dump()
        data["empresa_id"] = empresa_id            # <- clave
        db_obj = ServicioAsignado(**data)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def update(self, db: Session, db_obj: ServicioAsignado, obj_in: ServicioAsignadoUpdate):
        data = obj_in.model_dump()
        for k, v in data.items():
            setattr(db_obj, k, v)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def link_to_orden(self, db: Session, asignacion_id: UUID, orden_id: UUID | None):
        """Asociar (o desasociar) una asignación con una orden."""
        db_obj = self.get(db, asignacion_id)
        if not db_obj:
            return None
        db_obj.orden_id = orden_id
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, id: UUID):
        obj = db.get(ServicioAsignado, id)
        if obj:
            db.delete(obj)
            db.commit()
        return obj

    def validar_asignacion(
        self,
        db: Session,
        empresa_id: UUID,
        asignacion: ServicioAsignadoCreate,
        *,
        ignore_asignacion_id: UUID | None = None,
    ) -> EstadoValidacion:
        """
        Valida si la asignación cumple con la disponibilidad de recursos para el tipo de servicio y zona.

        Mejoras:
        - Si la asignación viene de la misma ORDEN (asignacion.orden_id), excluimos esas filas para no “auto-bloquear”.
        - Si se está actualizando una asignación existente, puedes pasar ignore_asignacion_id para excluirla del solapamiento.
        """

        # 1) Requerimientos
        requerimientos = db.execute(
            select(TipoServicioRecurso).where(
                TipoServicioRecurso.tipo_servicio_id == asignacion.tipo_servicio_id
            )
        ).scalars().all()

        if not requerimientos:
            # Sin requerimientos => no podemos garantizar recursos; devolvemos advertencia
            return EstadoValidacion.advertencia

        # 2) Ventana de tiempo de la asignación a validar
        fecha = asignacion.fecha
        hora_inicio_dt = datetime.combine(fecha, asignacion.hora_inicio)
        hora_fin_dt = hora_inicio_dt + timedelta(minutes=asignacion.duracion_total)

        for req in requerimientos:
            # 3) Recursos disponibles de ese tipo en zona y fecha
            recursos_disponibles = db.execute(
                select(Recurso).where(
                    Recurso.empresa_id == empresa_id,
                    Recurso.zona_id == asignacion.zona_id,
                    Recurso.tipo_recurso == req.tipo_recurso,
                    Recurso.periodo_inicio <= fecha,
                    Recurso.periodo_fin >= fecha,
                )
            ).scalars().all()

            if not recursos_disponibles:
                return EstadoValidacion.conflicto

            # 4) Otras asignaciones que puedan solaparse
            condiciones = [
                ServicioAsignado.empresa_id == empresa_id,
                ServicioAsignado.zona_id == asignacion.zona_id,
                ServicioAsignado.fecha == fecha,
            ]

            # Excluir asignaciones de la MISMA ORDEN (si la hay)
            if getattr(asignacion, "orden_id", None):
                condiciones.append(ServicioAsignado.orden_id != asignacion.orden_id)

            # Excluir la propia asignación en caso de update (si se pasa)
            if ignore_asignacion_id is not None:
                condiciones.append(ServicioAsignado.id != ignore_asignacion_id)

            otras_asignaciones = db.execute(
                select(ServicioAsignado).where(and_(*condiciones))
            ).scalars().all()

            # 5) Contar recursos ocupados por solapes
            recursos_ocupados = 0

            for recurso in recursos_disponibles:
                # ¿Este recurso estaría ocupado por alguna otra asignación solapada?
                ocupado = False
                for otra in otras_asignaciones:
                    otra_inicio = datetime.combine(otra.fecha, otra.hora_inicio)
                    otra_fin = otra_inicio + timedelta(minutes=otra.duracion_total)

                    # Hay solapamiento si NO (fin <= inicio) y NO (inicio >= fin)
                    if not (hora_fin_dt <= otra_inicio or hora_inicio_dt >= otra_fin):
                        ocupado = True
                        break
                if ocupado:
                    recursos_ocupados += 1

            recursos_libres = len(recursos_disponibles) - recursos_ocupados

            if recursos_libres < req.cantidad:
                return EstadoValidacion.conflicto
            elif recursos_libres == req.cantidad:
                # Justo al límite -> advertencia
                return EstadoValidacion.advertencia

        return EstadoValidacion.valido


crud_servicio_asignado = CRUDServicioAsignado()
