# app/crud/orden_servicio.py

from typing import List, Optional
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session, selectinload

from app.models.cuenta import Cuenta
from app.models.direccion import Direccion
from app.models.detalle_orden_servicio import DetalleOrdenServicio
from app.models.orden_servicio import OrdenServicio
from app.models.servicio import Servicio
from app.schemas.orden_servicio import (
    OrdenServicioCreate,
    OrdenServicioUpdate,
    EstadoOrden,
)


class CRUDOrdenServicio:
    # ---------- Crear ----------
    def create(
        self,
        db: Session,
        obj_in: OrdenServicioCreate,
        user_id: UUID,
        empresa_id: UUID,
    ) -> OrdenServicio:

        # 1) Validar cuenta
        cuenta_id = getattr(obj_in, "cuenta_id", None)
        cuenta = db.query(Cuenta).filter(
            Cuenta.id == cuenta_id,
            Cuenta.empresa_id == empresa_id,
        ).first()
        if not cuenta:
            raise HTTPException(status_code=400, detail="Cuenta no válida o no pertenece a la empresa.")

        # 2) Validar dirección
        direccion = db.query(Direccion).filter(
            Direccion.id == obj_in.direccion_id,
            Direccion.empresa_id == empresa_id,
        ).first()
        if not direccion:
            raise HTTPException(status_code=400, detail="Dirección no válida o no pertenece a la cuenta y empresa.")

        # 3) Validar servicios de los detalles
        for d in (obj_in.detalles or []):
            srv = db.query(Servicio).filter(
                Servicio.id == d.servicio_id,
                Servicio.empresa_id == empresa_id,
            ).first()
            if not srv:
                raise HTTPException(status_code=400, detail=f"Servicio {d.servicio_id} no pertenece a la empresa.")

        # 4) Crear la orden (NO pasar fecha/hora/zona, no existen en el modelo)
        orden = OrdenServicio(
            user_id=user_id,
            cuenta_id=cuenta_id,
            direccion_id=obj_in.direccion_id,
            empresa_id=empresa_id,
            observaciones=obj_in.observaciones,
            metodo_pago=obj_in.metodo_pago,
            resumen=obj_in.resumen,
            codigo=obj_in.codigo,
        )
        db.add(orden)
        db.flush()  # para obtener orden.id

        # 5) Insertar detalles
        for d in (obj_in.detalles or []):
            det = DetalleOrdenServicio(
                orden_id=orden.id,
                empresa_id=empresa_id,
                servicio_id=d.servicio_id,
                cantidad=d.cantidad,
                # Ajusta estos campos a los de tu modelo real de detalle:
                precio_unitario=getattr(d, "precio_unitario", 0),
                total=(d.total if getattr(d, "total", None) is not None else d.cantidad * getattr(d, "precio_unitario", 0)),
                descripcion=d.descripcion,
                opcion_servicio_id=d.opcion_servicio_id,
            )
            db.add(det)

        db.commit()
        db.refresh(orden)
        return orden

    # ---------- Listar por empresa ----------
    def get_all_by_empresa(self, db: Session, empresa_id: UUID) -> List[OrdenServicio]:
        return (
            db.query(OrdenServicio)
            .options(
                selectinload(OrdenServicio.cuenta),  # cuenta.nombre
                selectinload(OrdenServicio.direccion),  # direccion.etiqueta
                selectinload(OrdenServicio.detalles).selectinload(
                    DetalleOrdenServicio.opcion_servicio
                ),
                # selectinload(OrdenServicio.asignacion), # opcional)
            )
            .filter(OrdenServicio.empresa_id == empresa_id)
            .all()
        )

    # ---------- Obtener por id+empresa ----------
    def get_by_id(self, db: Session, orden_id: UUID, empresa_id: UUID) -> Optional[OrdenServicio]:
        return (
            db.query(OrdenServicio)
            .options(
                selectinload(OrdenServicio.cuenta),
                selectinload(OrdenServicio.direccion),
                selectinload(OrdenServicio.detalles).selectinload(
                    DetalleOrdenServicio.opcion_servicio
                ),
                # selectinload(OrdenServicio.asignacion), # opcional
            )
            .filter(
                OrdenServicio.id == orden_id,
                OrdenServicio.empresa_id == empresa_id,
            )
            .first()
        )

    # ---------- Update ----------
    def update(
        self,
        db: Session,
        obj_in: OrdenServicioUpdate,
        orden_id: UUID,
        empresa_id: UUID,
    ) -> OrdenServicio:
        orden = db.query(OrdenServicio).filter(
            OrdenServicio.id == orden_id,
            OrdenServicio.empresa_id == empresa_id,
        ).first()
        if not orden:
            raise HTTPException(status_code=404, detail="Orden no encontrada")

        payload = obj_in.model_dump(exclude_unset=True)

        # Validar cuenta si cambia
        if "cuenta_id" in payload and payload["cuenta_id"] is not None:
            cuenta = db.query(Cuenta).filter(
                Cuenta.id == payload["cuenta_id"],
                Cuenta.empresa_id == empresa_id,
            ).first()
            if not cuenta:
                raise HTTPException(status_code=400, detail="Cuenta no válida para esta empresa")

        # Validar dirección si cambia
        if "direccion_id" in payload and payload["direccion_id"] is not None:
            cuenta_id_ref = payload.get("cuenta_id", orden.cuenta_id)
            direccion_q = db.query(Direccion).filter(
                Direccion.id == payload["direccion_id"],
                Direccion.empresa_id == empresa_id,
                Direccion.cuenta_id == cuenta_id_ref,
            )
            if not direccion_q.first():
                raise HTTPException(status_code=400, detail="Dirección no válida para la cuenta y empresa")

        # Reemplazo completo de detalles si viene `detalles`
        if "detalles" in payload and payload["detalles"] is not None:
            nuevos = payload["detalles"]

            for d in nuevos:
                srv = db.query(Servicio).filter(
                    Servicio.id == d.servicio_id,
                    Servicio.empresa_id == empresa_id,
                ).first()
                if not srv:
                    raise HTTPException(status_code=400, detail=f"Servicio {d.servicio_id} no pertenece a la empresa.")

            # Eliminar existentes
            db.query(DetalleOrdenServicio).filter(
                DetalleOrdenServicio.orden_id == orden.id
            ).delete(synchronize_session=False)

            # Insertar nuevos
            for d in nuevos:
                det = DetalleOrdenServicio(
                    orden_id=orden.id,
                    empresa_id=empresa_id,
                    servicio_id=d.servicio_id,
                    cantidad=d.cantidad,
                    precio_unitario=getattr(d, "precio_unitario", 0),
                    total=(d.total if getattr(d, "total", None) is not None else d.cantidad * getattr(d, "precio_unitario", 0)),
                    descripcion=d.descripcion,
                    opcion_servicio_id=getattr(d, "opcion_servicio_id", None),
                )
                db.add(det)

        payload.pop("detalles", None)

        for field, value in payload.items():
            setattr(orden, field, value)

        db.commit()
        return self.get_by_id(db, orden_id=orden.id, empresa_id=empresa_id)

    # ---------- Set estado ----------
    def set_estado(self, db: Session, orden_id: UUID, estado: EstadoOrden) -> OrdenServicio:
        orden = db.query(OrdenServicio).filter(OrdenServicio.id == orden_id).first()
        if not orden:
            raise HTTPException(status_code=404, detail="Orden no encontrada")
        orden.estado = estado.value if hasattr(estado, "value") else str(estado)
        db.commit()
        db.refresh(orden)
        return orden

    # ---------- Eliminar ----------
    def remove(self, db: Session, orden_id: UUID) -> None:
        orden = db.query(OrdenServicio).filter(OrdenServicio.id == orden_id).first()
        if orden:
            db.delete(orden)
            db.commit()

    # ---------- Listar por cuenta ----------
    def get_all_by_cuenta(self, db: Session, cuenta_id: UUID, empresa_id: UUID) -> List[OrdenServicio]:
        return (
            db.query(OrdenServicio)
            .options(
                selectinload(OrdenServicio.cuenta),
                selectinload(OrdenServicio.direccion),
                selectinload(OrdenServicio.detalles).selectinload(
                    DetalleOrdenServicio.opcion_servicio
                ),
            )
            .filter(
                OrdenServicio.cuenta_id == cuenta_id,
                OrdenServicio.empresa_id == empresa_id,
            )
            .all()
        )


crud_orden_servicio = CRUDOrdenServicio()
