from __future__ import annotations
from typing import List, Optional, Union, Any
from enum import Enum as PyEnum
import re
from pydantic import BaseModel, Field, field_validator, ConfigDict, model_validator
from uuid import UUID
from datetime import date, time, datetime
from app.schemas.orden_servicio import MetodoPago

class DireccionIn(BaseModel):
    """Dirección ya seleccionada para asociar la orden (solo id)."""
    model_config = ConfigDict(extra="ignore")

    id: UUID = Field(
        ...,
        description=(
            "ID de la dirección seleccionada previamente (obligatorio). "
            "Usa el id de `llm_ctx.views.address.address_list` "
            "(o `llm_ctx.views.selected.selected_address_id` si ya hay una dirección seleccionada). "
            "VIEW=address.address_list"
        ),
    )


class DetalleServicioIn(BaseModel):
    # Requerido, pero lo rellenamos automáticamente si llega como id/servicio/nombre
    servicio_id: Union[UUID, str] = Field(
        ...,
        description=(
            "UUID del servicio. Si hay cotización seleccionada en "
            "`llm_ctx.views.selected.selected_quotation`, usa su "
            "`servicios_solicitados[*].servicio_id`. Si no, usa el id del catálogo de negocio "
            "(no está en llm_ctx.views). VIEW=selected.selected_quotation"
        ),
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
    """
    Línea de cotización de entrada. opcion_servicio_id es opcional
    para tolerar payloads que no lo traen; se rellenará con la cotización canónica.
    """
    servicio_id: Union[UUID, str] = Field(
        ...,
        description=(
            "UUID del servicio u otro identificador reconocido. Si hay cotización seleccionada en "
            "`llm_ctx.views.selected.selected_quotation`, usa su "
            "`servicios_solicitados[*].servicio_id`. VIEW=selected.selected_quotation"
        ),
    )
    opcion_servicio_id: Optional[Union[UUID, str]] = Field(
        default=None,
        description=(
            "Opción de servicio seleccionada (puede faltar en entrada). "
            "Si existe, úsala desde `llm_ctx.views.selected.selected_quotation` "
            "(`servicios_solicitados[*].opcion_servicio_id`). VIEW=selected.selected_quotation"
        ),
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

    model_config = ConfigDict(extra="ignore")

    @model_validator(mode="before")
    @classmethod
    def _map_aliases(cls, values: Any):
        """Normaliza posibles alias que devuelve la tool de cotización."""
        if isinstance(values, dict):
            if values.get("cantidad") in (None, "") and values.get("quantity") is not None:
                values["cantidad"] = values.get("quantity")
            if values.get("total") in (None, ""):
                for k in ("importe_total", "costo", "importe"):
                    if values.get(k) not in (None, ""):
                        values["total"] = values.get(k)
                        break
        return values


class CotizacionIn(BaseModel):
    """Cotización de entrada (relajada) para crear orden."""

    currency: str = Field(..., description="Moneda de la cotización (p. ej. EUR).")
    total: Union[float, str] = Field(..., description="Total de la cotización.")
    servicios_solicitados: List[CotizacionLineaIn] = Field(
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
    def _normalize_payload(cls, values: Any):
        """Alinea variantes de payload de cotización.

        Acepta alias `lineas` -> `servicios_solicitados` y `moneda` -> `currency`,
        e inyecta servicio_id global si falta en alguna línea.
        """
        if isinstance(values, dict):
            # Alias de `servicios_solicitados`
            if "servicios_solicitados" not in values and values.get("lineas") is not None:
                values["servicios_solicitados"] = values.get("lineas")

            # Alias de moneda
            if "currency" not in values and values.get("moneda") is not None:
                values["currency"] = values.get("moneda")

            # Si viene un servicio_id global, rellena las líneas que no lo incluyan
            fallback_servicio_id = (
                values.get("servicio_id")
                or values.get("service_id")
                or values.get("tipo_servicio_id")
            )
            lines = values.get("servicios_solicitados")
            if fallback_servicio_id and isinstance(lines, list):
                for line in lines:
                    if isinstance(line, dict) and not line.get("servicio_id"):
                        line["servicio_id"] = fallback_servicio_id

        return values


class OrdenIn(BaseModel):
    metodo_pago: MetodoPago = Field(
        ...,
        description=(
            "Método de pago elegido por el usuario. "
            "Valores válidos EXACTOS: efectivo | tarjeta | transferencia. "
            "Si el usuario dice: cash/efectivo/espèces -> efectivo; "
            "tarjeta/credit card/tarjeta de crédito/carte -> tarjeta; "
            "transferencia/transfer/bank transfer/virement -> transferencia."
        ),
    )
    resumen: str = Field(
        ...,
        description=(
            "Resumen generado por el agente de la orden, incluyendo cuenta, dirección, servicios, costes y fecha."
        ),
    )
    observaciones: Optional[str] = Field(
        default="",
        description=(
            "Indicaciones del usuario para el servicio. Puede ser una cadena vacía "
            "si el usuario no añadió nada."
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

    @field_validator("metodo_pago", mode="before")
    @classmethod
    def _normalize_metodo_pago(cls, v):
        if v is None:
            return v
        if isinstance(v, PyEnum):
            return v
        s = str(v).strip()
        if not s:
            return v
        base = re.sub(r"\s+", " ", s.replace("_", " ").replace("-", " ").strip().lower())
        if base in {
            "efectivo",
            "cash",
            "contado",
            "pago en efectivo",
            "cash on delivery",
            "cod",
            "especes",
            "espèces",
        }:
            return "efectivo"
        if base in {
            "tarjeta",
            "tarjeta de credito",
            "tarjeta de crédito",
            "tarjeta de debito",
            "tarjeta de débito",
            "credit card",
            "debit card",
            "card",
            "pago con tarjeta",
            "carte",
            "carte bancaire",
        }:
            return "tarjeta"
        if base in {
            "transferencia",
            "transfer",
            "transferencia bancaria",
            "bank transfer",
            "wire transfer",
            "virement",
            "virement bancaire",
        } or "transfer" in base:
            return "transferencia"
        if base in {
            "link de pago",
            "link pago",
            "link de pagos",
            "link_de_pago",
            "enlace de pago",
            "payment link",
            "pay link",
        } or ("link" in base and ("pago" in base or "payment" in base)):
            return "tarjeta"
        if "card" in base:
            return "tarjeta"
        return base

    @field_validator("metodo_pago", "resumen", mode="before")
    @classmethod
    def campos_texto_obligatorios(cls, v):
        """
        Estos campos no pueden ser nulos ni cadenas vacías: el asistente debe
        haber generado un resumen, explicación de precios y método de pago
        antes de crear la orden.
        """
        if v is None:
            raise ValueError("Campo obligatorio.")
        if isinstance(v, PyEnum):
            v = v.value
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
    id: UUID = Field(
        ...,
        description=(
            "ID de la cuenta seleccionada. Usa el id de `llm_ctx.views.account.account_list` "
            "(o `llm_ctx.views.account.account_list_raw` si solo está ese snapshot), "
            "o `llm_ctx.views.selected.selected_account_id` si ya hay una cuenta seleccionada. "
            "VIEW=account.account_list"
        ),
    )


class CreateOrdenArgs(BaseModel):
    """
    Argumentos de la tool `orden_upsert_tool` en modo creación.
    - cuenta (con id), direccion (con id), orden, servicios.
    """
    cuenta: CuentaRef = Field(
        ...,
        description=(
            "Cuenta de facturación seleccionada (debe incluir `id` de "
            "`llm_ctx.views.account.account_list` o `llm_ctx.views.selected.selected_account_id`)."
        ),
    )
    direccion: DireccionIn = Field(
        ...,
        description=(
            "Dirección seleccionada (debe incluir `id` de "
            "`llm_ctx.views.address.address_list` o `llm_ctx.views.selected.selected_address_id`)."
        ),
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
        # Permite reutilizar la cotización ya seleccionada en contexto si no viene en payload
        if not self.cotizacion:
            ref_cot = None
            refs = self.refs or {}
            if isinstance(refs, dict):
                sel_ctx = refs.get("selected_ctx") if isinstance(refs.get("selected_ctx"), dict) else {}
                ref_cot = (
                    sel_ctx.get("selected_quotation")
                    or refs.get("last_quotation")
                )

            if ref_cot:
                try:
                    # Normaliza a CotizacionIn si es posible
                    self.cotizacion = (
                        CotizacionIn.model_validate(ref_cot)
                        if hasattr(CotizacionIn, "model_validate")
                        else CotizacionIn(**ref_cot)
                    )
                except Exception:
                    # si falla, seguirá el control de error estándar
                    pass

        if not self.cotizacion:
            raise ValueError("Debes indicar la cotizacion (obligatoria).")
        return self

    @model_validator(mode="before")
    @classmethod
    def _normalize_quote_payload(cls, values: Any):
        if not isinstance(values, dict):
            return values

        cot = values.get("cotizacion")
        # Considera cotizacion vacía ({}) como ausente para permitir fallback desde refs
        if isinstance(cot, dict) and len(cot) == 0:
            values["cotizacion"] = None
            cot = None
        if not isinstance(cot, dict):
            return values

        # 1) Normaliza lista de líneas
        if not cot.get("lineas") and isinstance(cot.get("servicios_solicitados"), list):
            cot["lineas"] = cot.get("servicios_solicitados")

        lineas = cot.get("lineas") or []

        # 2) Candidato de servicio_id desde el payload raíz (aunque sea "extra")
        root_sid = values.get("servicio_id")
        if root_sid is None:
            ss = values.get("servicios_solicitados")
            if isinstance(ss, list) and ss and isinstance(ss[0], dict):
                root_sid = ss[0].get("servicio_id") or ss[0].get("id")

        # 3) Rellena campos por línea
        if isinstance(lineas, list):
            for ln in lineas:
                if not isinstance(ln, dict):
                    continue
                # servicio_id obligatorio en schema: si falta, hereda del root
                if ln.get("servicio_id") in (None, "") and root_sid not in (None, ""):
                    ln["servicio_id"] = root_sid
                # cantidad alias
                if ln.get("cantidad") in (None, "") and ln.get("quantity") is not None:
                    ln["cantidad"] = ln.get("quantity")
                # total por línea: si solo hay una línea y falta, usar total global
                if ln.get("total") in (None, "") and cot.get("total") is not None and len(lineas) == 1:
                    ln["total"] = cot.get("total")

        values["cotizacion"] = cot
        return values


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
        description=(
            "ID de la orden a actualizar. Usa el id de `llm_ctx.views.orders.orders` "
            "(o `llm_ctx.views.selected.selected_order_id` si ya hay una orden seleccionada). "
            "Si no se envía, se infiere del contexto. VIEW=orders.orders"
        ),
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
        """
        Evita llamadas 'vacías': debe haber al menos un cambio real
        (servicios, fecha, hora_inicio, zona u observaciones).
        """
        if (
            self.cotizacion is None
            and self.fecha is None
            and self.hora_inicio is None
            and self.zona is None
            and (self.observaciones is None or not str(self.observaciones).strip())
        ):
            raise ValueError(
                "Debes indicar al menos un cambio: cotizacion (servicios), fecha, hora_inicio, "
                "zona u observaciones."
            )
        return self
