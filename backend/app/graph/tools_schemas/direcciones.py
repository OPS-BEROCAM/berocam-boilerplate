# app/graph/tools/address_tools.py
from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict

# Modelos (OK importar aquí)
from app.models import Contacto, DireccionCliente
from app.schemas.direccion_cliente import (
    DireccionClienteCreate,
    DireccionClienteUpdate,
    DireccionClienteRead,
)
from app.graph.flags import VALID_FLAGS as f


# =========================
#   Schemas de entrada (tools)
# =========================

class ListDireccionesArgs(BaseModel):
    """Lista las direcciones de TODOS los clientes asociados al usuario."""
    model_config = ConfigDict(extra="ignore")


class SelectDireccionArgs(BaseModel):
    """Selecciona (valida y devuelve) una dirección del usuario (cualquiera de sus clientes)."""
    direccion_id: UUID = Field(..., description="campo id del item de llm_ctx.views.address.address_list que selecciona el susuario")


class CreateDireccionArgs(BaseModel):
    """Crea una dirección en el PRIMER cliente del usuario (prioriza principal si existe)."""
    etiqueta: Optional[str] = Field(None, max_length=120, description = "Contiene datos como la Torre y el Apartamento")
    calle: Optional[str] = Field(None, max_length=128)
    numero_calle: Optional[int] = None
    referencia: Optional[str] = Field(None, max_length=128, description ="Se usa para identificar la posición del edificio en la calle")
    sector: Optional[str] = Field(None, max_length=128)
    poblacion: Optional[str] = Field(None, max_length=128)
    provincia: Optional[str] = Field(None, max_length=128)
    codigo_postal: Optional[str] = Field(None, max_length=20)


class UpdateDireccionArgs(BaseModel):
    """Actualiza parcialmente una dirección; puede moverla a otro cliente del usuario."""
    direccion_id: UUID = Field (..., description="campo id del item de llm_ctx.views.address.address_list que selecciona el susuario")
    # nuevos datos de la dirección
    etiqueta: Optional[str] = Field(None, max_length=120)
    calle: Optional[str] = Field(None, max_length=128)
    numero_calle: Optional[int] = None
    referencia: Optional[str] = Field(None, max_length=128)
    sector: Optional[str] = Field(None, max_length=128)
    poblacion: Optional[str] = Field(None, max_length=128)
    provincia: Optional[str] = Field(None, max_length=128)
    codigo_postal: Optional[str] = Field(None, max_length=20)
    # mover a otro cliente del usuario
    new_cliente_id: Optional[UUID] = Field(
        None, description="Si se indica, la dirección pasará a este cliente (debe pertenecer al usuario)."
    )
