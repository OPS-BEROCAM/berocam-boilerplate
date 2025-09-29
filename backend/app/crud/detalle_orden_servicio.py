from __future__ import annotations
from typing import List, Optional
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select, delete

from app.models.detalle_orden_servicio import DetalleOrdenServicio
from app.models.servicio import Servicio
from app.models.opcion_servicio import OpcionServicio  # <-- NUEVO
from app.schemas.detalle_orden_servicio import (
    DetalleOrdenServicioCreate,
    DetalleOrdenServicioUpdate,
)


class CRUDDetalleOrdenServicio:

    # ---------- Helpers internos ----------

    def _validate_servicios_pertenecen_a_empresa(
        self,
        db: Session,
        servicio_ids: List[UUID],
        empresa_id: UUID,
    ) -> None:
        """Asegura que todos los servicios pertenecen a la empresa."""
        if not servicio_ids:
            return
        servicios = db.execute(
            select(Servicio).where(
                Servicio.id.in_(servicio_ids),
                Servicio.empresa_id == empresa_id,
            )
        ).scalars().all()

        if len(servicios) != len(set(servicio_ids)):
            raise HTTPException(
                status_code=400,
                detail="Alguno de los servicios no pertenece a la empresa."
            )

    def _validate_opcion(
        self,
        db: Session,
        *,
        opcion_id: Optional[UUID],
        empresa_id: UUID,
        servicio_id: Optional[UUID] = None,
    ) -> None:
        """
        Valida que la opción exista y pertenezca a la empresa; si se provee servicio_id,
        que la opción corresponda a ese servicio.
        """
        q = (select(OpcionServicio)
        .join(Servicio, Servicio.id == OpcionServicio.servicio_id)
        .where(
                OpcionServicio.id == opcion_id,
                OpcionServicio.servicio_id == servicio_id,
                Servicio.empresa_id == empresa_id,  # la empresa se valida vía Servicio
            )
        )

        row = db.execute(q).scalar_one_or_none()   # ✅ ejecutar primero
        if row is None:
            raise HTTPException(
                status_code=400,
                detail="La opción seleccionada no pertenece al servicio o a la empresa."
            )

    def _compute_totales(
        self,
        cantidad: Optional[int],
        precio_unitario: Optional[float],
        total: Optional[float],
    ) -> tuple[int, float, float]:
        """Normaliza cantidad, precio_unitario y total."""
        c = int(cantidad) if cantidad is not None else 1
        pu = float(precio_unitario) if precio_unitario is not None else 0.0
        # Si total viene None, lo calculamos; si viene, lo respetamos
        t = float(total) if total is not None else round(c * pu, 2)
        return c, pu, t

    # ---------- Lectura ----------

    def get_by_orden(
        self,
        db: Session,
        orden_id: UUID,
        empresa_id: UUID,
    ) -> List[DetalleOrdenServicio]:
        return db.execute(
            select(DetalleOrdenServicio)
            .options(
                selectinload(DetalleOrdenServicio.opcion_servicio)  # <-- NUEVO: carga opción
            )
            .where(
                DetalleOrdenServicio.orden_id == orden_id,
                DetalleOrdenServicio.empresa_id == empresa_id,
            )
        ).scalars().all()

    def get(
        self,
        db: Session,
        detalle_id: UUID,
        empresa_id: UUID,
    ) -> Optional[DetalleOrdenServicio]:
        return db.execute(
            select(DetalleOrdenServicio)
            .options(
                selectinload(DetalleOrdenServicio.opcion_servicio)  # <-- NUEVO: carga opción
            )
            .where(
                DetalleOrdenServicio.id == detalle_id,
                DetalleOrdenServicio.empresa_id == empresa_id,
            )
        ).scalar_one_or_none()

    # ---------- Creación ----------

    def create_many_for_orden(
        self,
        db: Session,
        *,
        orden_id: UUID,
        empresa_id: UUID,
        detalles: List[DetalleOrdenServicioCreate],
    ) -> List[DetalleOrdenServicio]:
        """Crea varios detalles para una orden (sin tocar los existentes)."""

        # Validación de pertenencia de servicios
        self._validate_servicios_pertenecen_a_empresa(
            db, [d.servicio_id for d in detalles], empresa_id
        )
        # Validación de opciones
        for d in detalles:
            self._validate_opcion(
                db,
                opcion_id=getattr(d, "opcion_servicio_id", None),
                empresa_id=empresa_id,
                servicio_id=d.servicio_id,
            )

        creados: List[DetalleOrdenServicio] = []
        for d in detalles:
            cantidad, precio_unitario, total = self._compute_totales(
                d.cantidad, d.precio_unitario, d.total
            )
            db_obj = DetalleOrdenServicio(
                orden_id=orden_id,
                servicio_id=d.servicio_id,
                opcion_servicio_id=getattr(d, "opcion_servicio_id", None),  # <-- NUEVO
                descripcion=d.descripcion,
                cantidad=cantidad,
                precio_unitario=precio_unitario,
                total=total,
                empresa_id=empresa_id,
            )
            db.add(db_obj)
            creados.append(db_obj)

        db.commit()
        for obj in creados:
            db.refresh(obj)
        return creados

    def replace_all_for_orden(
        self,
        db: Session,
        *,
        orden_id: UUID,
        empresa_id: UUID,
        nuevos: List[DetalleOrdenServicioCreate],
    ) -> List[DetalleOrdenServicio]:
        """
        Reemplaza *todos* los detalles de una orden por los nuevos.
        Útil si editas la cesta de servicios completa.
        """
        # Validación de pertenencia de servicios
        self._validate_servicios_pertenecen_a_empresa(
            db, [d.servicio_id for d in nuevos], empresa_id
        )
        # Validación de opciones
        for d in nuevos:
            self._validate_opcion(
                db,
                opcion_id=getattr(d, "opcion_servicio_id", None),
                empresa_id=empresa_id,
                servicio_id=d.servicio_id,
            )

        # Borrar actuales
        db.execute(
            delete(DetalleOrdenServicio).where(
                DetalleOrdenServicio.orden_id == orden_id,
                DetalleOrdenServicio.empresa_id == empresa_id,
            )
        )
        db.commit()

        # Crear nuevos
        return self.create_many_for_orden(
            db, orden_id=orden_id, empresa_id=empresa_id, detalles=nuevos
        )

    # ---------- Actualización ----------

    def update(
        self,
        db: Session,
        *,
        detalle_id: UUID,
        empresa_id: UUID,
        obj_in: DetalleOrdenServicioUpdate,
    ) -> DetalleOrdenServicio:
        db_obj = self.get(db, detalle_id, empresa_id)
        if not db_obj:
            raise HTTPException(status_code=404, detail="Detalle no encontrado")

        # Si cambia la opción, validar que pertenezca a la empresa y (si es posible) al mismo servicio
        if hasattr(obj_in, "opcion_servicio_id"):
            self._validate_opcion(
                db,
                opcion_id=getattr(obj_in, "opcion_servicio_id"),
                empresa_id=empresa_id,
                servicio_id=db_obj.servicio_id,  # el servicio de este detalle
            )

        # Campos simples
        if obj_in.descripcion is not None:
            db_obj.descripcion = obj_in.descripcion
        if obj_in.cantidad is not None:
            db_obj.cantidad = obj_in.cantidad
        if obj_in.precio_unitario is not None:
            db_obj.precio_unitario = obj_in.precio_unitario
        if obj_in.total is not None:
            db_obj.total = obj_in.total
        if obj_in.opcion_servicio_id is not None:
            if obj_in.opcion_servicio_id:
                # valida contra el servicio de la línea y la empresa
                self._validate_opcion(
                    db,
                    opcion_id=obj_in.opcion_servicio_id,
                    servicio_id=db_obj.servicio_id,
                    empresa_id=empresa_id,
                )
                db_obj.opcion_servicio_id = obj_in.opcion_servicio_id
            else:
                # limpiar opción si viene ""/null
                db_obj.opcion_servicio_id = None

        # Recalcular total si el cliente no lo envió explícitamente
        if obj_in.total is None and (obj_in.cantidad is not None or obj_in.precio_unitario is not None):
            db_obj.total = round((db_obj.cantidad or 1) * float(db_obj.precio_unitario or 0.0), 2)

        db.commit()
        db.refresh(db_obj)
        return db_obj

    # ---------- Eliminación ----------

    def remove(
        self,
        db: Session,
        *,
        detalle_id: UUID,
        empresa_id: UUID,
    ) -> None:
        db_obj = self.get(db, detalle_id, empresa_id)
        if not db_obj:
            return
        db.delete(db_obj)
        db.commit()

    def remove_all_for_orden(
        self,
        db: Session,
        *,
        orden_id: UUID,
        empresa_id: UUID,
    ) -> None:
        db.execute(
            delete(DetalleOrdenServicio).where(
                DetalleOrdenServicio.orden_id == orden_id,
                DetalleOrdenServicio.empresa_id == empresa_id,
            )
        )
        db.commit()


crud_detalle_orden_servicio = CRUDDetalleOrdenServicio()
