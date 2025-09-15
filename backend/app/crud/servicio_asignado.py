from sqlalchemy.orm import Session
from sqlalchemy import select, and_, func
from uuid import UUID
from datetime import datetime, timedelta, date, time

from app.models.servicio_asignado import ServicioAsignado
from app.models.opcion_servicio import OpcionServicio
from app.models.tipo_servicio_recurso import TipoServicioRecurso
from app.models.recurso import Recurso
from app.models.zona_geografica import ZonaGeografica
from app.schemas.servicio_asignado import (
    ServicioAsignadoCreate,
    ServicioAsignadoUpdate,
    EstadoValidacion,
)
from app.services.horario_zona import horario_para_fecha
from app import crud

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
        """Obtener las asignación (si existe) ligada a una orden."""
        return db.execute(
            select(ServicioAsignado).where(ServicioAsignado.orden_id == orden_id)
        ).scalar_one_or_none()

    def get_all_by_orden(self, db: Session, orden_id: UUID):
        return db.execute(
            select(ServicioAsignado).where(ServicioAsignado.orden_id == orden_id)
        ).scalars().all()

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

    def remove_all_by_orden(self, db: Session, orden_id: UUID):
        # versión simple: borrar en lote
        db.execute(
            self.remove(ServicioAsignado).where(ServicioAsignado.orden_id == orden_id)
        )
        db.commit()
        
    def validar_asignacion(
        self,
        db: Session,
        empresa_id: UUID,
        asignacion: ServicioAsignadoCreate,
        *,
        ignore_asignacion_id: UUID | None = None,
    ) -> EstadoValidacion:
        """
        Valida si la asignación cumple con el horario de la zona y la disponibilidad
        de recursos para el tipo de servicio y zona.

        - Excluye asignaciones de la misma ORDEN (si viene orden_id).
        - En update, puedes pasar ignore_asignacion_id para excluirse a sí misma
        """

        # 0) Respetar horario de la zona (L-V / sábado / domingo / festivo)
        fecha = asignacion.fecha
        zona = db.get(ZonaGeografica, asignacion.zona_id)
        if not zona:
            return EstadoValidacion.conflicto
        
        # Detectar festivo real (empresa/zona/fecha) como en /disponibilidad
        try:
            festivo_reg = crud.crud_festivo_zona.get_for_date(db, empresa_id, asignacion.zona_id, fecha)
            es_festivo = bool(festivo_reg)
        except Exception:
            es_festivo = False
        
        # Si es festivo y la zona NO es hábil en festivo, el día está cerrado
        if es_festivo and not bool(getattr(zona, "festivo_habil", False)):
            return EstadoValidacion.conflicto
       
        # Jornada según la fecha (considerando festivo)
        jornada = horario_para_fecha(zona, fecha, es_festivo=es_festivo)
        if not jornada:
            return EstadoValidacion.conflicto

        j_ini, j_fin = jornada
        if not (j_ini < j_fin):
            return EstadoValidacion.conflicto

        hora_inicio_dt = datetime.combine(fecha, asignacion.hora_inicio)
        hora_fin_dt = hora_inicio_dt + timedelta(minutes=asignacion.duracion_total)

        # inicio y fin deben quedar dentro de la franja disponible del día
        if not (asignacion.hora_inicio >= j_ini and hora_fin_dt.time() <= j_fin):
            return EstadoValidacion.conflicto
         
        # 1) Requerimientos
        if getattr(asignacion, "opcion_servicio_id", None):
            # Filtra por la opción concreta si viene
            requerimientos = db.execute(
                select(TipoServicioRecurso).where(
                    TipoServicioRecurso.opcion_servicio_id == asignacion.opcion_servicio_id
                )
            ).scalars().all()
        else:
            # Si no, obtenlos por tipo de servicio uniendo con OpcionServicio
            requerimientos = db.execute(
                select(TipoServicioRecurso)
                .join(OpcionServicio, TipoServicioRecurso.opcion_servicio_id == OpcionServicio.id)
                .where(OpcionServicio.servicio_id == asignacion.tipo_servicio_id)
            ).scalars().all()

        if not requerimientos:
            # Sin requerimientos => no podemos garantizar recursos; devolvemos advertencia
            return EstadoValidacion.advertencia

        # 2) Ventana de tiempo de la asignación a validar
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
            # elif recursos_libres == req.cantidad:
            #     # Justo al límite -> advertencia
            #     return EstadoValidacion.advertencia

        return EstadoValidacion.valido

    def exists_equivalente(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        zona_id: UUID,
        tipo_servicio_id: UUID,
        fecha: date,
        hora_inicio: time,
        ignore_asignacion_id: UUID | None = None,
    ) -> bool:
        """
        Devuelve True si ya existe una asignación idéntica (misma empresa, zona,
        tipo_servicio, fecha y hora_inicio). Útil para no duplicar al expandir recurrencia.
        """
        q = (
            select(func.count())
            .select_from(ServicioAsignado)
            .where(
                ServicioAsignado.empresa_id == empresa_id,
                ServicioAsignado.zona_id == zona_id,
                ServicioAsignado.tipo_servicio_id == tipo_servicio_id,
                ServicioAsignado.fecha == fecha,
                ServicioAsignado.hora_inicio == hora_inicio,
            )
        )
        if ignore_asignacion_id is not None:
            q = q.where(ServicioAsignado.id != ignore_asignacion_id)

        return db.execute(q).scalar_one() > 0

crud_servicio_asignado = CRUDServicioAsignado()
