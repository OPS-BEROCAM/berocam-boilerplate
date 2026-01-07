# app/crud/crud_cuota.py
from __future__ import annotations

from typing import List, Optional, Union, Dict
from uuid import UUID
from decimal import Decimal

from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.models.cuota import (
    CuotaComunidad,
    CuotaComunidadLinea,
    EstadoCuota,
    TipoPagoCuota,
)
from app.models.cuenta import Cuenta
from app.models.direccion import Direccion
from app.schemas.cuota import CuotaCreate, CuotaUpdate


class CRUDCuota:
    """
    CRUD para cuotas de comunidad.
    Maneja también la creación/actualización de las líneas
    y el cálculo del importe_total.
    """

    # ===== Helpers internos =====

    def _recalcular_importe_total(self, cuota: CuotaComunidad) -> None:
        total = Decimal("0.00")
        for linea in cuota.lineas or []:
            if linea.importe is not None:
                total += Decimal(str(linea.importe))
        cuota.importe_total = total

    # ===== Métodos públicos =====

    def get(
        self,
        db: Session,
        cuota_id: UUID,
        empresa_id: UUID,
    ) -> Optional[CuotaComunidad]:
        return (
            db.query(CuotaComunidad)
            .filter(
                CuotaComunidad.id == cuota_id,
                CuotaComunidad.empresa_id == empresa_id,
            )
            .first()
        )

    def create(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        obj_in: CuotaCreate,
    ) -> CuotaComunidad:
        """
        Crea una cuota de comunidad con sus líneas.
        - Calcula importe_total como suma de las líneas.
        """
        # Construimos objeto CuotaComunidad
        cuota = CuotaComunidad(
            empresa_id=empresa_id,
            direccion_id=obj_in.direccion_id,
            cuenta_id=obj_in.cuenta_id,
            anio=obj_in.anio,
            mes=obj_in.mes,
            fecha_vencimiento=obj_in.fecha_vencimiento,
            estado_pago=obj_in.estado_pago,
            tipo_pago=obj_in.tipo_pago,
            notas=obj_in.notas,
        )

        # Añadimos líneas
        lineas_db: List[CuotaComunidadLinea] = []
        for idx, linea_in in enumerate(obj_in.lineas or []):
            linea = CuotaComunidadLinea(
                concepto=linea_in.concepto,
                descripcion=linea_in.descripcion,
                importe=linea_in.importe,
                orden=idx,
            )
            lineas_db.append(linea)

        cuota.lineas = lineas_db

        # Calculamos importe_total
        self._recalcular_importe_total(cuota)

        db.add(cuota)
        db.commit()
        db.refresh(cuota)
        return cuota

    def update(
        self,
        db: Session,
        *,
        cuota: CuotaComunidad,
        obj_in: CuotaUpdate,
    ) -> CuotaComunidad:
        """
        Actualiza una cuota:
        - puede cambiar dirección, cuenta, periodo, estado, tipo de pago, notas...
        - si se envían nuevas líneas, sustituye las existentes.
        - recalcula importe_total cuando cambian las líneas.
        """
        data = obj_in.model_dump(exclude_unset=True)

        # Campos simples
        for field in [
            "direccion_id",
            "cuenta_id",
            "anio",
            "mes",
            "fecha_vencimiento",
            "estado_pago",
            "tipo_pago",
            "fecha_pago",
            "notas",
        ]:
            if field in data:
                setattr(cuota, field, data[field])

        # Líneas: si 'lineas' viene en el update, reemplazamos
        if "lineas" in data and data["lineas"] is not None:
            nuevas_lineas = []
            for idx, linea_in in enumerate(data["lineas"] or []):
                l = CuotaComunidadLinea(
                    concepto=linea_in.concepto,
                    descripcion=linea_in.descripcion,
                    importe=linea_in.importe,
                    orden=idx,
                )
                nuevas_lineas.append(l)
            # reemplazamos la colección
            cuota.lineas.clear()
            cuota.lineas.extend(nuevas_lineas)

        # Recalcular total si hay líneas
        self._recalcular_importe_total(cuota)

        db.add(cuota)
        db.commit()
        db.refresh(cuota)
        return cuota

    def marcar_pagada(
        self,
        db: Session,
        *,
        cuota: CuotaComunidad,
        fecha_pago,
        tipo_pago: Optional[TipoPagoCuota] = None,
    ) -> CuotaComunidad:
        """
        Helper para marcar una cuota como pagada.
        """
        cuota.estado_pago = EstadoCuota.pagada
        cuota.fecha_pago = fecha_pago
        if tipo_pago is not None:
            cuota.tipo_pago = tipo_pago

        db.add(cuota)
        db.commit()
        db.refresh(cuota)
        return cuota

    def search(
        self,
        db: Session,
        *,
        empresa_id: UUID,
        direccion_id: Optional[UUID] = None,
        cuenta_id: Optional[UUID] = None,
        anio: Optional[int] = None,
        mes: Optional[int] = None,
        estado_pago: Optional[EstadoCuota] = None,
        q: Optional[str] = None,
        limit: int = 200,
        offset: int = 0,
    ) -> List[CuotaComunidad]:
        """
        Búsqueda de cuotas con varios filtros:
        - empresa (obligatorio)
        - dirección
        - cuenta
        - año / mes
        - estado de pago
        - q: texto libre que busca en propietario y dirección
        """
        query = (
            db.query(CuotaComunidad)
            .filter(CuotaComunidad.empresa_id == empresa_id)
        )

        if direccion_id:
            query = query.filter(CuotaComunidad.direccion_id == direccion_id)

        if cuenta_id:
            query = query.filter(CuotaComunidad.cuenta_id == cuenta_id)

        if anio:
            query = query.filter(CuotaComunidad.anio == anio)

        if mes:
            query = query.filter(CuotaComunidad.mes == mes)

        if estado_pago:
            query = query.filter(CuotaComunidad.estado_pago == estado_pago)

        if q:
            q_clean = q.strip()
            if q_clean:
                pattern = f"%{q_clean}%"
                # join con cuenta y dirección para buscar por propietario/dirección
                query = (
                    query.join(Cuenta, CuotaComunidad.cuenta)
                         .join(Direccion, CuotaComunidad.direccion)
                         .filter(
                             or_(
                                 Cuenta.nombre.ilike(pattern),
                                 Cuenta.apellido_1.ilike(pattern),
                                 Cuenta.apellido_2.ilike(pattern),
                                 Cuenta.email.ilike(pattern),
                                 Cuenta.telefono.ilike(pattern),
                                 Direccion.calle.ilike(pattern),
                                 Direccion.etiqueta.ilike(pattern),
                                 Direccion.referencia.ilike(pattern),
                                 Direccion.poblacion.ilike(pattern),
                                 Direccion.provincia.ilike(pattern),
                             )
                         )
                )

        query = query.order_by(
            CuotaComunidad.anio.desc(),
            CuotaComunidad.mes.desc(),
            CuotaComunidad.created_at.desc(),
        )

        if offset:
            query = query.offset(offset)
        if limit:
            query = query.limit(limit)

        return query.all()

    def remove_by_cuenta(
        self,
        db: Session,
        *,
        cuenta_id: UUID,
        empresa_id: UUID,
    ) -> int:
        """
        Elimina todas las cuotas asociadas a una cuenta dentro de la empresa.
        Devuelve el número de cuotas eliminadas.
        """
        cuotas = (
            db.query(CuotaComunidad)
            .filter(
                CuotaComunidad.cuenta_id == cuenta_id,
                CuotaComunidad.empresa_id == empresa_id,
            )
            .all()
        )

        removed = 0
        for cuota in cuotas:
            db.delete(cuota)
            removed += 1

        if removed:
            db.commit()

        return removed
    
    # ===== obtener cuotas agrupadas por dirección =====

    def get_by_direccion_ids(
        self,
        db: Session,
        *,
        direccion_ids: List[Union[UUID, str]],
        empresa_id: Optional[UUID] = None,
    ) -> Dict[str, List[CuotaComunidad]]:
        """
        Devuelve un dict {str(direccion_id): [CuotaComunidad, ...]} para las
        direcciones indicadas.

        - Si se pasa empresa_id, se filtra también por empresa (multi-tenant safe).
        - Pensado para enriquecer el contexto del LLM con estado de pago
          por dirección.
        """
        if not direccion_ids:
            return {}

        ids_norm = [str(d) for d in direccion_ids]

        query = db.query(CuotaComunidad).filter(
            CuotaComunidad.direccion_id.in_(ids_norm)
        )

        if empresa_id:
            query = query.filter(CuotaComunidad.empresa_id == empresa_id)

        rows = query.all()

        by_dir: Dict[str, List[CuotaComunidad]] = {}
        for cuota in rows:
            key = str(cuota.direccion_id)
            by_dir.setdefault(key, []).append(cuota)

        return by_dir 


crud_cuota = CRUDCuota()
