from __future__ import annotations
from typing import Optional,Any,List,Tuple
from uuid import UUID
from pydantic import BaseModel, Field, EmailStr, field_validator, model_validator, ConfigDict, TypeAdapter, ValidationError
from datetime import date
from pydantic_core import PydanticCustomError


from app.schemas.cliente import TipoCliente  # Enum: persona | empresa
EmailStrAdapter = TypeAdapter(EmailStr)

def _blank_to_none(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    return s or None

# ---------- Listar ----------
class ListClientesArgs(BaseModel):
    """Lista las cuentas de facturación (clientes) del usuario actual."""
    model_config = ConfigDict(extra="ignore", populate_by_name=True)  # <- clave
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)


# ---------- Seleccionar ----------
class SelectClienteArgs(BaseModel):
    """Selecciona una cuenta de facturación del usuario."""
    model_config = ConfigDict(extra="ignore", populate_by_name=True)  # <- clave
    cliente_id: UUID = Field(..., description="ID de cliente a seleccionar.")
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)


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
    model_config = ConfigDict(extra="ignore", populate_by_name=True)  # <- clave

    tipo_cliente: TipoCliente = Field(..., description="persona | empresa. obligatorio")
    nombre: Optional[str] = Field(None, max_length=120, description="Nombre o razón social.")
    apellido_1: Optional[str] = Field(None, max_length=128, description="Primer apellido (obligatorio si persona).")
    apellido_2: Optional[str] = Field(None, max_length=128, description="Segundo apellido (opcional, solo en persona).")

    telefono: Optional[str] = Field(None, max_length=500, description="Teléfono de contacto (obligatorio).")
    email: EmailStr = Field(..., description="Correo de contacto (obligatorio).")

    factura_oficial: bool = Field(False, description="Obligatorio. ¿Requiere facturación oficial? Si es True el tipo de documento fiscal y el documento fiscacl son obligatorios.")
    tipo_documento: Optional[str] = Field(None, max_length=120, description="Tipo de documento fiscal (ej. NIF/RNC).")
    numero_documento: Optional[str] = Field(None, max_length=40, description="NIF/RNC (obligatorio solo si factura_oficial=True).")
    
    sexo: Optional[str] = Field(None, max_length=40, description="Inferido del nombre, no preguntar al usuario")
    nacionalidad: Optional[str] = Field(None, max_length=120, description="Nacionalidad, preguntar amablemente si no está presente")
    fecha_nacimiento: Optional[date] = Field(None, description="Fecha de nacimiento, preguntar amablemente si no está presente")

    
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)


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
  
            if _blank_to_none(self.tipo_documento) is None:
               raise ValueError("Indica 'tipo_documento' (p. ej., NIF/RNC).")
            
        if _blank_to_none(self.numero_documento) is not None:
             if _blank_to_none(self.tipo_documento) is None:
               raise ValueError("Indica 'tipo_documento' (p. ej., NIF/RNC).")

        return self




    

class UpdateClienteInput(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)  # <- clave

    # --- Identificador ---
    cliente_id: UUID = Field(..., description="ID del cliente a actualizar.")

    # --- Valores finales ---
    tipo_cliente: Optional[str] = Field(None, description="Tipo de cliente: persona | empresa")
    nombre: Optional[str] = Field(None, max_length=120, description="Nombre o razón social")
    apellido_1: Optional[str] = Field(None, max_length=128, description="Primer apellido (obligatorio cuando el tipo_cliente es persona)")
    apellido_2: Optional[str] = Field(None, max_length=128, description="Segundo apellido")
    telefono: Optional[str] = Field(None, max_length=500, description="Teléfono (obligatorio)")
    email: Optional[str] = Field(None, description="Correo de contacto (obligatorio)")

    factura_oficial: Optional[bool] = Field(None, description="Flag de factura oficial")
    tipo_documento: Optional[str] = Field(None, max_length=120, description="Tipo de documento fiscal")
    numero_documento: Optional[str] = Field(None, max_length=40, description="Documento fiscal")

    sexo: Optional[str] = Field(None, max_length=40, description="Inferido del nombre, no preguntar al usuario")
    nacionalidad: Optional[str] = Field(None, max_length=120, description="Nacionalidad, preguntar amablemente si no está presente")
    fecha_nacimiento: Optional[date] = Field(None, description="Fecha de nacimiento, preguntar amablemente si no está presente")

    is_principal: Optional[bool] = Field(None, description="Flag de cuenta principal, calculado")
    is_valid: Optional[bool] = Field(None, description="Flag de estado de datos de la cuenta, calculado")

    # --- Contexto inyectado ---
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)

    # -------------------------------------------------------------------------
    # 🔍 VALIDACIÓN PERSONALIZADA
    # -------------------------------------------------------------------------
    @model_validator(mode="before")
    @classmethod
    def completar_y_validar(cls, data: Any) -> Any:
        """
        Completa y valida los datos del cliente. Acumula todos los errores
        en un único ValidationError al final.
        """

        # Asegura un dict de trabajo
        if data is None:
            data = {}
        elif not isinstance(data, dict):
            try:
                data = dict(data)
            except Exception:
                data = {}
        else:
            data = dict(data)  # copia

        line_errors: list[dict] = []  # ✅ lista de dicts, no tuplas

        def add_err(loc: str | Tuple[str, ...], msg: str):
            loc_tuple = tuple(loc) if isinstance(loc, (list, tuple)) else (loc,)
            line_errors.append(
                {
                    "type": "value_error",
                    "loc": loc_tuple,
                    "msg": msg,
                    "input": data.get(loc_tuple[0]) if isinstance(data, dict) else None,
                    "ctx": {"error": msg},  # requerido por pydantic-core >= 2.30
                }
            )

        def to_bool(v: Any) -> bool:
            if isinstance(v, bool):
                return v
            if isinstance(v, str):
                return v.strip().lower() in {"1", "true", "t", "yes", "y", "si", "sí"}
            if isinstance(v, (int, float)):
                return v != 0
            return False

        refs = data.get("refs") or {}
        client_ctx = refs.get("client_ctx") if isinstance(refs, dict) else None
        ctx_list = client_ctx.get("client_list_raw") if isinstance(client_ctx, dict) else None

        # 1️⃣ Completar desde contexto
        cliente_id = data.get("cliente_id")
        cliente_en_ctx = None
        if isinstance(ctx_list, list) and cliente_id is not None:
            cliente_en_ctx = next(
                (c for c in ctx_list if str(c.get("id")) == str(cliente_id)),
                None,
            )
            if cliente_en_ctx:
                for campo in (
                    "tipo_cliente",
                    "nombre",
                    "apellido_1",
                    "apellido_2",
                    "telefono",
                    "email",
                    "factura_oficial",
                    "tipo_documento",
                    "numero_documento",
                    "sexo",
                    "nacionalidad",
                    "fecha_nacimiento",
                    "is_principal",
                ):
                    if data.get(campo) is None and cliente_en_ctx.get(campo) is not None:
                        data[campo] = cliente_en_ctx.get(campo)

        # 2️⃣ Validaciones de negocio
        tipo_cliente = (data.get("tipo_cliente") or "").strip().lower()

        # a/b. tipo_cliente
        if tipo_cliente == "persona":
            if not (data.get("nombre") or "").strip():
                add_err("nombre", "El nombre es obligatorio para personas")
            if not (data.get("apellido_1") or "").strip():
                add_err("apellido_1", "El primer apellido es obligatorio para personas")
        elif tipo_cliente == "empresa":
            if not (data.get("nombre") or "").strip():
                add_err("nombre", "El nombre es obligatorio para empresas")
            # limpiar campos no aplicables
            if data.get("sexo") is not None:
                data["sexo"] = None
            if data.get("fecha_nacimiento") is not None:
                data["fecha_nacimiento"] = None
        else:
            add_err("tipo_cliente", "El tipo de cliente debe ser 'persona' o 'empresa'")

        # c. tipo_documento → numero_documento obligatorio
        if (data.get("tipo_documento") or "").strip() and not (data.get("numero_documento") or "").strip():
            add_err("numero_documento", "El número de documento es obligatorio si se indica tipo_documento")

        # d. factura_oficial → ambos obligatorios
        if to_bool(data.get("factura_oficial")):
            if not (data.get("tipo_documento") or "").strip():
                add_err("tipo_documento", "Debe indicar tipo_documento si factura_oficial es True")
            if not (data.get("numero_documento") or "").strip():
                add_err("numero_documento", "Debe indicar numero_documento si factura_oficial es True")

        # e. teléfono y email
        if not (data.get("telefono") or "").strip():
            add_err("telefono", "El teléfono es obligatorio")
        if not (data.get("email") or "").strip():
            add_err("email", "El email es obligatorio")

        # f. fecha futura (solo personas)
        if tipo_cliente == "persona":
            fn = data.get("fecha_nacimiento")
            if isinstance(fn, date) and fn > date.today():
                add_err("fecha_nacimiento", "La fecha de nacimiento no puede ser futura")

        # g. Calcular is_principal desde contexto
        if cliente_en_ctx and isinstance(cliente_en_ctx, dict):
            data["is_principal"] = bool(cliente_en_ctx.get("is_principal", False))

        # h. is_valid
        data["is_valid"] = len(line_errors) == 0

        # 3️⃣ Lanzar un único ValidationError
        if line_errors:
            raise ValidationError.from_exception_data(
                cls.__name__,
                line_errors,
                input_type="python",
            )

        return data
 # --- VALIDAR CLIENTE PRINCIPAL ---
class ValidateClientePrincipalArgs(BaseModel):
    """
    Valida la cuenta de facturación principal del usuario.
    No requiere argumentos: usa el contexto (user_id, empresa_id).
    """
    model_config = ConfigDict(extra="ignore", populate_by_name=True)  # <- clave
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)


