from __future__ import annotations
from typing import List, Optional, Union, Literal,Any
from uuid import UUID
from pydantic import BaseModel, Field, field_validator, model_validator  
from datetime import date, time, datetime

    
class CuentaDraft(BaseModel):

     # Discriminador: obliga a que esta tool se use para 'billing_account'
    entity: Literal["billing_account"] = Field(
        description="Discriminador obligatorio. Debe ser 'billing_account'."
    )
    nombre: str = Field(..., description="Nombre  en la cuenta de facturación (obligatorio). ")
    apellido_1: Optional[str] = Field(default=None, description="Primer apellido asociado a la cuenta de facturación.")
    apellido_2: Optional[str] = Field(default=None, description="Segundo apellido asociado a la cuenta de facturación.")
    email: Optional[str] = Field(default=None, description="Correo electrónico de contacto de la cuenta de facturación (formato libre, valida tu lógica).")
    telefono: Optional[str] = Field(default=None, description="Teléfono de contacto de la cuenta de facturación (puede incluir prefijo internacional).")
    tipo: Optional[str] = Field(default="persona", description="Tipo de cuenta: 'persona' o 'empresa'. Por defecto 'persona'.")
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)

    @field_validator("nombre", mode="before")
    @classmethod
    def strip_nombre(cls, v):
        v = v.strip() if isinstance(v, str) else v
        if not v:
            raise ValueError("nombre es obligatorio")
        return v

class DireccionDraft(BaseModel):
    etiqueta: Optional[str] = Field(default=None, description="Identifca la propiead, porjemplo Nombre de Torre y Número de Apartamenteo")
    calle: Optional[str] = Field(default=None, description="Nombre de la vía o calle.")
    numero_calle: Optional[int] = Field(default=None, description="Número de portal, si aplica.")
    referencia: Optional[str] = Field(default=None, description="Referencias adicionales para localizar la dirección (p.ej. 'frente al parque').")
    sector: Optional[str] = Field(default=None, description="Barrio/sector/zona dentro de la ciudad.")
    poblacion: Optional[str] = Field(default=None, description="Ciudad o población.")
    provincia: Optional[str] = Field(default=None, description="Provincia/estado/departamento.")
    codigo_postal: Optional[str] = Field(default=None, description="Código postal o ZIP.")
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)


class DetalleServicioDraft(BaseModel):
    servicio_id: Optional[Union[UUID, str]] = Field(
        default=None,
        description=(
            "UUID del servicio (también puede venir como str). "
            "Si hay cotización seleccionada en `llm_ctx.views.selected.selected_quotation`, "
            "usa su `servicios_solicitados[*].servicio_id`. VIEW=selected.selected_quotation"
        ),
    )
    nombre: Optional[str] = Field(default=None, description="Nombre de catálogo del servicio.")
    cantidad: int = Field(1, description="Cantidad/unidades del servicio. Por defecto 1.")
    descripcion: Optional[str] = Field(default=None, description="Detalles de tarificación del servicio (nº de habitaciones, m2, ...)")
    precio_unitario: Optional[float] = Field(0.0, description="Precio unitario del servicio (opcional).")
    total: Optional[float] = Field(0.0, description="Importe total del renglón (opcional; puede calcularse como cantidad × precio_unitario).")
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)

    @model_validator(mode="before")
    def _coerce_from_primitive(cls, v):
        """
        Permite que un ítem del array 'servicios' sea:
        - un string: se convierte a {"nombre": "<string>"}
        - un dict: mapea 'precio' -> 'precio_unitario' si falta
        """
        if isinstance(v, str):
            s = v.strip()
            return {"nombre": s} if s else {}
        if isinstance(v, dict):
            d = dict(v)
            if "precio_unitario" not in d and "precio" in d and d.get("precio") is not None:
                d["precio_unitario"] = d["precio"]
            return d
        return v

class OrdenDraft(BaseModel):
    observaciones: Optional[str] = Field(default=None, description="Notas u observaciones generales de la orden.")
    servicios: List[DetalleServicioDraft] = Field(default_factory=list, description="Listado de servicios que componen la orden (al menos uno).")
    fecha: Optional[Union[date, str]] = Field(default=None, description="Fecha solicitada para el servicio (date o string en formato 'YYYY-MM-DD' o 'DD/MM/YYYY').")
    hora_inicio: Optional[Union[time, str]] = Field(default=None, description="Hora de inicio solicitada (time o string 'HH:MM' o 'HH:MM:SS').")
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)


    
    @field_validator("servicios")
    @classmethod
    def requiere_servicios(cls, v: List[DetalleServicioDraft]):
        if not v:
            raise ValueError("Debes indicar al menos un servicio")
        return v

    @field_validator("fecha", mode="before")
    @classmethod
    def _coerce_fecha(cls, v):
        if v is None or isinstance(v, date):
            return v
        s = str(v).strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(s, fmt).date()
            except Exception:
                pass
        return v  # deja que pydantic falle si es inválido

    @field_validator("hora_inicio", mode="before")
    @classmethod
    def _coerce_hora(cls, v):
        if v is None or isinstance(v, time):
            return v
        s = str(v).strip()
        for fmt in ("%H:%M", "%H:%M:%S"):
            try:
                return datetime.strptime(s, fmt).time().replace(microsecond=0)
            except Exception:
                pass
        return v
