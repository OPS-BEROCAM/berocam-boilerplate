from sqlalchemy.orm import Session
from uuid import UUID
from typing import List, Optional
from fastapi import HTTPException
from app.models.cliente import Cliente
from app.models.direccion_cliente import DireccionCliente   
from app.models.orden_servicio import OrdenServicio
from app.schemas.orden_servicio import (
    OrdenServicioCreate,
    OrdenServicioUpdate,
)

class CRUDOrdenServicio:
    # Crear una nueva orden de servicio

    def create(
        self,
        db: Session,
        obj_in: OrdenServicioCreate,
        user_id: UUID,
        empresa_id: UUID
    ) -> OrdenServicio:

        # Verifica que el cliente exista y pertenezca a la empresa
        cliente = db.query(Cliente).filter(
            Cliente.id == obj_in.cliente_id,
            Cliente.empresa_id == empresa_id
        ).first()
        if not cliente:
            raise HTTPException(status_code=400, detail="Cliente no válido o no pertenece a la empresa.")

        # Verifica que la dirección exista y pertenezca al cliente y empresa
        direccion = db.query(DireccionCliente).filter(
            DireccionCliente.id == obj_in.direccion_id,
            DireccionCliente.cliente_id == obj_in.cliente_id,
            DireccionCliente.empresa_id == empresa_id
        ).first()
        if not direccion:
            raise HTTPException(status_code=400, detail="Dirección no válida o no pertenece al cliente y empresa.")

        # Si todo está bien, crea la orden
        orden = OrdenServicio(
            user_id=user_id,
            cliente_id=obj_in.cliente_id,
            direccion_id=obj_in.direccion_id,
            empresa_id=empresa_id,
            observaciones=obj_in.observaciones
        )
        db.add(orden)
        db.commit()
        db.refresh(orden)
        return orden
    
    # Obtener todas las órdenes de una empresa
    def get_all_by_empresa(
        self,
        db: Session,
        empresa_id: UUID
    ) -> List[OrdenServicio]:
        return db.query(OrdenServicio).filter(
            OrdenServicio.empresa_id == empresa_id
        ).all()

    # Obtener una orden por ID y empresa
    def get_by_id(
        self,
        db: Session,
        orden_id: UUID,
        empresa_id: UUID
    ) -> Optional[OrdenServicio]:
        return db.query(OrdenServicio).filter(
            OrdenServicio.id == orden_id,
            OrdenServicio.empresa_id == empresa_id
        ).first()

    # Actualizar parcialmente una orden
    def update(
    self,
    db: Session,
    obj_in: OrdenServicioUpdate,
    orden_id: UUID,
    empresa_id: UUID
) -> OrdenServicio:
        orden = db.query(OrdenServicio).filter(OrdenServicio.id == orden_id).first()
        if not orden:
            raise HTTPException(status_code=404, detail="Orden no encontrada")

        # Validar cliente si se va a actualizar
        if obj_in.cliente_id is not None:
            cliente = db.query(Cliente).filter(
                Cliente.id == obj_in.cliente_id,
                Cliente.empresa_id == empresa_id
            ).first()
            if not cliente:
                raise HTTPException(status_code=400, detail="Cliente no válido para esta empresa")
        
        # Validar dirección si se va a actualizar
        if obj_in.direccion_id is not None:
            direccion = db.query(DireccionCliente).filter(
                DireccionCliente.id == obj_in.direccion_id,
                DireccionCliente.empresa_id == empresa_id,
            )
            if obj_in.cliente_id is not None:
                direccion = direccion.filter(DireccionCliente.cliente_id == obj_in.cliente_id)
            else:
                direccion = direccion.filter(DireccionCliente.cliente_id == orden.cliente_id)

            if not direccion.first():
                raise HTTPException(status_code=400, detail="Dirección no válida para el cliente y empresa")

        # Actualizar campos
        for field, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(orden, field, value)

        db.commit()
        db.refresh(orden)
        return orden

    # Eliminar una orden
    def remove(
        self,
        db: Session,
        orden_id: UUID
    ) -> None:
        orden = db.query(OrdenServicio).filter(
            OrdenServicio.id == orden_id
        ).first()
        if orden:
            db.delete(orden)
            db.commit()

    # Obtener todas las órdenes de un cliente, filtrando por empresa
    def get_all_by_cliente(
        self,
        db: Session,
        cliente_id: UUID,
        empresa_id: UUID
    ) -> List[OrdenServicio]:
        return db.query(OrdenServicio).filter(
            OrdenServicio.cliente_id == cliente_id,
            OrdenServicio.empresa_id == empresa_id
        ).all()

crud_orden_servicio = CRUDOrdenServicio()
