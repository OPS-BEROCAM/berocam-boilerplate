from __future__ import annotations
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator, EmailStr

from app.schemas.cliente import TipoCliente  # Enum: persona | empresa

def _blank_to_none(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    return s or None

# ---------- Listar ----------
class ListClientesArgs(BaseModel):
    """Lista las cuentas de facturación (clientes) del usuario actual."""
    model_config = ConfigDict(extra="forbid")

# ---------- Seleccionar ----------
class SelectClienteArgs(BaseModel):
    """Selecciona una cuenta de facturación del usuario."""
    model_config = ConfigDict(extra="forbid")
    cliente_id: UUID = Field(..., description="ID de cliente a seleccionar.")

# ---------- Crear ----------
class CreateClienteArgs(BaseModel):
    """
    Crea una cuenta de facturación para el usuario actual.
    Reglas:
      - tipo_cliente=persona  => nombre y apellido_1 obligatorios (no vacíos)
      - tipo_cliente=empresa  => nombre obligatorio (no vacío)
      - email obligatorio (formato válido)
      - factura_oficial=True  => numero_documento (NIF) obligatorio; teléfono recomendado (no obligatorio)
    """
    model_config = ConfigDict(extra="forbid")

    tipo_cliente: TipoCliente = Field(..., description="persona | empresa.")
    nombre: Optional[str] = Field(None, max_length=120, description="Nombre o razón social (obligatorio según tipo).")
    apellido_1: Optional[str] = Field(None, max_length=128, description="Primer apellido (obligatorio si persona).")
    apellido_2: Optional[str] = Field(None, max_length=128, description="Segundo apellido (opcional).")

    telefono: Optional[str] = Field(None, max_length=500, description="Teléfono de contacto (recomendado si factura oficial).")
    email: EmailStr = Field(..., description="Correo de contacto (obligatorio).")

    factura_oficial: bool = Field(False, description="Si True, se emitirá factura oficial (requiere NIF).")
    tipo_documento: Optional[str] = Field(None, max_length=120, description="Tipo de documento fiscal (ej. NIF/RNC).")
    numero_documento: Optional[str] = Field(None, max_length=40, description="NIF/RNC (obligatorio si factura_oficial=True).")

    @field_validator("nombre", "apellido_1", "apellido_2", "telefono", "tipo_documento", "numero_documento", mode="before")
    @classmethod
    def _norm_str(cls, v):
        return _blank_to_none(v)

    @model_validator(mode="after")
    def _rules(self):
        # Regla por tipo de cliente
        if self.tipo_cliente == TipoCliente.persona:
            if _blank_to_none(self.nombre) is None:
                raise ValueError("Para persona, 'nombre' es obligatorio.")
            if _blank_to_none(self.apellido_1) is None:
                raise ValueError("Para persona, 'apellido_1' es obligatorio.")
        elif self.tipo_cliente == TipoCliente.empresa:
            if _blank_to_none(self.nombre) is None:
                raise ValueError("Para empresa, 'nombre' es obligatorio.")

        # Factura oficial ⇒ NIF obligatorio
        if self.factura_oficial:
            if _blank_to_none(self.numero_documento) is None:
                raise ValueError("Si 'factura_oficial' es True, 'numero_documento' (NIF) es obligatorio.")
            # tipo_documento es recomendable; si lo quieres también obligatorio, descomenta:
            # if _blank_to_none(self.tipo_documento) is None:
            #     raise ValueError("Indica 'tipo_documento' (p. ej., NIF/RNC).")

        return self

# ---------- Actualizar ----------
class UpdateClienteArgs(BaseModel):
    """
    Actualiza parcialmente una cuenta de facturación del usuario.
    Validación se realiza con los valores efectivos (payload ∪ BD) en la tool.
    Reglas finales que deben cumplirse:
      - persona: nombre y apellido_1 no vacíos
      - empresa: nombre no vacío
      - email no vacío y válido
      - si factura_oficial=True: numero_documento (NIF) obligatorio (teléfono recomendado)
    """
    model_config = ConfigDict(extra="forbid")

    cliente_id: UUID = Field(..., description="ID del cliente a actualizar (debe pertenecer al usuario).")

    tipo_cliente: Optional[TipoCliente] = Field(None, description="persona | empresa.")
    nombre: Optional[str] = Field(None, max_length=120, description="Nombre o razón social.")
    apellido_1: Optional[str] = Field(None, max_length=128, description="Primer apellido.")
    apellido_2: Optional[str] = Field(None, max_length=128, description="Segundo apellido.")
    telefono: Optional[str] = Field(None, max_length=500, description="Teléfono de contacto.")
    email: Optional[EmailStr] = Field(None, description="Correo de contacto (obligatorio en el estado final).")

    factura_oficial: Optional[bool] = Field(None, description="Marca de factura oficial.")
    tipo_documento: Optional[str] = Field(None, max_length=120, description="Tipo de documento fiscal.")
    numero_documento: Optional[str] = Field(None, max_length=40, description="NIF/RNC.")

    @field_validator("nombre", "apellido_1", "apellido_2", "telefono", "tipo_documento", "numero_documento", mode="before")
    @classmethod
    def _norm_str(cls, v):
        return _blank_to_none(v)

    @model_validator(mode="after")
    def _no_op(self):
        fields_set = getattr(self, "model_fields_set", set())
        updatable = {
            "tipo_cliente", "nombre", "apellido_1", "apellido_2",
            "telefono", "email", "factura_oficial", "tipo_documento", "numero_documento"
        }
        if not (fields_set & updatable):
            raise ValueError("No se ha proporcionado ningún cambio para actualizar.")
        return self
    
    # --- VALIDAR CLIENTE PRINCIPAL ---
class ValidateClientePrincipalArgs(BaseModel):
    """
    Valida la cuenta de facturación principal del usuario.
    No requiere argumentos: usa el contexto (user_id, empresa_id).
    """
    model_config = ConfigDict(extra="forbid")

