from typing import Any, Optional, Literal
from pydantic import BaseModel, Field, model_validator
import re

EMAIL_RE  = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE  = re.compile(r"^\+?\d[\d\s\-().]{5,}$")

def _from_refs(refs: dict | None) -> Optional[str]:
    if not refs:
        return None
    uc = (refs.get("user_ctx") or {}) if isinstance(refs, dict) else {}
    # orden de preferencia: contacto explícito > email > teléfono
    for k in ("contacto", "email", "correo", "mail", "telefono", "tel"):
        v = uc.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None

def _is_valid_contact(v: str) -> bool:
    s = (v or "").strip()
    return bool(EMAIL_RE.match(s) or PHONE_RE.match(s))

def _append_contact_to_summary(summary: str, contact: str) -> str:
    # evita duplicar si ya aparece igual
    if contact and contact.lower() in (summary or "").lower():
        return summary
    # añade en una línea aparte
    sep = "\n" if summary and not summary.endswith("\n") else ""
    return f"{summary}{sep}Contacto: {contact}"

class RequestHelpArgs(BaseModel):
    summary: str = Field(
        ...,
        description=(
            "Resumen claro y breve de la situación. El modelo añadirá al resumen el contacto elegido."
        ),
    )
    message_to_user: Optional[str] = Field(
        None,
        description=(
            "Mensaje opcional para el usuario tras crear la solicitud de ayuda."
        ),
    )
    # usuario puede dejarlo vacío: el modelo propondrá uno desde refs
    contacto: Optional[str] = Field(
        None, description="Correo o teléfono de contacto; si no se indica, se propondrá desde el contexto."
    )
    kind: Literal["user_request", "bot_issue"] = Field(..., description="Motivo de la solicitud")
    refs: Optional[dict[str, Any]] = Field(default=None, exclude=True)

    # auxiliar (no se persiste): para saber si fue sugerido o introducido por el usuario
    contacto_origen: Literal["user_input", "suggested"] | None = Field(default=None, exclude=True)

    @model_validator(mode="before")
    @classmethod
    def _fill_or_require_contact(cls, data: dict[str, Any]) -> dict[str, Any]:
        data = dict(data or {})
        contact = (data.get("contacto") or "").strip()
        # 1) si no viene, intenta proponer desde refs
        if not contact:
            suggested = _from_refs(data.get("refs"))
            if suggested:
                data["contacto"] = suggested
                data["contacto_origen"] = "suggested"
            else:
                # sin sugerencia ni input → pedimos contacto
                raise ValueError("Falta un medio de contacto (email o teléfono).")
        else:
            data["contacto_origen"] = "user_input"
        return data

    @model_validator(mode="after")
    def _validate_and_embed_contact(self):
        # 2) valida formato del contacto (email o teléfono)
        if not _is_valid_contact(self.contacto or ""):
            raise ValueError(
                f"El contacto '{self.contacto}' no parece un correo ni un teléfono válido."
            )
        # 3) incluye SIEMPRE el contacto elegido dentro del summary (sin duplicar)
        self.summary = _append_contact_to_summary(self.summary, self.contacto or "")
        return self
