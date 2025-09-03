from __future__ import annotations
from typing import List, Optional, Union
from pydantic import BaseModel, Field, field_validator
from uuid import UUID

# Usamos los esquemas *reales* del dominio donde aporta valor (detalle orden),
# pero definimos un contenedor de entrada específico para la tool.
# Así no acoplamos la tool a todos los modelos de negocio de golpe.

class ClienteIn(BaseModel):
    """Datos mínimos para crear el cliente (cuenta)."""
    nombre: str
    apellido_1: Optional[str] = None
    apellido_2: Optional[str] = None
    email: Optional[str] = None
    telefono: Optional[str] = None
    tipo: Optional[str] = Field("persona", description="persona|empresa")
    user_id: Optional[UUID] = None  # si existe un usuario autenticado vinculado

    # NUEVOS (opcionales en la entrada de la tool)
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

class DireccionIn(BaseModel):
    etiqueta: Optional[str] = None
    calle: Optional[str] = None
    numero_calle: Optional[int] = None
    referencia: Optional[str] = None
    sector: Optional[str] = None
    poblacion: Optional[str] = None
    provincia: Optional[str] = None
    codigo_postal: Optional[str] = None

class DetalleServicioIn(BaseModel):
    servicio_id: Union[UUID, str] = Field(..., description="UUID del servicio o nombre exacto del catálogo")
    cantidad: int = 1
    descripcion: Optional[str] = None
    precio_unitario: Optional[float] = 0.0
    total: Optional[float] = 0.0

class OrdenIn(BaseModel):
    observaciones: Optional[str] = None

class CreateOrdenArgs(BaseModel):
    """
    Argumentos de la tool `create_orden_tool`.
    - confirmado: el LLM debe pedir confirmación humana antes de ejecutar.
    - cliente, direccion, orden, servicios: datos recogidos durante el diálogo.
    """
    confirmado: bool = False
    cliente: ClienteIn
    direccion: DireccionIn
    orden: OrdenIn
    servicios: List[DetalleServicioIn] = Field(default_factory=list)

    @field_validator("servicios")
    @classmethod
    def debe_tener_alguno(cls, v: List[DetalleServicioIn]):
        if not v:
            raise ValueError("Debes indicar al menos un servicio para la orden.")
        return v

