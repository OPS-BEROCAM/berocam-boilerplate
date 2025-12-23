from __future__ import annotations
from typing import List, Optional, Union, Any
from pydantic import BaseModel, Field, field_validator, ConfigDict, model_validator
from uuid import UUID
from datetime import date, time, datetime

class DireccionIn(BaseModel):
    """Dirección ya seleccionada para asociar la orden (solo id)."""
    model_config = ConfigDict(extra="ignore")

    id: UUID = Field(
        ...,
        description="ID de la dirección seleccionada previamente (obligatorio).",
    )


class DetalleServicioIn(BaseModel):
    # Requerido, pero lo rellenamos automáticamente si llega como id/servicio/nombre
    servicio_id: Union[UUID, str] = Field(
        ...,
        description="UUID del servicio obtenido del catálogo de servicios.",
    )

    cantidad: int = Field(
        ...,
        description="Cantidad/unidades del servicio (entero, mínimo 1).",
    )
    precio_unitario: Union[float, str] = Field(
        ...,
        description="Precio unitario del servicio (numérico o string numérico).",
    )
    total: Union[float, str] = Field(
        ...,
        description="Importe total de la línea; debe venir informado.",
    )
    descripcion: str = Field(
        ...,
        description="Descripción de la opción de servicio seleccionada.",
    )

    # Acepta claves extra (p. ej. 'id', 'servicio', 'nombre', 'precio', 'importe')
    model_config = ConfigDict(extra="allow")

    @model_validator(mode="before")
    @classmethod
    def _map_aliases(cls, values):
        """
        Si no viene 'servicio_id', mapear desde 'id' | 'servicio' | 'nombre'.
        También tolera payloads con 'precio'/'importe' en lugar de
        'precio_unitario'/'total'.
        """
        if isinstance(values, dict):
            # servicio_id ← id|servicio|nombre
            if "servicio_id" not in values:
                for alias in ("id", "servicio", "nombre"):
                    if values.get(alias) not in (None, ""):
                        values["servicio_id"] = values[alias]
                        break
            if "cantidad" not in values or values.get("cantidad") in (None, "", 0):
                values["cantidad"] = values.get("habitaciones", 1) or 1

            # Normaliza importes si llegan con otros nombres
            if "precio_unitario" not in values and values.get("precio") is not None:
                values["precio_unitario"] = values["precio"]
            if "precio_unitario" not in values and values.get("importe") is not None:
                values["precio_unitario"] = values["importe"]
            if "total" not in values and values.get("importe_total") is not None:
                values["total"] = values["importe_total"]
            if "total" not in values and values.get("costo") is not None:
                values["total"] = values["costo"]

        return values


class CotizacionLineaIn(BaseModel):
    servicio_id: Union[UUID, str] = Field(
        ...,
        description="UUID del servicio u otro identificador reconocido.",
    )
    opcion_servicio_id: Optional[Union[UUID, str]] = Field(
        default=None,
        description="Opción de servicio (si aplica).",
    )
    cantidad: Optional[int] = Field(
        default=1,
        description="Cantidad estimada para la línea (por defecto 1).",
    )
    total: Union[float, str] = Field(
        ...,
        description="Importe total calculado para la línea.",
    )
    mensaje: Optional[str] = Field(
        default=None,
        description="Texto descriptivo de la línea.",
    )

    model_config = ConfigDict(extra="allow")
    

    @model_validator(mode="before")
    @classmethod
    def _map_pricing_aliases(cls, values):
        if not isinstance(values, dict):
            return values

        # servicio_id aliases
        if values.get("servicio_id") in (None, ""):
            for k in ("service_id", "servicio", "id_servicio", "servicioId", "id"):
                if values.get(k) not in (None, ""):
                    values["servicio_id"] = values[k]
                    break

        # opcion_servicio_id aliases
        if values.get("opcion_servicio_id") in (None, ""):
            for k in ("opcion_id", "opcion", "opcionServicioId", "opcion_servicio"):
                if values.get(k) not in (None, ""):
                    values["opcion_servicio_id"] = values[k]
                    break

        # cantidad aliases
        if values.get("cantidad") in (None, "", 0):
            for k in ("quantity", "qty", "unidades"):
                if values.get(k) not in (None, "", 0):
                    values["cantidad"] = values[k]
                    break
            values.setdefault("cantidad", 1)

        # total aliases (lo que te está rompiendo ahora)
        if values.get("total") in (None, ""):
            for k in ("total_line", "total_linea", "importe_total", "subtotal", "importe"):
                if values.get(k) not in (None, ""):
                    values["total"] = values[k]
                    break

        # mensaje aliases
        if values.get("mensaje") in (None, ""):
            for k in ("descripcion_opcion", "descripcion", "message", "resumen"):
                if values.get(k) not in (None, ""):
                    values["mensaje"] = values[k]
                    break

        return values


class CotizacionIn(BaseModel):
    currency: str = Field(..., description="Moneda de la cotización (p. ej. EUR).")
    total: Union[float, str] = Field(..., description="Total de la cotización.")
    lineas: List[CotizacionLineaIn] = Field(
        ...,
        description="Líneas con servicio/opción y totales.",
    )
    mensaje_resumen: Optional[str] = Field(
        default=None,
        description="Resumen breve de la cotización.",
    )

    model_config = ConfigDict(extra="ignore")

    @model_validator(mode="before")
    @classmethod
    def _accept_pricing_shape(cls, values):
        if not isinstance(values, dict):
            return values

        # lineas <- servicios_solicitados (shape real del pricing)
        if not values.get("lineas"):
            for k in ("servicios_solicitados", "servicios", "items", "lines"):
                if isinstance(values.get(k), list) and values[k]:
                    values["lineas"] = values[k]
                    break

        # currency aliases
        if not values.get("currency"):
            for k in ("moneda", "currency_code"):
                if values.get(k):
                    values["currency"] = values[k]
                    break

        # total aliases o cálculo por sumatorio (si el pricing no trae total global)
        if values.get("total") in (None, ""):
            for k in ("importe_total", "total_cotizacion", "total_global", "total_amount"):
                if values.get(k) not in (None, ""):
                    values["total"] = values[k]
                    break

        if values.get("total") in (None, "") and isinstance(values.get("lineas"), list):
            s = 0.0
            for ln in values["lineas"]:
                if isinstance(ln, dict):
                    raw = ln.get("total") or ln.get("total_line") or ln.get("importe_total")
                    try:
                        s += float(raw) if raw not in (None, "") else 0.0
                    except Exception:
                        pass
            values["total"] = s  # evita que te pida "cotizacion.total" si el pricing no lo trae

        if values.get("mensaje_resumen") in (None, ""):
            for k in ("mensaje", "resumen", "summary"):
                if values.get(k):
                    values["mensaje_resumen"] = values[k]
                    break

        return values

    @model_validator(mode="after")
    def _require_lineas(self):
        if not self.lineas:
            raise ValueError("La cotizacion debe incluir al menos una linea.")
        return self


class OrdenIn(BaseModel):
    metodo_pago: str = Field(
        ...,
        description=(
            "Método de pago elegido por el usuario "
            "(efectivo, tarjeta, transferencia, bizum, etc.)"
        ),
    )
    resumen: str = Field(
        ...,
        description=(
            "Resumen generado por el agente de la orden, incluyendo cuenta, dirección, servicios, costes y fecha."
        ),
    )
    observaciones: str = Field(
        ...,
        description=(
            "Indicaciones del usuario para el servicio. Puede ser una cadena vacía "
            "si el usuario no añadió nada."
        ),
    )
    cotizacion: str = Field(
        ...,
        description=(
            "Explicación de lass cotizaciones de precios aprobadas por el usuario"
        ),
    )
    # AHORA requeridos: fecha, hora_inicio y zona
    fecha: Union[date, str] = Field(
        ...,
        description="Fecha programada del servicio (YYYY-MM-DD).",
    )
    hora_inicio: Union[time, str] = Field(
        ...,
        description="Hora de inicio deseada del servicio (HH:MM u HH:MM:SS).",
    )
    zona: Union[UUID, str] = Field(
        ...,
        description="Zona geográfica donde se realizará el servicio (id o nombre exacto).",
    )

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
        # deja que pydantic falle si es inválido en validación final
        return v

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

    @field_validator("metodo_pago", "resumen", "cotizacion", mode="before")
    @classmethod
    def campos_texto_obligatorios(cls, v):
        """
        Estos campos no pueden ser nulos ni cadenas vacías: el asistente debe
        haber generado un resumen, explicación de precios y método de pago
        antes de crear la orden.
        """
        if v is None:
            raise ValueError("Campo obligatorio.")
        s = str(v).strip()
        if not s:
            raise ValueError("No puede estar vacío.")
        return s


class GuiaOrden(BaseModel):
    """
    Sin argumentos
    """
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)


class CuentaRef(BaseModel):
    id: UUID = Field(..., description="ID de la cuenta seleccionada.")


class CreateOrdenArgs(BaseModel):
    """
    Argumentos de la tool `orden_upsert_tool` en modo creación.
    - confirmado: el LLM debe pedir confirmación humana antes de ejecutar.
    - cuenta (con id), direccion (con id), orden, servicios.
    """
    confirmado: bool = Field(
        default=False,
        description="True si ya hubo confirmación explícita del usuario; por defecto False.",
    )
    cuenta: CuentaRef = Field(
        ...,
        description="Cuenta de facturación seleccionada (debe incluir `id`).",
    )
    direccion: DireccionIn = Field(
        ...,
        description="Dirección seleccionada (debe incluir `id`).",
    )
    orden: OrdenIn = Field(
        ...,
        description="Datos de programación y resumen de la orden.",
    )
    cotizacion: Optional[CotizacionIn] = Field(
        ...,
        description="Cotización calculada (obligatoria para crear la orden).",
    )
    refs: Optional[dict[str, Any]] = Field(
        default=None,
        exclude=True,
        description="Metadata interna para el runtime (no enviada).",
    )
    @model_validator(mode="after")
    def _require_quote(self):
        if not self.cotizacion:
            raise ValueError("Debes indicar la cotizacion (obligatoria).")
        return self


class UpdateOrdenArgs(BaseModel):
    """
    Actualiza una orden existente y su asignación:
    - Reemplaza servicios si se envían.
    - Reprograma (fecha/hora) si se envían.
    - Cambia zona (por id o nombre) si se envía.
    - Observaciones opcional.
    No pide confirmación y no usa drafts/refs.
    """
    orden_id: Optional[UUID] = Field(
        default=None,
        description="ID de la orden a actualizar. Si no se envía, se infiere del contexto.",
    )

    # Servicios NUEVOS (reemplazan a los anteriores). Si no envías, se mantienen.
    cotizacion: Optional[CotizacionIn] = Field(
        default=None,
        description="Cotización calculada para reemplazar servicios (toma la primera línea).",
    )

    # Reprogramación / zona (opcionales)
    fecha: Optional[Union[date, str]] = Field(
        default=None,
        description="Nueva fecha (YYYY-MM-DD) si se reprograma.",
    )
    hora_inicio: Optional[Union[time, str]] = Field(
        default=None,
        description="Nueva hora de inicio (HH:MM u HH:MM:SS) si se reprograma.",
    )
    zona: Optional[Union[UUID, str]] = Field(
        default=None,
        description="Zona nueva por id o nombre; opcional.",
    )
    observaciones: Optional[str] = Field(
        default=None,
        description="Observaciones adicionales para la reprogramación.",
    )
    refs: Optional[dict[str, Any]] = Field(
        default=None,
        exclude=True,
        description="Metadata interna para el runtime (no enviada).",
    )

    @field_validator("orden_id", mode="before")
    @classmethod
    def _coerce_orden_id(cls, v):
        """
        Acepta placeholders tipo '<orden_id>' sin romper la validación.
        - Si viene None o '', deja None.
        - Si viene con '<' o '>' (placeholder), devuelve None.
        - Si es string UUID válido, lo deja; si no, permite que Pydantic
          lance el error normal.
        """
        if v is None:
            return None
        if isinstance(v, UUID):
            return v
        if isinstance(v, str):
            s = v.strip()
            if not s:
                return None
            # placeholder del grafo
            if s.startswith("<") or s.endswith(">") or s.lower() in {"<orden_id>", "orden_id"}:
                return None
        return v

    @model_validator(mode="after")
    def al_menos_un_cambio(self):
        if (
            self.cotizacion is None
            and self.fecha is None
            and self.hora_inicio is None
            and self.zona is None
            and (self.observaciones is None or not str(self.observaciones).strip())
        ):
            raise ValueError(
                "Debes indicar al menos un cambio: servicios, fecha, hora_inicio, "
                "zona u observaciones."
            )
        return self

