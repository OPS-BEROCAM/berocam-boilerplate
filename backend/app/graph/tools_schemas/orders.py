from __future__ import annotations
from typing import List, Optional, Union, Any
from pydantic import BaseModel, Field, field_validator, ConfigDict, model_validator
from uuid import UUID
from datetime import date, time, datetime

# Usamos los esquemas *reales* del dominio donde aporta valor (detalle orden),
# pero definimos un contenedor de entrada específico para la tool.
# Así no acoplamos la tool a todos los modelos de negocio de golpe.

class ClienteIn(BaseModel):
    """Datos mínimos necesarios para asociar la orden a una cuenta ya seleccionada."""
    id: Optional[UUID] = None
    nombre: Optional[str] = None
    apellido_1: Optional[str] = None
    apellido_2: Optional[str] = None
    email: Optional[str] = None
    telefono: Optional[str] = None
    tipo: Optional[str] = Field("persona", description="persona|empresa")
    user_id: Optional[UUID] = None  # si existe un usuario autenticado vinculado

    tipo_documento: Optional[str] = None     # "DNI", "PASAPORTE", ...
    numero_documento: Optional[str] = None
    nacionalidad: Optional[str] = None       # "Española", "RD", etc.
    tipo_cliente: Optional[str] = None       # si no viene, derivamos de `tipo`
    sexo: Optional[str] = None               # "Hombre"/"Mujer"/"M"/"F"
    fecha_nacimiento: Optional[str] = None   # aceptamos "18/12/1994" o ISO

    @field_validator("nombre", mode="before")
    @classmethod
    def strip_nombre(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("id")
    @classmethod
    def id_obligatorio_para_orden(cls, v):
        """
        Para crear la orden, el cliente debe estar ya seleccionado con las tools
        correspondientes. La orden no debe crearse sin cliente.id.
        """
        if v is None:
            raise ValueError(
                "cliente.id es obligatorio para crear la orden; "
                "usa antes la tool de selección/validación de cliente."
            )
        return v


class DireccionIn(BaseModel):
    id: Optional[UUID] = None
    etiqueta: Optional[str] = None
    calle: Optional[str] = None
    numero_calle: Optional[int] = None
    referencia: Optional[str] = None
    sector: Optional[str] = None
    poblacion: Optional[str] = None
    provincia: Optional[str] = None
    codigo_postal: Optional[str] = None

    @field_validator("id")
    @classmethod
    def id_obligatorio_para_orden(cls, v):
        """
        Para crear la orden, la dirección debe estar ya seleccionada con las
        tools de direcciones. La orden no debe crearse sin direccion.id.
        """
        if v is None:
            raise ValueError(
                "direccion.id es obligatorio para crear la orden; "
                "usa antes la tool de selección/creación de dirección."
            )
        return v


class DetalleServicioIn(BaseModel):
    # Requerido, pero lo rellenamos automáticamente si llega como id/servicio/nombre
    servicio_id: Union[UUID, str] = Field(
        ...,
        description="UUID del servicio o nombre exacto del catálogo",
    )

    # El resto igual que antes, pero permitimos también str para no romper si llega 'RD$ 3,200'
    cantidad: int = 1
    descripcion: Optional[str] = None
    precio_unitario: Optional[Union[float, str]] = 0.0
    total: Optional[Union[float, str]] = 0.0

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


class OrdenIn(BaseModel):
    metodo_pago: str = Field(
        ...,
        description=(
            "Método de pago elegido por el cliente "
            "(efectivo, tarjeta, transferencia, bizum, etc.)"
        ),
    )
    resumen: str = Field(
        ...,
        description=(
            "Resumen de confirmación que el asistente genera y lee al usuario "
            "antes de crear la orden."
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
            "Cotización o razonamiento de precios generado por el asistente, "
            "explicando cómo se calcula el importe."
        ),
    )
    # AHORA requeridos: fecha, hora_inicio y zona
    fecha: Union[date, str]
    hora_inicio: Union[time, str]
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


class CreateOrdenArgs(BaseModel):
    """
    Argumentos de la tool `orden_upsert_tool` en modo creación.
    - confirmado: el LLM debe pedir confirmación humana antes de ejecutar.
    - cliente, direccion, orden, servicios: datos recogidos durante el diálogo.
    """
    confirmado: bool = False
    cliente: ClienteIn
    direccion: DireccionIn
    orden: OrdenIn
    servicios: List[DetalleServicioIn] = Field(default_factory=list)
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)

    @field_validator("servicios")
    @classmethod
    def debe_tener_alguno(cls, v: List[DetalleServicioIn]):
        if not v:
            raise ValueError("Debes indicar al menos un servicio para la orden.")
        return v


class UpdateOrdenArgs(BaseModel):
    """
    Actualiza una orden existente y su asignación:
    - Reemplaza servicios si se envían.
    - Reprograma (fecha/hora) si se envían.
    - Cambia zona (por id o nombre) si se envía.
    - Observaciones opcional.
    No pide confirmación y no usa drafts/refs.
    """
    orden_id: Optional[UUID] = None

    # Servicios NUEVOS (reemplazan a los anteriores). Si no envías, se mantienen.
    servicios: List[DetalleServicioIn] = Field(default_factory=list)

    # Reprogramación / zona (opcionales)
    fecha: Optional[Union[date, str]] = None
    hora_inicio: Optional[Union[time, str]] = None
    zona: Optional[Union[UUID, str]] = None  # acepta nombre o UUID
    observaciones: Optional[str] = None
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)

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
            not self.servicios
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
