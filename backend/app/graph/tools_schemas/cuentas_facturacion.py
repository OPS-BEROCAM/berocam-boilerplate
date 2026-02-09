from __future__ import annotations

from typing import Optional, Any, Tuple
from uuid import UUID
from datetime import date

from pydantic import (
    BaseModel,
    Field,
    EmailStr,
    field_validator,
    model_validator,
    ConfigDict,
    TypeAdapter,
    ValidationError,
)
from pydantic_core import PydanticCustomError

from app.schemas.cuenta import TipoCuenta  # Enum: persona | empresa

EmailStrAdapter = TypeAdapter(EmailStr)


def _blank_to_none(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _to_bool(v: Any) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.strip().lower() in {"1", "true", "t", "yes", "y", "si", "sí"}
    if isinstance(v, (int, float)):
        return v != 0
    return False


# ---------- Listar ----------
class ListCuentasArgs(BaseModel):
    """Lista las cuentas de facturación del usuario actual."""
    model_config = ConfigDict(extra="ignore", populate_by_name=True)
    refs: Optional[dict[str, Any]] = None


# ---------- Seleccionar ----------
class SelectCuentaArgs(BaseModel):
    """
    Selecciona una cuenta de facturación del usuario.

    Reglas:
      - Usa refs.account_ctx.account_list_raw para localizar la cuenta.
      - La cuenta solo puede ser seleccionada si cumple las mismas reglas
        de datos obligatorios que exigimos para la cuenta principal:
          * tipo_cuenta persona/empresa
          * nombre (+ apellido_1 si persona)
          * email válido
          * teléfono
          * si factura_oficial=True -> tipo_documento + numero_documento
      - Si no las cumple, se lanza ValidationError y la tool no debe ejecutarse.
    """
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    cuenta_id: UUID = Field(
        ...,
        description=(
            "ID de cuenta a seleccionar. Usa el id de `llm_ctx.views.account.account_list` "
            "(o `llm_ctx.views.account.account_list_raw` si solo está ese snapshot), "
            "o `llm_ctx.views.selected.selected_account_id` si ya hay una cuenta seleccionada. "
            "VIEW=account.account_list"
        ),
    )
    refs: Optional[dict[str, Any]] = None

    @model_validator(mode="before")
    @classmethod
    def validar_seleccion(cls, data: Any) -> Any:
        if data is None:
            data = {}
        elif not isinstance(data, dict):
            try:
                data = dict(data)
            except Exception:
                data = {}
        else:
            data = dict(data)

        line_errors: list[dict] = []

        def add_err(loc: str | Tuple[str, ...], msg: str):
            loc_tuple = tuple(loc) if isinstance(loc, (list, tuple)) else (loc,)
            line_errors.append(
                {
                    "type": "value_error",
                    "loc": loc_tuple,
                    "msg": msg,
                    "input": data.get(loc_tuple[0]) if isinstance(data, dict) else None,
                    "ctx": {"error": msg},
                }
            )

        refs = data.get("refs") or {}
        account_ctx = refs.get("account_ctx") if isinstance(refs, dict) else None
        ctx_list = account_ctx.get("account_list_raw") if isinstance(account_ctx, dict) else None
        cuenta_id = data.get("cuenta_id")
        if not cuenta_id:
            # el propio pydantic ya marcará cuenta_id como requerido,
            # no añadimos nada más aquí
            return data

        cuenta_en_ctx = None
        if isinstance(ctx_list, list):
            cuenta_en_ctx = next(
                (c for c in ctx_list if str(c.get("id")) == str(cuenta_id)),
                None,
            )

        if not cuenta_en_ctx:
            add_err("cuenta_id", "La cuenta seleccionada no existe en el contexto disponible")
        else:
            # Aplicamos las mismas reglas que para una cuenta principal válida,
            # pero SOLO leyendo el snapshot que viene en account_list_raw.
            tipo_cuenta_raw = cuenta_en_ctx.get("tipo_cuenta")
            tipo_cuenta = (
                tipo_cuenta_raw.value if isinstance(tipo_cuenta_raw, TipoCuenta) else tipo_cuenta_raw
            )
            tipo_cuenta = (tipo_cuenta or "").strip().lower() if isinstance(tipo_cuenta, str) else ""

            nombre = (cuenta_en_ctx.get("nombre") or "").strip()
            apellido_1 = (cuenta_en_ctx.get("apellido_1") or "").strip()
            telefono = (cuenta_en_ctx.get("telefono") or "").strip()
            email = (cuenta_en_ctx.get("email") or "").strip()
            factura_oficial = _to_bool(cuenta_en_ctx.get("factura_oficial"))
            tipo_documento = (cuenta_en_ctx.get("tipo_documento") or "").strip()
            numero_documento = (cuenta_en_ctx.get("numero_documento") or "").strip()

            # Tipo de cuenta
            if tipo_cuenta not in ("persona", "empresa"):
                add_err("tipo_cuenta", "El tipo de cuenta debe ser 'persona' o 'empresa' para poder seleccionarse")

            # Reglas por tipo
            if tipo_cuenta == "persona":
                if not nombre:
                    add_err("nombre", "El nombre es obligatorio para personas")
                if not apellido_1:
                    add_err("apellido_1", "El primer apellido es obligatorio para personas")
            elif tipo_cuenta == "empresa":
                if not nombre:
                    add_err("nombre", "El nombre es obligatorio para empresas")

            # Teléfono obligatorio
            if not telefono:
                add_err("telefono", "El teléfono es obligatorio para seleccionar la cuenta")

            # Email obligatorio + formato
            if not email:
                add_err("email", "El email es obligatorio para seleccionar la cuenta")
            else:
                try:
                    EmailStrAdapter.validate_python(email)
                except ValidationError:
                    add_err("email", "El email tiene un formato inválido")

            # Factura oficial ⇒ documento obligatorio
            if factura_oficial:
                if not tipo_documento:
                    add_err("tipo_documento", "Debe indicar tipo_documento si factura_oficial es True")
                if not numero_documento:
                    add_err("numero_documento", "Debe indicar numero_documento si factura_oficial es True")
            else:
                if numero_documento and not tipo_documento:
                    add_err("tipo_documento", "Indica 'tipo_documento' si informas numero_documento")

        if line_errors:
            raise ValidationError.from_exception_data(
                cls.__name__,
                line_errors,
                input_type="python",
            )

        return data


# ---------- Crear ----------
class CreateCuentaArgs(BaseModel):
    """
    Crea una cuenta de facturación para el usuario actual.
    Reglas:
      - tipo_cuenta=persona  => nombre y apellido_1 obligatorios (no vacíos)
      - tipo_cuenta=empresa  => nombre obligatorio (no vacío)
      - email obligatorio (formato válido)
      - factura_oficial=True  => numero_documento (NIF) obligatorio; teléfono recomendado (no obligatorio)
    """
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    tipo_cuenta: TipoCuenta = Field(..., description="persona | empresa. obligatorio")
    nombre: Optional[str] = Field(None, max_length=120, description="Nombre o razón social.")
    apellido_1: Optional[str] = Field(None, max_length=128, description="Primer apellido (obligatorio si persona).")
    apellido_2: Optional[str] = Field(None, max_length=128, description="Segundo apellido (opcional, solo en persona).")

    telefono: Optional[str] = Field(None, max_length=500, description="Teléfono de contacto.")
    email: EmailStr = Field(..., description="Correo de contacto (obligatorio).")

    factura_oficial: bool = Field(
        False,
        description=(
            "¿Requiere facturación oficial? Si es True el tipo de documento fiscal "
            "y el documento fiscal son obligatorios."
        ),
    )
    tipo_documento: Optional[str] = Field(None, max_length=120, description="Tipo de documento fiscal (ej. NIF/RNC).")
    numero_documento: Optional[str] = Field(
        None,
        max_length=40,
        description="NIF/RNC (obligatorio solo si factura_oficial=True).",
    )

    sexo: Optional[str] = Field(None, max_length=40, description="Inferido del nombre, no preguntar al usuario")
    nacionalidad: Optional[str] = Field(
        None,
        max_length=120,
        description="Nacionalidad, preguntar amablemente si no está presente",
    )
    fecha_nacimiento: Optional[date] = Field(
        None,
        description="Fecha de nacimiento, preguntar amablemente si no está presente",
    )

    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)

    @field_validator(
        "nombre",
        "apellido_1",
        "apellido_2",
        "telefono",
        "tipo_documento",
        "numero_documento",
        "sexo",
        "nacionalidad",
        mode="before",
    )
    @classmethod
    def _norm_str(cls, v):
        return _blank_to_none(v)

    @model_validator(mode="after")
    def _rules(self):
        if self.tipo_cuenta == TipoCuenta.persona:
            if _blank_to_none(self.nombre) is None:
                raise ValueError("Para persona, 'nombre' es obligatorio.")
            if _blank_to_none(self.apellido_1) is None:
                raise ValueError("Para persona, 'apellido_1' es obligatorio.")
        elif self.tipo_cuenta == TipoCuenta.empresa:
            if _blank_to_none(self.nombre) is None:
                raise ValueError("Para empresa, 'nombre' es obligatorio.")

        if self.factura_oficial:
            if _blank_to_none(self.numero_documento) is None:
                raise ValueError("Si 'factura_oficial' es True, 'numero_documento' (NIF) es obligatorio.")
            if _blank_to_none(self.tipo_documento) is None:
                raise ValueError("Indica 'tipo_documento' (p. ej., NIF/RNC).")

        if _blank_to_none(self.numero_documento) is not None:
            if _blank_to_none(self.tipo_documento) is None:
                raise ValueError("Indica 'tipo_documento' (p. ej., NIF/RNC).")

        return self


# ---------- Update ----------
class UpdateCuentaInput(BaseModel):
    """
    Entrada para actualizar una cuenta de facturación.

    La validación se hace combinando:
      - los datos del payload
      - con los datos existentes de la cuenta en `refs.account_ctx.account_list_raw`

    Reglas:
      - Para cuentas NO principales: solo se valida tipo_cuenta si viene mal.
      - Para la cuenta PRINCIPAL: se consideran "obligatorios" (payload + BD):
          * tipo_cuenta (persona/empresa)
          * nombre (+ apellido_1 si persona)
          * email válido
          * teléfono
          * si factura_oficial=True => tipo_documento + numero_documento
      - Si faltan esos datos para el principal, el esquema falla (ValidationError)
        y la tool no debería ejecutarse.
    """
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    # --- Identificador ---
    cuenta_id: UUID = Field(
        ...,
        description=(
            "ID de la cuenta a actualizar. Usa el id de `llm_ctx.views.account.account_list` "
            "(o `llm_ctx.views.account.account_list_raw` si solo está ese snapshot), "
            "o `llm_ctx.views.selected.selected_account_id` si ya hay una cuenta seleccionada. "
            "VIEW=account.account_list"
        ),
    )

    # --- Valores finales (opcionales, se fusionan con lo de BD) ---
    tipo_cuenta: Optional[str] = Field(None, description="Tipo de cuenta: persona | empresa")
    nombre: Optional[str] = Field(None, max_length=120, description="Nombre o razón social")
    apellido_1: Optional[str] = Field(None, max_length=128, description="Primer apellido")
    apellido_2: Optional[str] = Field(None, max_length=128, description="Segundo apellido")
    telefono: Optional[str] = Field(None, max_length=500, description="Teléfono")
    email: Optional[str] = Field(None, description="Correo de contacto")

    factura_oficial: Optional[bool] = Field(None, description="Flag de factura oficial")
    tipo_documento: Optional[str] = Field(None, max_length=120, description="Tipo de documento fiscal")
    numero_documento: Optional[str] = Field(None, max_length=40, description="Documento fiscal")

    sexo: Optional[str] = Field(None, max_length=40, description="Inferido del nombre, no preguntar al usuario")
    nacionalidad: Optional[str] = Field(
        None,
        max_length=120,
        description="Nacionalidad, preguntar amablemente si no está presente",
    )
    fecha_nacimiento: Optional[date] = Field(
        None,
        description="Fecha de nacimiento, preguntar amablemente si no está presente",
    )

    is_principal: Optional[bool] = Field(None, description="Flag de cuenta principal, calculado")
    is_valid: Optional[bool] = Field(None, description="Flag de estado de datos de la cuenta, calculado")

    # --- Contexto inyectado ---
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)

    @field_validator(
        "nombre",
        "apellido_1",
        "apellido_2",
        "telefono",
        "tipo_documento",
        "numero_documento",
        "sexo",
        "nacionalidad",
        "email",
        mode="before",
    )
    @classmethod
    def _norm_update_str(cls, v):
        return _blank_to_none(v)

    @model_validator(mode="before")
    @classmethod
    def completar_y_validar(cls, data: Any) -> Any:
        if data is None:
            data = {}
        elif not isinstance(data, dict):
            try:
                data = dict(data)
            except Exception:
                data = {}
        else:
            data = dict(data)

        line_errors: list[dict] = []

        def add_err(loc: str | Tuple[str, ...], msg: str):
            loc_tuple = tuple(loc) if isinstance(loc, (list, tuple)) else (loc,)
            line_errors.append(
                {
                    "type": "value_error",
                    "loc": loc_tuple,
                    "msg": msg,
                    "input": data.get(loc_tuple[0]) if isinstance(data, dict) else None,
                    "ctx": {"error": msg},
                }
            )

        refs = data.get("refs") or {}
        account_ctx = refs.get("account_ctx") if isinstance(refs, dict) else None
        ctx_list = account_ctx.get("account_list_raw") if isinstance(account_ctx, dict) else None

        # 1) Completar desde contexto (snapshot de BD)
        cuenta_id = data.get("cuenta_id")
        cuenta_en_ctx = None
        if isinstance(ctx_list, list) and cuenta_id is not None:
            cuenta_en_ctx = next(
                (c for c in ctx_list if str(c.get("id")) == str(cuenta_id)),
                None,
            )
            if cuenta_en_ctx:
                for campo in (
                    "tipo_cuenta",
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
                    if data.get(campo) is None and cuenta_en_ctx.get(campo) is not None:
                        data[campo] = cuenta_en_ctx.get(campo)

        # 2) Calcular is_principal desde contexto
        is_principal = False
        if cuenta_en_ctx and isinstance(cuenta_en_ctx, dict):
            is_principal = bool(cuenta_en_ctx.get("is_principal", False))
        data["is_principal"] = is_principal

        # 3) Validaciones de negocio
        tipo_cuenta_raw = data.get("tipo_cuenta")
        tipo_cuenta = (tipo_cuenta_raw or "").strip().lower() if isinstance(tipo_cuenta_raw, str) else ""

        # Validación ligera común (tipo_cuenta mal formado)
        if tipo_cuenta not in ("", "persona", "empresa"):
            add_err("tipo_cuenta", "El tipo de cuenta debe ser 'persona' o 'empresa'")

        # Validación fuerte SOLO para la cuenta principal
        if is_principal:
            if not tipo_cuenta:
                add_err("tipo_cuenta", "El tipo de cuenta es obligatorio para la cuenta principal")

            nombre = (data.get("nombre") or "").strip()
            apellido_1 = (data.get("apellido_1") or "").strip()
            telefono = (data.get("telefono") or "").strip()
            email = (data.get("email") or "").strip()
            tipo_documento = (data.get("tipo_documento") or "").strip()
            numero_documento = (data.get("numero_documento") or "").strip()
            factura_oficial = _to_bool(data.get("factura_oficial"))

            if tipo_cuenta == "persona":
                if not nombre:
                    add_err("nombre", "El nombre es obligatorio para personas (principal)")
                if not apellido_1:
                    add_err("apellido_1", "El primer apellido es obligatorio para personas (principal)")
            elif tipo_cuenta == "empresa":
                if not nombre:
                    add_err("nombre", "El nombre es obligatorio para empresas (principal)")

            if not telefono:
                add_err("telefono", "El teléfono es obligatorio para la cuenta principal")

            if not email:
                add_err("email", "El email es obligatorio para la cuenta principal")
            else:
                try:
                    EmailStrAdapter.validate_python(email)
                except ValidationError:
                    add_err("email", "El email tiene un formato inválido")

            if factura_oficial:
                if not tipo_documento:
                    add_err("tipo_documento", "Debe indicar tipo_documento si factura_oficial es True (principal)")
                if not numero_documento:
                    add_err("numero_documento", "Debe indicar numero_documento si factura_oficial es True (principal)")
            else:
                if numero_documento and not tipo_documento:
                    add_err("tipo_documento", "Indica 'tipo_documento' si informas numero_documento (principal)")

            if tipo_cuenta == "persona":
                fn = data.get("fecha_nacimiento")
                if isinstance(fn, date) and fn > date.today():
                    add_err("fecha_nacimiento", "La fecha de nacimiento no puede ser futura")

        data["is_valid"] = len(line_errors) == 0 if is_principal else True

        if line_errors:
            raise ValidationError.from_exception_data(
                cls.__name__,
                line_errors,
                input_type="python",
            )

        return data
