# app/graph/tools/address_tools.py
from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator

# Modelos (OK importar aquí)
from app.models import Contacto, Direccion
from app.schemas.direccion import (
    DireccionCreate,
    DireccionUpdate,
    DireccionRead,
)
from app.graph.flags import VALID_FLAGS as f


# =========================
#   Schemas de entrada (tools)
# =========================

class ListDireccionesArgs(BaseModel):
    """Lista las direcciones de TODAS las cuentas asociadas al usuario."""
    model_config = ConfigDict(extra="ignore")
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)


class SelectDireccionArgs(BaseModel):
    """Selecciona (valida y devuelve) una dirección del usuario (cualquiera de sus cuentas)."""
    direccion_id: str = Field(
        ...,
        description=(
            "Selector de la dirección elegida. Puede ser el UUID, el número 1-based de la lista "
            "mostrada o el texto visible de la dirección en `llm_ctx.views.address.address_list` "
            "(o `llm_ctx.views.selected.selected_address_id` si ya hay una dirección seleccionada). "
            "VIEW=address.address_list"
        ),
    )
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)


def _blank_to_none(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    v = str(v).strip()
    return v or None


class CreateDireccionArgs(BaseModel):
    """
    Crea una nueva dirección para el usuario. Necesaria para contratar/reservar servicios si no existe nignuna previa o es la primera vez que se solicita servicio sobre ella.
    Reglas:
      - Requeridos (no vacíos): etiqueta, calle, poblacion.
      - Debe informarse numero_calle (≥1) o referencia no vacía.
    """
    model_config = ConfigDict(extra="ignore", populate_by_name=True)  # <- clave
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)

    etiqueta: Optional[str] = Field(
        None,
        max_length=120,
        description=(
            "Etiqueta visible para identificar la dirección. No la solicites al usuario. Propónla tu a partir de los datos de dirección que te proporcione el usuario."         ),
    )
    calle: Optional[str] = Field(
        None,
        max_length=128,
        description="Nombre de la vía (no vacía). Ej.: 'Av. Winston Churchill', 'C/ Mayor'.",
    )
    unidad: Optional[str] = Field(
        None,
        max_length=64,
        description="Unidad dentro del edificio/bloque (apartamento, piso, etc.). Pídela al usuario, auqnue puede estar vacía,",
    )
    nombre_edificio: Optional[str] = Field(
        None,
        max_length=128,
        description="Nombre del edificio, torre, o bloque, si aplica. Pídela al usuario, aunque puede estar vacía.",
    )
    numero_calle: Optional[int] = Field(
        None,
        ge=1,
        description="Número del portal (≥1). Obligatorio si no se indica 'referencia'.",
    )
    referencia: Optional[str] = Field(
        None,
        max_length=128,
        description=(
            "Referencia para ubicar el edificio/portal (no vacía si no hay número). "
            "Ej.: 'Frente al parque', 'Esquina con Av. Bolívar'."
        ),
    )
    sector: Optional[str] = Field(
        None,
        max_length=128,
        description="Barrio/sector urbano. Ej.: 'Naco', 'Centro'.",
    )
    poblacion: Optional[str] = Field(
        None,
        max_length=128,
        description="Municipio o población (no vacío). Ej.: 'Santo Domingo', 'Alcalá de Henares'.",
    )
    provincia: Optional[str] = Field(
        None,
        max_length=128,
        description="Provincia/estado/departamento. Ej.: 'Santo Domingo', 'Madrid'.",
    )
    codigo_postal: Optional[str] = Field(
        None,
        max_length=20,
        description="Código postal (sin validación de formato específica). Ej.: '10148', '28013'.",
    )
    descripcion: Optional[str] = Field(
        None,
        description="Notas adicionales que el usuario quiera apaortar sobra la dirección: tamaño, características, etc..",
    )
    zona_asignada: Optional[UUID] = Field(
        None,
        description=(
            "ID (UUID) de la zona geográfica asignada (si aplica). "
            "Inferirlo del contexto y datos de dirección; nunca pedir al usuario. "
            "Si no se puede inferir, omitir. (No viene de llm_ctx.views)."
        ),
    )
    # cuenta_id se asocia internamente a la cuenta principal; no se expone en el schema.

    # --- Normalización de strings opcionales (trim + "" -> None) ---
    @field_validator(
        "referencia", "sector", "provincia", "codigo_postal",
        mode="before"
    )
    @classmethod
    def _normalize_optional_str(cls, v):
        return _blank_to_none(v)

    # --- Requeridos no vacíos: etiqueta, calle, poblacion ---
    @field_validator("etiqueta", "calle", "poblacion", mode="before")
    @classmethod
    def _normalize_required_str(cls, v):
        v = _blank_to_none(v)
        if v is None:
            raise ValueError("Este campo es obligatorio y no puede ser vacío.")
        return v

    # --- Regla: numero_calle o referencia no vacía ---
    @model_validator(mode="after")
    def _numero_o_referencia(self):
        if self.numero_calle is None and _blank_to_none(self.referencia) is None:
            raise ValueError(
                "Debes indicar 'numero_calle' (≥1) o 'referencia' no vacía."
            )
        return self


class UpdateDireccionArgs(BaseModel):
    """
    Actualiza parcialmente una dirección; puede moverla a otra cuenta del usuario.

    Reglas:
      - Si 'etiqueta', 'calle' o 'poblacion' se proporcionan, no pueden ser vacías.
      - Si 'numero_calle' y 'referencia' se proporcionan AMBAS, al menos una debe ser válida
        ('numero_calle' ≥ 1 o 'referencia' no vacía) para evitar dejar ambas vacías a la vez.
      - Se rechazan payloads sin cambios (ningún campo updatable enviado).
    """
    model_config = ConfigDict(extra="ignore", populate_by_name=True)  # <- clave
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)

    # Identificador
    direccion_id: UUID = Field(
        ...,
        description=(
            "Identificador interno de la dirección a actualizar. "
            "Corresponde al id mostrado en `llm_ctx.views.address.address_list` "
            "(o `llm_ctx.views.selected.selected_address_id` si ya hay una dirección seleccionada). "
            "VIEW=address.address_list"
        ),
    )

    # Nuevos datos de la dirección (todos opcionales: actualización parcial)
    etiqueta: Optional[str] = Field(
        None,
        max_length=120,
        description=(
            "Etiqueta visible para identificar la dirección. Si se envía, no puede ser vacía. "
            "Úsala para torre/bloque/portal/apartamento. Ej.: 'Casa', 'Torre B · Apto 3A'."
        ),
    )
    calle: Optional[str] = Field(
        None,
        max_length=128,
        description="Nombre de la vía. Si se envía, no puede ser vacío. Ej.: 'Av. Winston Churchill', 'C/ Mayor'.",
    )
    unidad: Optional[str] = Field(
        None,
        max_length=64,
        description="Unidad dentro del edificio/bloque (apartamento, piso, etc.).",
    )
    nombre_edificio: Optional[str] = Field(
        None,
        max_length=128,
        description="Nombre del edificio o bloque, si aplica.",
    )
    numero_calle: Optional[int] = Field(
        None,
        ge=1,
        description="Número del portal (≥1). Si no se envía, no se modifica. Útil junto con 'calle'.",
    )
    referencia: Optional[str] = Field(
        None,
        max_length=128,
        description=(
            "Referencia para ubicar el edificio/portal (esquina, frente a…). "
            "Si se envía, no puede ser vacía. Obligatoria si también envías 'numero_calle' vacío."
        ),
    )
    sector: Optional[str] = Field(
        None,
        max_length=128,
        description="Barrio/sector urbano. Ej.: 'Naco', 'Centro'.",
    )
    poblacion: Optional[str] = Field(
        None,
        max_length=128,
        description="Municipio o población. Si se envía, no puede ser vacío. Ej.: 'Santo Domingo', 'Alcalá de Henares'.",
    )
    provincia: Optional[str] = Field(
        None,
        max_length=128,
        description="Provincia/estado/departamento. Ej.: 'Santo Domingo', 'Madrid'.",
    )
    codigo_postal: Optional[str] = Field(
        None,
        max_length=20,
        description="Código postal. Sin validación de formato específica. Ej.: '10148', '28013'.",
    )
    descripcion: Optional[str] = Field(
        None,
        description="Descripción libre de la dirección. Si se envía, no puede ser vacía tras trim.",
    )
    zona_asignada: Optional[UUID] = Field(
        None,
        description="ID (UUID) de la zona geografica asignada (si aplica).",
    )

    # Mover a otra cuenta del usuario (opcional)
    new_cuenta_id: Optional[UUID] = Field(
        None,
        description=(
            "Si se indica, la dirección pasará a esta cuenta (debe pertenecer al usuario). "
            "Usa el id de `llm_ctx.views.account.account_list` "
            "(o `llm_ctx.views.selected.selected_account_id` si ya hay una cuenta seleccionada). "
            "VIEW=account.account_list"
        ),
    )

    # --- Normalización: trim + "" -> None en strings opcionales ---
    @field_validator("etiqueta", "calle", "referencia", "sector", "poblacion", "provincia", "codigo_postal", "descripcion", "unidad", "nombre_edificio", mode="before")
    @classmethod
    def _normalize_optional_str(cls, v):
        return _blank_to_none(v)

    # --- Si se proporcionan, estos no pueden ser vacíos ---
    @field_validator("etiqueta", "calle", "poblacion")
    @classmethod
    def _non_empty_if_provided(cls, v):
        # v ya viene normalizado: None (si venía "" o espacios) o str
        if v is None:
            return v
        if not str(v).strip():
            raise ValueError("No puede ser vacío.")
        return v

    @model_validator(mode="after")
    def _cross_rules(self):
        fields_set = getattr(self, "model_fields_set", set())

        # 1) Evitar no-ops: debe llegar algún campo a actualizar
        updatable = {
            "etiqueta", "calle", "numero_calle", "referencia",
            "sector", "poblacion", "provincia", "codigo_postal",
            "descripcion", "zona_asignada", "unidad", "nombre_edificio", "new_cuenta_id"
        }
        if not (fields_set & updatable):
            raise ValueError("No se ha proporcionado ningún cambio para actualizar.")

        # 2) Si el payload incluye AMBOS numero_calle y referencia,
        #    no pueden quedar ambos vacíos/None simultáneamente.
        if "numero_calle" in fields_set and "referencia" in fields_set:
            num_ok = self.numero_calle is not None and self.numero_calle >= 1
            ref_ok = _blank_to_none(self.referencia) is not None
            if not (num_ok or ref_ok):
                raise ValueError(
                    "Si envías ambos campos, 'numero_calle' (≥1) o 'referencia' no vacía deben quedar informados."
                )

        return self
