# graph/tools_pkg/accesos_tool.py
from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID
from datetime import datetime

from fastapi.logger import logger
from langchain_core.tools import StructuredTool

from app.models.empresa import Empresa
from app.models.user import User
from app.models.edificio import Edificio
from app.models.acceso import Acceso as AccesoModel
from app.schemas.acceso import AccesoCreate
from app import crud

from app.services.qr_utils import (
    build_acceso_qr_value,
    build_operator_qr_url,
    build_public_qr_png_link,
    build_qr_png_bytes,
)
from app.services.meta_service import send_access_qr_whatsapp
from app.utils.phone import normalize_phone_for_storage, PhoneNumberError
from app.utils.utils import send_email
from app.crud.session_state import crud_session_state

from app.graph.tools_schemas.accesos import CrearAccesoArgs, CrearAccesoResult


def _parse_iso_dt(s: str) -> datetime:
    """
    Admite 'YYYY-MM-DDTHH:MM' o 'YYYY-MM-DD HH:MM'.
    """
    s = (s or "").strip()
    if "T" not in s and " " in s:
        s = s.replace(" ", "T", 1)
    return datetime.fromisoformat(s)


def _resolve_edificio_id(db, empresa_id: UUID, args: CrearAccesoArgs) -> UUID:
    """
    Resuelve el UUID del edificio a utilizar para el acceso.

    Prioridad:
      1) args.edificio_id si viene explícito.
      2) args.edificio_nombre (búsqueda parcial por nombre).
      3) Si no se ha proporcionado nada, seleccionar automáticamente
         el primer edificio de la empresa.

    En el escenario actual se asume un único edificio por empresa, por lo que
    normalmente el LLM NO debe preguntar al usuario qué edificio quiere usar.
    """
    # 1) Explícito: el agente o un flujo avanzado ya ha elegido el edificio.
    if args.edificio_id:
        return UUID(str(args.edificio_id))

    # 2) Fallback por nombre, solo si se ha rellenado edificio_nombre.
    if args.edificio_nombre:
        nombre = args.edificio_nombre.strip()
        if nombre:
            q = (
                db.query(Edificio)
                .filter(Edificio.empresa_id == empresa_id)
                .filter(Edificio.nombre.ilike(f"%{nombre}%"))
            )
            found = q.first()
            if found:
                return UUID(str(found.id))

    # 3) Comportamiento por defecto: usar el primer edificio de la empresa.
    edificios = (
        db.query(Edificio)
        .filter(Edificio.empresa_id == empresa_id)
        .order_by(Edificio.id.asc())
        .all()
    )
    if not edificios:
        # Esto ya es un problema de configuración, no de diálogo.
        raise ValueError(
            "No hay ningún edificio configurado para esta empresa. "
            "Configura al menos un edificio en el panel antes de crear accesos."
        )
        
    # Caso actual: se asume un único edificio por empresa → usamos el primero.
    return UUID(str(edificios[0].id))



def _normalize_phone_or_none(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    try:
        return normalize_phone_for_storage(raw, default_region="DO")
    except PhoneNumberError:
        # Dejamos que el backend valide si es estrictamente válido;
        # aquí intentamos estandarizar sin romper la creación.
        return raw


def _edificio_label(db, empresa_id: UUID, edificio_id: UUID) -> str:
    """
    Devuelve 'Nombre + descripción' del edificio si existe,
    o bien el UUID en string como fallback.
    """
    label = str(edificio_id)
    edificio = (
        db.query(Edificio)
        .filter(Edificio.empresa_id == empresa_id, Edificio.id == edificio_id)
        .first()
    )
    if not edificio:
        return label

    base = (edificio.nombre or "").strip() or label
    desc = (edificio.descripcion or "").strip()
    if desc:
        return f"{base} - {desc}"
    return base


def _lang_key(raw: Optional[str]) -> str:
    lang = str(raw or "es").strip().lower().replace("_", "-")
    return lang.split("-")[0] if lang else "es"


def _build_access_summary(*, lang_code: str, edificio_label: str, acceso: AccesoModel) -> str:
    lang = _lang_key(lang_code)
    texts = {
        "es": {
            "title": "Acceso autorizado",
            "building": "Edificio",
            "name": "Nombre",
            "document": "Documento",
            "phone": "Teléfono",
            "email": "Email",
            "entry": "Entrada",
            "exit": "Salida",
            "companions": "Acompañantes",
            "plate": "Matrícula",
        },
        "en": {
            "title": "Authorized access",
            "building": "Building",
            "name": "Name",
            "document": "Document",
            "phone": "Phone",
            "email": "Email",
            "entry": "Entry",
            "exit": "Exit",
            "companions": "Companions",
            "plate": "License plate",
        },
        "fr": {
            "title": "Acces autorisé",
            "building": "Bâtiment",
            "name": "Nom",
            "document": "Document",
            "phone": "Téléphone",
            "email": "E-mail",
            "entry": "Entrée",
            "exit": "Sortie",
            "companions": "Accompagnants",
            "plate": "Plaque d'immatriculation",
        },
    }.get(lang, {
        "title": "Acceso autorizado",
        "building": "Edificio",
        "name": "Nombre",
        "document": "Documento",
        "phone": "Teléfono",
        "email": "Email",
        "entry": "Entrada",
        "exit": "Salida",
        "companions": "Acompañantes",
        "plate": "Matrícula",
    })

    return (
        f"{texts['title']}:\n"
        f"- {texts['building']}: {edificio_label}\n"
        f"- {texts['name']}: {acceso.nombre_completo}\n"
        f"- {texts['document']}: {acceso.numero_documento or '-'}\n"
        f"- {texts['phone']}: {acceso.telefono or '-'}\n"
        f"- {texts['email']}: {acceso.email or '-'}\n"
        f"- {texts['entry']}: {acceso.fecha_hora_entrada.isoformat()}\n"
        f"- {texts['exit']}: {acceso.fecha_hora_salida.isoformat()}\n"
        f"- {texts['companions']}: {acceso.num_acompanantes}\n"
        f"- {texts['plate']}: {acceso.matricula_vehiculo or '-'}\n"
    )


def _resolve_selected_address_label(state: Dict[str, Any], direccion_id: Optional[str]) -> Optional[str]:
    if not direccion_id:
        return None

    refs = state.get("refs") or {}
    address_ctx = refs.get("address_ctx") or {}
    candidates = list(address_ctx.get("address_list") or []) + list(address_ctx.get("address_list_raw") or [])

    for item in candidates:
        if not isinstance(item, dict):
            continue
        if str(item.get("id") or item.get("direccion_id") or "") != str(direccion_id):
            continue
        text = item.get("text") or item.get("direccion_completa") or item.get("selected_address")
        if isinstance(text, str) and text.strip():
            return text.strip()

    return None


def _build_access_confirm_message(args: Dict[str, Any], state: Dict[str, Any]) -> str:
    refs = state.get("refs") or {}
    lang = _lang_key(state.get("lang") or refs.get("lang"))
    selected_ctx = refs.get("selected_ctx") or {}
    direccion_id = args.get("direccion_id") or selected_ctx.get("selected_address_id")
    address_label = _resolve_selected_address_label(state, str(direccion_id) if direccion_id else None)

    texts = {
        "es": {
            "intro": "Voy a crear un acceso con los siguientes datos:",
            "address": "Dirección",
            "name": "Nombre completo",
            "document": "Número de documento",
            "email": "Email",
            "phone": "Teléfono móvil",
            "plate": "Matrícula del vehículo",
            "companions": "Número de acompañantes",
            "entry": "Fecha y hora de entrada",
            "exit": "Fecha y hora de salida",
            "send": "Enviar acceso al autorizado",
            "yes": "Sí",
            "no": "No",
            "confirm": "¿Confirma que desea proceder con la creación de este acceso?",
        },
        "en": {
            "intro": "I am going to create an access with the following details:",
            "address": "Address",
            "name": "Full name",
            "document": "Document number",
            "email": "Email",
            "phone": "Mobile phone",
            "plate": "Vehicle license plate",
            "companions": "Number of companions",
            "entry": "Entry date and time",
            "exit": "Exit date and time",
            "send": "Send access to the authorized person",
            "yes": "Yes",
            "no": "No",
            "confirm": "Do you confirm that you want to proceed with creating this access?",
        },
        "fr": {
            "intro": "Je vais créer un accès avec les informations suivantes :",
            "address": "Adresse",
            "name": "Nom complet",
            "document": "Numéro de document",
            "email": "E-mail",
            "phone": "Téléphone mobile",
            "plate": "Plaque d'immatriculation",
            "companions": "Nombre d'accompagnants",
            "entry": "Date et heure d'entrée",
            "exit": "Date et heure de sortie",
            "send": "Envoyer l'accès à la personne autorisée",
            "yes": "Oui",
            "no": "Non",
            "confirm": "Confirmez-vous que vous souhaitez procéder à la création de cet accès ?",
        },
    }.get(lang, {})

    if not texts:
        texts = {
            "intro": "Voy a crear un acceso con los siguientes datos:",
            "address": "Dirección",
            "name": "Nombre completo",
            "document": "Número de documento",
            "email": "Email",
            "phone": "Teléfono móvil",
            "plate": "Matrícula del vehículo",
            "companions": "Número de acompañantes",
            "entry": "Fecha y hora de entrada",
            "exit": "Fecha y hora de salida",
            "send": "Enviar acceso al autorizado",
            "yes": "Sí",
            "no": "No",
            "confirm": "¿Confirma que desea proceder con la creación de este acceso?",
        }

    lines = [texts["intro"], ""]

    ordered_fields = [
        ("nombre_completo", texts["name"]),
        ("numero_documento", texts["document"]),
        ("email", texts["email"]),
        ("telefono", texts["phone"]),
        ("matricula_vehiculo", texts["plate"]),
        ("num_acompanantes", texts["companions"]),
        ("fecha_hora_entrada", texts["entry"]),
        ("fecha_hora_salida", texts["exit"]),
    ]

    if address_label:
        lines.append(f"{texts['address']}: {address_label}")

    for key, label in ordered_fields:
        value = args.get(key)
        if value not in (None, "", []):
            lines.append(f"{label}: {value}")

    if "enviar_autorizado" in args:
        lines.append(f"{texts['send']}: {texts['yes'] if args.get('enviar_autorizado') else texts['no']}")

    lines.extend(["", texts["confirm"]])
    return "\n".join(lines)


class CrearAccesoToolFactory:
    """
    Factory de herramientas para gestionar ACCESOS desde el chat.
    """

    def __init__(self, ctx):
        """
        ctx puede ser:
          - un objeto con atributos: db, empresa, user
          - o un dict con claves: "db", "empresa", "user"
        """
        self.ctx = ctx

    def _get_ctx(self, key: str):
        if isinstance(self.ctx, dict):
            return self.ctx[key]
        return getattr(self.ctx, key)

    def _resolve_language_code(self, db, empresa: Empresa) -> str:
        if isinstance(self.ctx, dict):
            raw_lang = self.ctx.get("lang")
            if isinstance(raw_lang, str) and raw_lang.strip():
                return raw_lang.strip()

            refs = self.ctx.get("refs") or {}
            refs_lang = refs.get("lang")
            if isinstance(refs_lang, str) and refs_lang.strip():
                return refs_lang.strip()

            session_id = self.ctx.get("session_id")
            if session_id:
                try:
                    snap = crud_session_state.get_state(db, session_id) or {}
                    snap_lang = str(snap.get("lang") or "").strip()
                    if snap_lang:
                        return snap_lang
                except Exception:
                    logger.exception("[ACCESOS_TOOL] Error resolviendo idioma desde session_state")

        return str(getattr(empresa, "default_language", "es") or "es").strip()

    def _crear_acceso_impl(self, **raw_kwargs) -> CrearAccesoResult:
        """
        Implementación real del tool.
        Contempla:
          - Validación de que, si enviar_autorizado es True, haya email y/o teléfono del autorizado.
          - Envío de email + QR y WhatsApp a la cuenta asociada a la dirección (si tiene contacto).
          - Envío opcional de email + QR y WhatsApp al autorizado, si enviar_autorizado es True.
        """
        args = CrearAccesoArgs(**raw_kwargs)

        db = self._get_ctx("db")

        try:
            empresa: Empresa = self._get_ctx("empresa")
            empresa_id = empresa.id
        except Exception:
            try:
                empresa_id = self._get_ctx("empresa_id")
            except Exception:
                raise ValueError(
                    "No se pudo determinar la empresa en el contexto "
                    "(falta 'empresa' o 'empresa_id')."
                )
            empresa = (
                db.query(Empresa)
                .filter(Empresa.id == empresa_id)
                .first()
            )
            if not empresa:
                raise ValueError(
                    "No se encontró la empresa indicada para crear el acceso."
                )

        # --- Usuario: objeto.user.id o user_id plano ---
        created_by = None
        try:
            user: User = self._get_ctx("user")
            created_by = getattr(user, "id", None) or user  # por si llega ya como UUID/str
        except Exception:
            try:
                created_by = self._get_ctx("user_id")
            except Exception:
                created_by = None  # si tu CRUD no lo requiere, seguimos sin él

        # Validaciones básicas + resolución de IDs
        edificio_id = _resolve_edificio_id(db, empresa.id, args)

        # Parse/normaliza valores
        fecha_entrada = _parse_iso_dt(args.fecha_hora_entrada)
        fecha_salida = _parse_iso_dt(args.fecha_hora_salida)
        telefono_norm = _normalize_phone_or_none(args.telefono)

        # Construimos el AccesoCreate de tu backend
        enviar_autorizado = bool(args.enviar_autorizado)
        language_code = self._resolve_language_code(db, empresa)
        acceso_in = AccesoCreate(
            edificio_id=edificio_id,
            direccion_id=args.direccion_id,  # puede ser None
            nombre_completo=args.nombre_completo,
            email=args.email,
            telefono=telefono_norm,
            numero_documento=args.numero_documento,
            enviar_autorizado=enviar_autorizado,
            matricula_vehiculo=args.matricula_vehiculo,
            num_acompanantes=args.num_acompanantes or 0,
            fecha_hora_entrada=fecha_entrada,
            fecha_hora_salida=fecha_salida,
            margen_entrada=args.margen_entrada or 0,
            margen_salida=args.margen_salida or 0,
        )

        # Validación de negocio: si se quiere enviar al autorizado, exigir email o teléfono
        if acceso_in.enviar_autorizado and not acceso_in.email and not acceso_in.telefono:
            raise ValueError(
                "Para enviar directamente al autorizado (enviar_autorizado=True) "
                "debes indicar al menos un email o un teléfono del autorizado."
            )

        # Crea el acceso vía CRUD (igual que tu ruta)
        acceso: AccesoModel = crud.crud_acceso.create(
            db,
            empresa_id=empresa.id,
            created_by=created_by,
            obj_in=acceso_in,
        )

        # QR y URLs (igual que tu ruta)
        qr_value = build_acceso_qr_value(empresa, acceso)
        qr_url = build_operator_qr_url(empresa, qr_value=qr_value)

        # PNG del QR (bytes) para email/WhatsApp
        qr_png = build_qr_png_bytes(qr_value)
        qr_cid = f"qr-acceso-{acceso.id}@accesos"

        # Etiqueta bonita de edificio (nombre + descripción)
        edificio_label = _edificio_label(db, empresa.id, acceso.edificio_id)

        # Mensaje resumen para correo/whatsapp
        resumen = _build_access_summary(
            lang_code=language_code,
            edificio_label=edificio_label,
            acceso=acceso,
        )

        qr_public_link: Optional[str] = None

        def ensure_qr_public_link() -> Optional[str]:
            nonlocal qr_public_link
            if qr_public_link is not None:
                return qr_public_link

            qr_public_link = build_public_qr_png_link(
                empresa=empresa,
                file_stem=str(acceso.id),
                png_bytes=qr_png,
            )
            return qr_public_link

        # ==========================
        # Notificaciones a la CUENTA asociada a la dirección
        # ==========================
        try:
            cuenta_email: Optional[str] = None
            cuenta_nombre: str = ""
            cuenta_telefono: Optional[str] = None

            # acceso.direccion -> Direccion; direccion.cuenta -> Cuenta
            if getattr(acceso, "direccion", None) and getattr(acceso.direccion, "cuenta", None):
                cuenta = acceso.direccion.cuenta
                cuenta_email = getattr(cuenta, "email", None)
                cuenta_telefono = getattr(cuenta, "telefono", None)
                cuenta_nombre = (
                    getattr(cuenta, "nombre", None)
                    or getattr(cuenta, "razon_social", None)
                    or ""
                )

            # Email a la cuenta (si tiene)
            if cuenta_email:
                html_cuenta = f"""
                <p>Hola {cuenta_nombre or ''},</p>

                <p>Se ha creado una nueva gestión de acceso asociada a una de sus direcciones.</p>

                <p><strong>Resumen del acceso:</strong></p>
                <ul>
                  <li><strong>Edificio:</strong> {edificio_label}</li>
                  <li><strong>Visitante:</strong> {acceso.nombre_completo}</li>
                  <li><strong>Documento:</strong> {acceso.numero_documento or '-'}</li>
                  <li><strong>Teléfono visitante:</strong> {acceso.telefono or '-'}</li>
                  <li><strong>Email visitante:</strong> {acceso.email or '-'}</li>
                  <li><strong>Entrada prevista:</strong> {acceso.fecha_hora_entrada.isoformat()}</li>
                  <li><strong>Salida prevista:</strong> {acceso.fecha_hora_salida.isoformat()}</li>
                  <li><strong>Acompañantes:</strong> {acceso.num_acompanantes}</li>
                  <li><strong>Matrícula vehículo:</strong> {acceso.matricula_vehiculo or '-'}</li>
                </ul>

                <p><strong>QR de acceso:</strong></p>
                <p>
                  <img src="cid:{qr_cid}" alt="QR de acceso" width="220" height="220" />
                </p>

                <p>Este correo es informativo para que tenga constancia del acceso gestionado.</p>
                """

                try:
                    send_email(
                        email_to=cuenta_email,
                        subject=f"Nueva gestión de acceso en {edificio_label}",
                        html_content=html_cuenta,
                        db=db,
                        empresa_id=empresa_id,
                        inline_images=[
                            {
                                "cid": qr_cid,
                                "filename": f"qr-acceso-{acceso.id}.png",
                                "content_type": "image/png",
                                "data": qr_png,
                            }
                        ],
                    )
                except Exception:
                    # No rompemos la creación por fallo externo
                    logger.exception(
                        "[ACCESOS_TOOL] Error enviando email a la cuenta: %s",
                        cuenta_email,
                    )

            # WhatsApp a la cuenta (si tiene teléfono)
            if cuenta_telefono:
                try:
                    telefono_cuenta_norm = _normalize_phone_or_none(cuenta_telefono)
                    if telefono_cuenta_norm:
                        qr_link = ensure_qr_public_link()
                        if qr_link:
                            send_access_qr_whatsapp(
                                empresa=empresa,
                                to=telefono_cuenta_norm,
                                message=resumen,
                                language_code=language_code,
                                image_link=qr_link,
                                template_params={
                                    "edificio": edificio_label,
                                    "nombre": acceso.nombre_completo,
                                    "documento": acceso.numero_documento or "-",
                                    "telefono": acceso.telefono or "-",
                                    "email": acceso.email or "-",
                                    "entrada": acceso.fecha_hora_entrada.isoformat(),
                                    "salida": acceso.fecha_hora_salida.isoformat(),
                                    "acompanantes": str(acceso.num_acompanantes or 0),
                                    "matricula": acceso.matricula_vehiculo or "-",
                                },
                            )
                except Exception:
                    # Tampoco rompemos la creación por fallo externo
                    logger.exception("[ACCESOS_TOOL] Error enviando WhatsApp a la cuenta")

        except Exception:
            # Nunca rompemos la creación del acceso por errores de notificación a la cuenta
            logger.exception(
                "[ACCESOS_TOOL] Error general notificando a la cuenta de la dirección"
            )

        # =================================
        # Notificaciones al AUTORIZADO
        # =================================
        if acceso.enviar_autorizado:
            # Email al autorizado
            if acceso.email:
                html = f"""
                <p><strong>Acceso autorizado:</strong></p>
                <ul>
                  <li><strong>Edificio:</strong> {edificio_label}</li>
                  <li><strong>Nombre:</strong> {acceso.nombre_completo}</li>
                  <li><strong>Documento:</strong> {acceso.numero_documento or '-'}</li>
                  <li><strong>Teléfono:</strong> {acceso.telefono or '-'}</li>
                  <li><strong>Email:</strong> {acceso.email or '-'}</li>
                  <li><strong>Entrada:</strong> {acceso.fecha_hora_entrada.isoformat()}</li>
                  <li><strong>Salida:</strong> {acceso.fecha_hora_salida.isoformat()}</li>
                  <li><strong>Acompañantes:</strong> {acceso.num_acompanantes}</li>
                  <li><strong>Matrícula:</strong> {acceso.matricula_vehiculo or '-'}</li>
                </ul>

                <p><strong>QR de acceso:</strong></p>
                <p>
                  <img src="cid:{qr_cid}" alt="QR de acceso" width="220" height="220" />
                </p>
                """
                try:
                    send_email(
                        email_to=acceso.email,
                        subject="Acceso autorizado",
                        html_content=html,
                        db=db,
                        empresa_id=empresa_id,
                        inline_images=[
                            {
                                "cid": qr_cid,
                                "filename": f"qr-acceso-{acceso.id}.png",
                                "content_type": "image/png",
                                "data": qr_png,
                            }
                        ],
                    )
                except Exception:
                    # No rompemos la creación por fallo externo
                    logger.exception(
                        "[ACCESOS_TOOL] Error enviando email al autorizado: %s",
                        acceso.email,
                    )

            # WhatsApp al autorizado
            if acceso.telefono:
                try:
                    qr_link = ensure_qr_public_link()
                    if qr_link:
                        send_access_qr_whatsapp(
                            empresa=empresa,
                            to=acceso.telefono,
                            message=resumen,
                            language_code=language_code,
                            image_link=qr_link,
                            template_params={
                                "edificio": edificio_label,
                                "nombre": acceso.nombre_completo,
                                "documento": acceso.numero_documento or "-",
                                "telefono": acceso.telefono or "-",
                                "email": acceso.email or "-",
                                "entrada": acceso.fecha_hora_entrada.isoformat(),
                                "salida": acceso.fecha_hora_salida.isoformat(),
                                "acompanantes": str(acceso.num_acompanantes or 0),
                                "matricula": acceso.matricula_vehiculo or "-",
                            },
                        )
                except Exception:
                    # Tampoco rompemos la creación por fallo externo
                    logger.exception("[ACCESOS_TOOL] Error enviando WhatsApp al autorizado")

        return CrearAccesoResult(
            id=str(acceso.id),
            nombre_completo=acceso.nombre_completo,
            estado=str(acceso.estado),
            fecha_hora_entrada=acceso.fecha_hora_entrada.isoformat(),
            fecha_hora_salida=acceso.fecha_hora_salida.isoformat(),
            qr_value=qr_value,
            qr_url_operador=qr_url,
            resumen=resumen,
        )

    def build(self) -> List[StructuredTool]:
        """
        Expone la herramienta como StructuredTool.
        """
        tool = StructuredTool.from_function(
            name="crear_acceso_tool",
            description=(
            "Crea una nueva gestión de ACCESO (también llamado pase para invitados, "
            "gestión de invitados, acceso de invitados, pase de invitados, pase de acceso, "
            "permiso de acceso, registro de visitantes o pase temporal).\n\n"
            "En el escenario actual cada empresa tiene un único edificio principal, "
            "y la herramienta RESUELVE automáticamente el edificio asociado a la empresa. "
            "Por tanto, normalmente NO debes preguntar al usuario qué edificio usar ni "
            "invocar las tools de edificios para este flujo.\n"
            "Solo si el negocio incorpora varios edificios por empresa y el flujo lo exige "
            "tendría sentido pasar `edificio_id` o `edificio_nombre` en los argumentos; "
            "si no se pasan, se usará el primer edificio de la empresa.\n\n"
            "ANTES de llamar a esta herramienta debes ENTREVISTAR al usuario paso a paso, "
            "pidiendo de forma explícita todos los datos posibles del acceso, en este orden, "
            "SALVO que ya los haya proporcionado en su mensaje (en ese caso, úsalo directamente):\n"
            "1) Dirección asociada (si hay varias, que elija una de la lista de direcciones de la cuenta).\n"
            "2) Nombre completo de la persona autorizada.\n"
            "3) Número de documento de identidad (si lo tiene).\n"
            "4) Email de la persona autorizada (si quiere facilitarlo).\n"
            "5) Teléfono móvil de la persona autorizada (si quiere facilitarlo).\n"
            "6) Matrícula del vehículo (si procede).\n"
            "7) Número de acompañantes.\n"
            "8) Fecha y hora de entrada (el usuario puede decirlo en lenguaje natural, ej: "
            "\"mañana a las 07.00\"; tú debes convertirlo al formato ISO que espera la tool: YYYY-MM-DDTHH:MM).\n"
            "9) Fecha y hora de salida (igual: puede ser lenguaje natural o relativo, ej: "
            "\"24 horas más tarde\"; tú debes calcularla y pasarla también como ISO YYYY-MM-DDTHH:MM).\n"
            "10) Margen de entrada (minutos) y margen de salida (minutos).\n"
            "11) Si desea que enviemos el QR directamente al autorizado por email/WhatsApp "
            "(campo enviar_autorizado: sí/no).\n\n"
            "Cuando se cree el acceso, se notificará SIEMPRE a la cuenta asociada a la dirección (si existe) "
            "por email (y WhatsApp si tiene teléfono) con el QR y el resumen del acceso. "
            "Al autorizado solo se le notificará si enviar_autorizado=True.\n\n"
            "Haz preguntas CONCRETAS, pidiendo una o dos cosas por mensaje como máximo, y si falta algo vuelve a preguntar. "
            "NO llames a la herramienta hasta que tengas todos esos datos o el usuario diga explícitamente que algún campo "
            "no aplica o no quiere facilitarlo.\n"
            ),
            func=self._crear_acceso_impl,
            args_schema=CrearAccesoArgs,
            return_schema=CrearAccesoResult,
            metadata={
                "category": "accesos",
                "domain": "accesos",
                "write": True,
                "confirmation": "Runtime",
                "confirm_message_builder": _build_access_confirm_message,
                "is_visible": True,
                "tags": ["accesos", "qr", "autorizaciones"],
                "aliases": [
                    "crear_acceso",
                    "autorizacion_acceso",
                    "permiso_entrada",
                    "pase_invitados",
                    "pase_de_invitados",
                    "pase_para_invitados",
                    "gestion_invitados",
                    "acceso_invitados",
                    "acceso_de_invitados",
                    "pase_acceso",
                    "pase_temporal",
                    "permiso_acceso",
                    "permiso_de_acceso",
                    "gestion_de_acceso",
                    "gestion_acceso",
                    "control_accesos",
                    "registro_visitantes",
                    "gestion_visitantes",
                    "acceso_visitantes",
                    "acceso_de_visitantes",
                ],
                "level": 1,
                "intent_object": "crear:acceso",
                "allowed_procedures": [
                    "crear:pase_invitados",
                    "crear:acceso",
                    "gestionar:pase_invitados",
                    "gestionar:pase_invitados:ejecutar",
                ],
                "final_flags":""

            },
        )
        return [tool]


def build_tools(ctx) -> List[StructuredTool]:
    """
    Punto de entrada estándar usado por make_tools.
    """
    return CrearAccesoToolFactory(ctx).build()
