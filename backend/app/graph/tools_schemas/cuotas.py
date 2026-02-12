from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class ListarCuotasArgs(BaseModel):
    """
    Filtros opcionales para consultar cuotas de comunidad.
    """

    direccion_id: Optional[str] = Field(
        default=None,
        description=(
            "UUID de la dirección. Usa el id de `llm_ctx.views.address.address_list` "
            "o `llm_ctx.views.selected.selected_address_id` si ya existe una dirección seleccionada."
        ),
    )
    cuenta_id: Optional[str] = Field(
        default=None,
        description="UUID de la cuenta propietaria (opcional)."
    )
    anio: Optional[int] = Field(
        default=None,
        description="Año de la cuota (ej. 2026)."
    )
    mes: Optional[int] = Field(
        default=None,
        description="Mes de la cuota (1-12)."
    )
    estado_pago: Optional[str] = Field(
        default=None,
        description="Estado de pago: pendiente, pagada, impagada, anulada."
    )
    q: Optional[str] = Field(
        default=None,
        description="Texto libre para buscar en propietario/dirección (nombre, email, teléfono, calle...)."
    )
    limit: int = Field(
        default=100,
        description="Máximo de resultados a devolver (por defecto 100)."
    )
    offset: int = Field(
        default=0,
        description="Desplazamiento para paginación (por defecto 0)."
    )


class CuotaLineaOut(BaseModel):
    concepto: str
    descripcion: Optional[str]
    importe: str
    orden: int


class CuotaItem(BaseModel):
    id: str
    direccion_id: str
    direccion_label: str
    cuenta_id: str
    propietario_nombre: str
    estado_pago: str
    anio: int
    mes: int
    importe_total: str
    fecha_vencimiento: Optional[str]
    fecha_pago: Optional[str]
    tipo_pago: str
    notas: Optional[str]
    lineas: List[CuotaLineaOut]


class ListarCuotasResult(BaseModel):
    total: int
    items: List[CuotaItem]
    message: Optional[str] = None
