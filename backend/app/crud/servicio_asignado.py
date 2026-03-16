from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select, and_, or_, func, delete
from uuid import UUID
from datetime import datetime, timedelta, date, time
from zoneinfo import ZoneInfo

from app.models.servicio_asignado import ServicioAsignado
from app.models.opcion_servicio import OpcionServicio
from app.models.tipo_servicio_recurso import TipoServicioRecurso
from app.models.recurso import Recurso
from app.models.recurso_disponibilidad import RecursoDisponibilidad
from app.models.zona_geografica import ZonaGeografica
from app.schemas.servicio_asignado import (
    ServicioAsignadoCreate,
    ServicioAsignadoUpdate,
    EstadoValidacion,
)
from app.services.horario_zona import horario_para_fecha
from app import crud
from app.models.empresa import Empresa
from app.core.settings_from_db import SettingsFromDB
from app.utils.logger import logger


class CRUDServicioAsignado:
    def get(self, db: Session, id: UUID):
        obj = db.get(ServicioAsignado, id)
        if obj:
            self._apply_timezone_fields(db, obj)
        return obj

    def get_multi_by_empresa(self, db: Session, empresa_id: UUID):
        items = db.execute(
            select(ServicioAsignado).where(ServicioAsignado.empresa_id == empresa_id)
        ).scalars().all()
        return [self._apply_timezone_fields(db, it) for it in items]

    def get_multi_by_empresa_filtered(
        self,
        db: Session,
        empresa_id: UUID,
        *,
        fecha: date | None = None,
        fecha_desde: date | None = None,
        fecha_hasta: date | None = None,
        zona_id: UUID | None = None,
        tipo_servicio_id: UUID | None = None,
        estado_confirmacion = None,
        limit: int | None = None,
        offset: int = 0,
        order: str = "hora_inicio_asc",
    ) -> list[ServicioAsignado]:
        stmt = select(ServicioAsignado).options(selectinload(ServicioAsignado.orden)).where(ServicioAsignado.empresa_id == empresa_id)

        if fecha is not None:
            stmt = stmt.where(ServicioAsignado.fecha == fecha)
        else:
            if fecha_desde is not None:
                stmt = stmt.where(ServicioAsignado.fecha >= fecha_desde)
            if fecha_hasta is not None:
                stmt = stmt.where(ServicioAsignado.fecha <= fecha_hasta)
        if zona_id is not None:
            stmt = stmt.where(ServicioAsignado.zona_id == zona_id)
            
        if tipo_servicio_id is not None:
            stmt = stmt.where(ServicioAsignado.tipo_servicio_id == tipo_servicio_id)
        
        if estado_confirmacion is not None:
            stmt = stmt.where(ServicioAsignado.estado_confirmacion == estado_confirmacion)

        if order == "hora_inicio_desc":
            stmt = stmt.order_by(ServicioAsignado.fecha.desc(), ServicioAsignado.hora_inicio.desc())
        else:
            stmt = stmt.order_by(ServicioAsignado.fecha.asc(), ServicioAsignado.hora_inicio.asc())

        if offset:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)

        items = db.execute(stmt).scalars().all()
        return [self._apply_timezone_fields(db, it) for it in items]

    def get_by_empresa(self, db: Session, asignacion_id: UUID, empresa_id: UUID) -> ServicioAsignado | None:
        obj = db.query(ServicioAsignado).filter(
            ServicioAsignado.id == asignacion_id,
            ServicioAsignado.empresa_id == empresa_id
        ).first()
        if obj:
            self._apply_timezone_fields(db, obj)
        return obj
        
    def get_by_orden(self, db: Session, orden_id: UUID):
        """Obtener las asignación (si existe) ligada a una orden."""
        obj = db.execute(
            select(ServicioAsignado).where(ServicioAsignado.orden_id == orden_id)
        ).scalar_one_or_none()
        return self._apply_timezone_fields(db, obj) if obj else None

    def get_all_by_orden(self, db: Session, orden_id: UUID):
        items = db.execute(
            select(ServicioAsignado).where(ServicioAsignado.orden_id == orden_id)
        ).scalars().all()
        return [self._apply_timezone_fields(db, it) for it in items]

    def create(self, db: Session, obj_in: ServicioAsignadoCreate, empresa_id: UUID) -> ServicioAsignado:
        data = obj_in.model_dump()
        data["empresa_id"] = empresa_id            # <- clave
        start_utc = self._calc_start_utc(db, empresa_id, obj_in.fecha, obj_in.hora_inicio)
        data["start_utc"] = start_utc
        if start_utc:
            data["fecha"] = start_utc.date()
            data["hora_inicio"] = start_utc.time().replace(microsecond=0)
        db_obj = ServicioAsignado(**data)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return self._apply_timezone_fields(db, db_obj)

    def update(self, db: Session, db_obj: ServicioAsignado, obj_in: ServicioAsignadoUpdate | dict):
        if hasattr(obj_in, "model_dump"):
            data = obj_in.model_dump()
        elif hasattr(obj_in, "dict"):
            data = obj_in.dict()
        else:
            data = dict(obj_in)

        # Si cambian fecha u hora, recalculamos start_utc usando el valor nuevo + el existente
        fecha = data.get("fecha", db_obj.fecha)
        hora_inicio = data.get("hora_inicio", db_obj.hora_inicio)
        if fecha and hora_inicio and (("fecha" in data) or ("hora_inicio" in data)):
            start_utc = self._calc_start_utc(db, db_obj.empresa_id, fecha, hora_inicio)
            data["start_utc"] = start_utc
            if start_utc:
                data["fecha"] = start_utc.date()
                data["hora_inicio"] = start_utc.time().replace(microsecond=0)
        for k, v in data.items():
            setattr(db_obj, k, v)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return self._apply_timezone_fields(db, db_obj)

    def _calc_start_utc(self, db: Session, empresa_id: UUID, fecha: date, hora: time) -> datetime | None:
        """Combina fecha+hora en timezone de empresa y devuelve UTC."""
        if not fecha or not hora:
            return None
        try:
            # Usa caché de SettingsFromDB si está disponible
            tz_name = SettingsFromDB.get_empresa_timezone(db, empresa_id) if empresa_id else "UTC"
            tz = ZoneInfo(tz_name)
            dt_local = datetime.combine(fecha, hora, tzinfo=tz)
            return dt_local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        except Exception:
            # fallback: naive combine
            return datetime.combine(fecha, hora)

    def _apply_timezone_fields(self, db: Session, obj: ServicioAsignado | None) -> ServicioAsignado | None:
        """
        Si existe start_utc, recalcula fecha y hora_inicio en la timezone de la empresa
        para que las respuestas separadas reflejen la zona local.
        """
        if not obj:
            return obj
        try:
            if not obj.start_utc:
                return obj
            tz_name = SettingsFromDB.get_empresa_timezone(db, obj.empresa_id) if obj.empresa_id else "UTC"
            tz = ZoneInfo(tz_name)
            dt_local = obj.start_utc.replace(tzinfo=ZoneInfo("UTC")).astimezone(tz)
            obj.fecha = dt_local.date()
            obj.hora_inicio = dt_local.time().replace(second=0, microsecond=0)
        except Exception:
            pass
        return obj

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
            delete(ServicioAsignado).where(ServicioAsignado.orden_id == orden_id)
        )
        db.commit()
        
    def validar_asignacion(
        self,
        db: Session,
        empresa_id: UUID,
        asignacion: ServicioAsignadoCreate,
        *,
        ignore_asignacion_id: UUID | None = None,
        otras_asignaciones_precargadas: list[ServicioAsignado] | None = None,
        requerimientos_precargados: list[TipoServicioRecurso] | None = None,
        cache_requisitos_otras: dict[UUID, list[TipoServicioRecurso]] | None = None,
        cache_recursos: dict[str, tuple[list[Recurso], dict[UUID, list[RecursoDisponibilidad]]]] | None = None,
        skip_horario: bool = False,
        trace_label: str | None = None,
    ) -> EstadoValidacion:
        """
        Valida horario de zona + capacidad real de recursos:

        - Horario de zona (laboral / sábado / domingo / festivo).
        - Requisitos por opción (si viene opcion_servicio_id) o por servicio.
        - Recursos candidatos por tipo (zona/periodo) + disponibilidad semanal que cubre la franja.
        - Demanda concurrente de otras asignaciones solapadas (sumando cantidades del mismo tipo_recurso).

        Parámetros extra (opcionales) para acelerar:
        - otras_asignaciones_precargadas: lista ya cargada de asignaciones del día/zona.
        - requerimientos_precargados: requisitos ya consultados para este servicio/opción.
        - cache_requisitos_otras: caché de requisitos por asignación existente.
        - cache_recursos: caché de recursos y disponibilidades por tipo_recurso.
        - skip_horario: si True, no recalcula horario de zona (ya validado fuera).
        """
        def _trace(msg: str, *args) -> None:
            if not trace_label:
                return
            logger.debug("[ASIG_VALID][%s] " + msg, trace_label, *args)

        _trace(
            "start empresa_id=%s zona_id=%s fecha=%s hora=%s duracion=%s",
            empresa_id,
            getattr(asignacion, "zona_id", None),
            getattr(asignacion, "fecha", None),
            getattr(asignacion, "hora_inicio", None),
            getattr(asignacion, "duracion_total", None),
        )

        fecha = asignacion.fecha

        # -------- 0) Horario de la ZONA + festivos --------
        if not skip_horario:
            _trace("query zona db.get(zona_id=%s)", asignacion.zona_id)
            zona = db.get(ZonaGeografica, asignacion.zona_id)
            _trace("query zona done found=%s", bool(zona))
            if not zona:
                return EstadoValidacion.conflicto

            try:
                _trace("query festivo get_for_date(fecha=%s)", fecha)
                festivo_reg = crud.crud_festivo_zona.get_for_date(
                    db, empresa_id, asignacion.zona_id, fecha
                )
                es_festivo = bool(festivo_reg)
                _trace("query festivo done es_festivo=%s", es_festivo)
            except Exception:
                es_festivo = False

            if es_festivo and not bool(getattr(zona, "festivo_habil", False)):
                return EstadoValidacion.conflicto

            jornada = horario_para_fecha(zona, fecha, es_festivo=es_festivo)
            if not jornada:
                return EstadoValidacion.conflicto

            j_ini, j_fin = jornada
            if not (j_ini < j_fin):
                return EstadoValidacion.conflicto

            inicio_dt = datetime.combine(fecha, asignacion.hora_inicio)
            fin_dt = inicio_dt + timedelta(minutes=asignacion.duracion_total)

            # Debe caer dentro del horario de la zona
            if not (asignacion.hora_inicio >= j_ini and fin_dt.time() <= j_fin):
                return EstadoValidacion.conflicto
        else:
            # El horario de zona ya se ha validado externamente (por ejemplo, en /disponibilidad)
            inicio_dt = datetime.combine(fecha, asignacion.hora_inicio)
            fin_dt = inicio_dt + timedelta(minutes=asignacion.duracion_total)

        # -------- 1) Requisitos de recursos --------
        if requerimientos_precargados is not None:
            requerimientos = requerimientos_precargados
        else:
            if getattr(asignacion, "opcion_servicio_id", None):
                _trace("query requisitos por opcion opcion_servicio_id=%s", asignacion.opcion_servicio_id)
                requerimientos = db.execute(
                    select(TipoServicioRecurso).where(
                        TipoServicioRecurso.opcion_servicio_id == asignacion.opcion_servicio_id
                    )
                ).scalars().all()
            else:
                # por servicio (join con opciones)
                _trace("query requisitos por servicio tipo_servicio_id=%s", asignacion.tipo_servicio_id)
                requerimientos = db.execute(
                    select(TipoServicioRecurso)
                    .join(OpcionServicio, TipoServicioRecurso.opcion_servicio_id == OpcionServicio.id)
                    .where(OpcionServicio.servicio_id == asignacion.tipo_servicio_id)
                ).scalars().all()
            _trace("query requisitos done total=%s", len(requerimientos or []))

        if not requerimientos:
            # No hay requisitos parametrizados -> advertimos, pero no bloqueamos
            return EstadoValidacion.advertencia

        # -------- 2) Otras asignaciones solapadas (mismo día/zona) --------
        if otras_asignaciones_precargadas is not None:
            otras_asignaciones: list[ServicioAsignado] = []
            for a in otras_asignaciones_precargadas:
                if a.fecha != fecha:
                    continue
                if getattr(asignacion, "orden_id", None) and getattr(a, "orden_id", None) == asignacion.orden_id:
                    continue
                if ignore_asignacion_id is not None and getattr(a, "id", None) == ignore_asignacion_id:
                    continue
                otras_asignaciones.append(a)
        else:
            condiciones = [
                ServicioAsignado.empresa_id == empresa_id,
                ServicioAsignado.zona_id == asignacion.zona_id,
                ServicioAsignado.fecha == fecha,
            ]
            if getattr(asignacion, "orden_id", None):
                condiciones.append(ServicioAsignado.orden_id != asignacion.orden_id)
            if ignore_asignacion_id is not None:
                condiciones.append(ServicioAsignado.id != ignore_asignacion_id)

            _trace("query otras_asignaciones same day/zona")
            otras_asignaciones = db.execute(
                select(ServicioAsignado).where(and_(*condiciones))
            ).scalars().all()
            _trace("query otras_asignaciones done total=%s", len(otras_asignaciones or []))

        # -------- Helpers locales --------
        def asign_solapa(otra: ServicioAsignado) -> bool:
            otra_ini = datetime.combine(otra.fecha, otra.hora_inicio)
            otra_fin = otra_ini + timedelta(minutes=otra.duracion_total)
            # solapa si NO (fin <= inicio) y NO (inicio >= fin)
            return not (fin_dt <= otra_ini or inicio_dt >= otra_fin)

        def requisitos_de(asig: ServicioAsignado):
            """
            Devuelve TipoServicioRecurso[] de una asignación (por opción si existe; si no, por servicio),
            usando caché si se proporciona.
            """
            if cache_requisitos_otras is not None:
                cached = cache_requisitos_otras.get(asig.id)
                if cached is not None:
                    return cached

            if getattr(asig, "opcion_servicio_id", None):
                result = db.execute(
                    select(TipoServicioRecurso).where(
                        TipoServicioRecurso.opcion_servicio_id == asig.opcion_servicio_id
                    )
                ).scalars().all()
            else:
                result = db.execute(
                    select(TipoServicioRecurso)
                    .join(OpcionServicio, TipoServicioRecurso.opcion_servicio_id == OpcionServicio.id)
                    .where(OpcionServicio.servicio_id == asig.tipo_servicio_id)
                ).scalars().all()

            if cache_requisitos_otras is not None:
                cache_requisitos_otras[asig.id] = result
            return result

        # -------- 3) Validar cada tipo_recurso requerido --------
        dow = fecha.weekday()  # 0=lunes ... 6=domingo

        for req in requerimientos:
            tipo = req.tipo_recurso
            cant_requerida = int(req.cantidad or 0)
            if cant_requerida <= 0:
                # nada que validar para este tipo
                continue

            # (Opcional) si se quiere respetar duración/buffer del requisito (en vez de la duracion_total de la asignación)
            # ventana_req_fin_dt = inicio_dt + timedelta(minutes=(req.duracion or asignacion.duracion_total) + (req.buffer or 0))
            ventana_fin = fin_dt

            # --- Recursos candidatos por tipo + periodo ---
            if cache_recursos is not None and tipo in cache_recursos:
                recursos_candidatos, by_recurso = cache_recursos[tipo]
            else:
                _trace("query recursos tipo=%s", tipo)
                recursos_candidatos = db.execute(
                    select(Recurso).where(
                        Recurso.empresa_id == empresa_id,
                        Recurso.zona_id == asignacion.zona_id,
                        Recurso.tipo_recurso == tipo,
                        Recurso.periodo_inicio <= fecha,
                        Recurso.periodo_fin >= fecha,
                    )
                ).scalars().all()
                _trace("query recursos done tipo=%s total=%s", tipo, len(recursos_candidatos or []))

                if not recursos_candidatos:
                    return EstadoValidacion.conflicto

                # --- Filtrar por disponibilidad semanal que cubre la ventana ---
                if recursos_candidatos:
                    recurso_ids = [r.id for r in recursos_candidatos]
                    _trace("query disponibilidades tipo=%s recurso_ids=%s", tipo, len(recurso_ids))
                    disponibilidades = db.execute(
                        select(RecursoDisponibilidad).where(
                            RecursoDisponibilidad.recurso_id.in_(recurso_ids),
                            RecursoDisponibilidad.dia_semana == dow,
                            RecursoDisponibilidad.habil == True,
                        )
                    ).scalars().all()
                    _trace("query disponibilidades done tipo=%s total=%s", tipo, len(disponibilidades or []))
                else:
                    disponibilidades = []

                # index por recurso_id (1 a N por si llega más de un registro)
                by_recurso: dict[UUID, list[RecursoDisponibilidad]] = {}
                for d in disponibilidades:
                    by_recurso.setdefault(d.recurso_id, []).append(d)

                if cache_recursos is not None:
                    cache_recursos[tipo] = (recursos_candidatos, by_recurso)

            def cubre_ventana(d: RecursoDisponibilidad) -> bool:
                # horas no nulas y rango contiene la ventana solicitada
                if not d.hora_inicio or not d.hora_fin:
                    return False
                return (asignacion.hora_inicio >= d.hora_inicio) and (ventana_fin.time() <= d.hora_fin)

            # recursos disponibles por disponibilidad que cubre
            recursos_disponibles_ids: list[UUID] = []
            for r in recursos_candidatos:
                for d in by_recurso.get(r.id, []):
                    if cubre_ventana(d):
                        recursos_disponibles_ids.append(r.id)
                        break  # uno válido basta

            total_recursos_disponibles = len(recursos_disponibles_ids)
            if total_recursos_disponibles <= 0:
                return EstadoValidacion.conflicto

            # --- Demanda concurrente del mismo tipo_recurso ---
            demanda_concurrente = 0

            for otra in otras_asignaciones:
                if not asign_solapa(otra):
                    continue

                # requisitos de la otra asignación
                reqs_otra = requisitos_de(otra)
                if not reqs_otra:
                    # si la otra no tiene requisitos definidos, no sabemos demandar -> conservador (no sumamos)
                    continue

                # Suma la cantidad del MISMO tipo_recurso en esa otra asignación
                for ro in reqs_otra:
                    if ro.tipo_recurso == tipo and (ro.cantidad or 0) > 0:
                        demanda_concurrente += int(ro.cantidad)

            # --- Capacidad disponible ---
            recursos_libres = total_recursos_disponibles - demanda_concurrente
            if recursos_libres < cant_requerida:
                return EstadoValidacion.conflicto
            # Si se quiere marcar “justo” como advertencia, descomenta:
            # if recursos_libres == cant_requerida:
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

    def listar_en_rango(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        zona_id: UUID,
        dt_inicio: datetime,
        dt_fin: datetime,
    ) -> list[ServicioAsignado]:
        """
        Devuelve asignaciones de una empresa/zona cuyo (fecha, hora_inicio)
        caen entre [dt_inicio, dt_fin).

        Está pensada para explotar el índice:
        (empresa_id, zona_id, fecha, hora_inicio).
        """
        if dt_fin <= dt_inicio:
            return []

        d_ini = dt_inicio.date()
        d_fin = dt_fin.date()
        t_ini = dt_inicio.time()
        t_fin = dt_fin.time()

        stmt = select(ServicioAsignado).where(
            ServicioAsignado.empresa_id == empresa_id,
            ServicioAsignado.zona_id == zona_id,
        )

        # Caso habitual: rango dentro del mismo día -> se aprovecha al máximo el índice
        if d_ini == d_fin:
            stmt = stmt.where(
                ServicioAsignado.fecha == d_ini,
                ServicioAsignado.hora_inicio >= t_ini,
                ServicioAsignado.hora_inicio < t_fin,
            )
        else:
            # Caso genérico multi-día (menos habitual, pero soportado)
            stmt = stmt.where(
                or_(
                    # Primer día: desde t_ini hasta final del día
                    and_(
                        ServicioAsignado.fecha == d_ini,
                        ServicioAsignado.hora_inicio >= t_ini,
                    ),
                    # Último día: desde comienzo del día hasta t_fin
                    and_(
                        ServicioAsignado.fecha == d_fin,
                        ServicioAsignado.hora_inicio < t_fin,
                    ),
                    # Días completos intermedios
                    and_(
                        ServicioAsignado.fecha > d_ini,
                        ServicioAsignado.fecha < d_fin,
                    ),
                )
            )

        return db.execute(stmt).scalars().all()

    def set_qr_info(
        self,
        db: Session,
        asignacion: ServicioAsignado,
        *,
        qr_last_value: str,
        qr_verified_at: datetime | None,
    ) -> ServicioAsignado:
        """Actualiza los campos de info de QR en la asignación."""
        asignacion.qr_last_value = qr_last_value
        asignacion.qr_verified_at = qr_verified_at
        db.add(asignacion)
        db.commit()
        db.refresh(asignacion)
        return asignacion    


crud_servicio_asignado = CRUDServicioAsignado()
