from typing import List, Optional, Literal
from datetime import date
from uuid import uuid4, UUID

from fastapi import (
    APIRouter,
    Depends,
    UploadFile,
    File,
    HTTPException,
    Form,
    Path,
    Request,
    Query,
)
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.models.usuario_canal import CanalAcceso
from app.services.agent_executor import procesar_mensaje_chat
from app.api.deps import get_db, get_current_user, get_empresa_actual
from app.services.usuarios_canal import get_or_create_usuario_canal
from app.crud import (
    get_user_history,
    get_current_session_messages,
    get_session_messages,
)
from app.schemas import ChatMessageRead, ChatSessionRead, UnifiedSessionResponse
from app.models import User, Empresa, ChatSession
from app.services.meta_service import send_meta_message, send_whatsapp_read_and_typing
from app.services.audio_transcription import transcribir_audio_whatsapp
from app.services.whatsapp_dedupe import dedupe_service
from app.services.chatsession import listar_sesiones_unificadas_srv
from app.utils.logger import logger
from app.core.settings_from_db import SettingsFromDB
from app.utils.datetime_tz import convert_datetimes, to_utc
from app.graph.utils.messages import strip_why_from_text, is_llm_tool_call_text

router = APIRouter(prefix="/chat", tags=["chat"])


def _sanitize_chat_message_read(msg: ChatMessageRead) -> Optional[ChatMessageRead]:
    if not msg.is_user and msg.content:
        if is_llm_tool_call_text(msg.content):
            return None
        cleaned = strip_why_from_text(msg.content)
        if cleaned != msg.content:
            return msg.model_copy(update={"content": cleaned})
    return msg


def _sanitize_chat_session_read(session: ChatSessionRead) -> ChatSessionRead:
    if session.messages:
        sanitized = [m for m in (_sanitize_chat_message_read(m) for m in session.messages) if m is not None]
        return session.model_copy(update={"messages": sanitized})
    return session


@router.post("/send", response_model=ChatMessageRead)
def send_question(
    *,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    # current_user: User = Depends(get_current_user),  # Siempre autenticado
    current_user: Optional[User] = Depends(get_current_user),
    message: str = Form(...),
    file: UploadFile = File(None),
    timezone: str = Form(None),
    mode: Literal["standard", "test"] = Form("standard"),
    session_id: Optional[str] = Form(None),
):
    canal = "web"

    canal_id = current_user.email if current_user else session_id
    if current_user:
        logger.info(f"[CHAT API]USER: {current_user.email}")

    if not canal_id:
        raise HTTPException(status_code=400, detail="Se requiere session_id para usuarios anónimos")

    """
    Envía un mensaje desde el canal web.
    - Si el usuario está logueado, usa su email como canal_id.
    - Si es anónimo, requiere session_id (UUID generado en frontend).
    """

    msg = procesar_mensaje_chat(
        db=db,
        empresa_id=empresa.id,
        canal=canal,
        canal_id=canal_id,
        mensaje=message,
        archivo=file,
        timezone=timezone,
        current_user=current_user if current_user else None,
        mode=mode,
    )
    msg_read = ChatMessageRead.model_validate(msg)
    sanitized = _sanitize_chat_message_read(msg_read)
    return sanitized if sanitized is not None else msg_read


# 📜 Historial completo de sesiones del usuario
@router.get("/history", response_model=List[ChatSessionRead])
def get_history(
    db: Session = Depends(get_db),
    empresa=Depends(get_empresa_actual),
    current_user: User = Depends(get_current_user),
    session_id: Optional[str] = None,
):
    if not current_user and not session_id:
        raise HTTPException(status_code=400, detail="Se requiere login o session_id")

    if current_user:
        user_id = current_user.id
    else:
        uc = get_or_create_usuario_canal(
            db=db,
            empresa_id=empresa.id,
            canal=CanalAcceso.web,
            canal_id=session_id,
            user_id=current_user.id if current_user else None,
        )
        user_id = uc.user_id

    tz_name = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    sessions = get_user_history(db, user_id=user_id)
    return [
        _sanitize_chat_session_read(ChatSessionRead.model_validate(convert_datetimes(s, tz_name)))
        for s in sessions
    ]


# Lista de sesiones por usuario (requiere privilegio de operador/admin)
@router.get("/sesiones", response_model=List[ChatSessionRead])
def listar_sesiones_por_usuario(
    user_id: UUID = Query(..., description="Usuario dueño de las sesiones"),
    db: Session = Depends(get_db),
    empresa=Depends(get_empresa_actual),
    current_user: User = Depends(get_current_user),
):
    tz_name = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    sesiones = get_user_history(db, user_id=user_id)
    return [
        _sanitize_chat_session_read(ChatSessionRead.model_validate(convert_datetimes(s, tz_name)))
        for s in sesiones
    ]


# Mensajes por sesión concreta
@router.get("/sesiones/{sesion_id}/mensajes", response_model=List[ChatMessageRead])
def listar_mensajes_de_sesion(
    sesion_id: UUID,
    db: Session = Depends(get_db),
    empresa=Depends(get_empresa_actual),
    current_user: User = Depends(get_current_user),
):
    ses = db.get(ChatSession, sesion_id)
    if not ses or ses.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Sesión no encontrada")

    tz_name = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    mensajes = get_session_messages(db, session_id=sesion_id)
    return [
        sm
        for sm in (
            _sanitize_chat_message_read(ChatMessageRead.model_validate(convert_datetimes(m, tz_name)))
            for m in mensajes
        )
        if sm is not None
    ]


# 📜 Mensajes de la sesión actual de canal
@router.get("/current-session", response_model=List[ChatMessageRead])
def get_current_session_history(
    *,
    db: Session = Depends(get_db),
    empresa=Depends(get_empresa_actual),
    canal: str,
    canal_id: str,
):
    tz_name = SettingsFromDB.get_empresa_timezone(db, empresa.id)
    msgs = get_current_session_messages(
        db=db,
        empresa_id=empresa.id,
        canal=canal,
        canal_id=canal_id,
    )
    return [
        sm
        for sm in (
            _sanitize_chat_message_read(ChatMessageRead.model_validate(convert_datetimes(m, tz_name)))
            for m in msgs
        )
        if sm is not None
    ]


@router.post("/clear-session")
def clear_session(
    *,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    current_user: Optional[User] = Depends(get_current_user),
    session_id: str = Form(...),
):
    """
    Limpia una sesión de chat (y sus mensajes) por ID.

    - Autenticado: permite borrar si la sesión pertenece a la empresa y (si tiene user_id) coincide con el usuario.
    - Anónimo (modo test/web): solo permite si la sesión es del canal web y canal_id coincide con session_id (token del frontend).
    """
    ses = None
    ses_uuid = None
    try:
        ses_uuid = UUID(session_id)
        ses = db.get(ChatSession, ses_uuid)
    except Exception:
        ses_uuid = None

    if not ses:
        ses = (
            db.query(ChatSession)
            .filter(
                ChatSession.empresa_id == empresa.id,
                ChatSession.canal == "web",
                ChatSession.canal_id == session_id,
            )
            .order_by(ChatSession.created_at.desc())
            .first()
        )

    if not ses or ses.empresa_id != empresa.id:
        raise HTTPException(status_code=404, detail="Sesión no encontrada")

    if current_user:
        if ses.user_id and ses.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="No autorizado a borrar esta sesión")
    else:
        # caso anónimo: solo si es canal web y canal_id es el token que envía el frontend
        canal_id_token = str(session_id)
        if ses.canal != "web" or (
            ses.canal_id
            and ses.canal_id != canal_id_token
            and (ses_uuid is None or str(ses.id) != canal_id_token)
        ):
            raise HTTPException(status_code=403, detail="Sesión no autorizada para limpiar")

    db.delete(ses)  # cascade borrará messages por delete-orphan
    db.commit()
    logger.info("[CHAT] Sesión %s eliminada (canal=%s)", session_id, ses.canal)
    return {"status": "ok", "deleted_session_id": str(session_id)}


VERIFY_TOKEN = "CHBOTBEROCAMTOKEN202508"  # Debe coincidir con el configurado en Meta


@router.get("/meta/webhook")
async def verify_meta_webhook(request: Request):
    logger.info("[CHAT API]Verificando webhook de Meta...")
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    logger.info(f"[CHAT API] Verifying Meta webhook: mode={mode}, token={token}, challenge={challenge}")
    if mode == "subscribe" and token == VERIFY_TOKEN:
        return PlainTextResponse(content=challenge, status_code=200)
    else:
        return PlainTextResponse(content="Forbidden", status_code=403)


@router.post("/meta/webhook")
async def meta_webhook(
    request: Request,
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
):
    """
    Webhook universal para mensajes entrantes desde WhatsApp, Messenger o Instagram.
    - Detecta el canal según el campo 'messaging_product'.
    - Procesa el mensaje con 'procesar_mensaje_chat'.
    - Devuelve una respuesta automática con 'send_meta_message'.
    - ADAPTADO: también procesa eventos de estado ('statuses') de WhatsApp
      y, en el caso de WhatsApp, marca el mensaje entrante como leído
      y muestra typing indicator.
    - ADAPTADO: soporta mensajes de audio/voz descargando el media y transcribiéndolo.
    """
    try:
        logger.info("[CHAT API]Webhook de Meta recibido")
        data = await request.json()
        entries = data.get("entry", [])
        if not entries:
            return {"status": "no-entry"}

        for entry in entries:
            changes = entry.get("changes", [])
            for change in changes:
                value = change.get("value", {}) or {}

                # Canal principal (whatsapp, messenger, instagram)
                canal = value.get("messaging_product")

                # Estados (statuses) de WhatsApp
                statuses = value.get("statuses", [])

                # Si no hay canal pero sí hay statuses de WhatsApp, inferirlo
                if not canal and statuses:
                    canal = "whatsapp"

                if canal not in ["whatsapp", "messenger", "instagram"]:
                    # Ignorar otros productos Meta
                    continue

                # Metadata de WhatsApp (no la usamos aquí para el endpoint, va en Empresa)
                metadata = value.get("metadata", {}) or {}

                # ------------------------------------------------------------------
                # 1) MENSAJES ENTRANTES
                # ------------------------------------------------------------------
                messages = value.get("messages", []) or []

                if messages:
                    for msg in messages:
                        canal_id = msg.get("from")  # ID del remitente
                        msg_type = msg.get("type")
                        texto: Optional[str] = None

                        # Dedupe de mensajes WhatsApp
                        if canal == "whatsapp":
                        
                            wamid = msg.get("id")
                            if not wamid or not dedupe_service.is_new_message(wamid):
                                logger.info(
                                    "[CHAT API]Mensaje duplicado WhatsApp ignorado: %s",
                                    wamid,
                                )
                                continue
                            else:
                                logger.info(
                                    "[CHAT API]Mensaje recibido: %s",
                                    wamid,
                                )

                        # --- Texto normal ---
                        if msg_type == "text":
                            texto = msg.get("text", {}).get("body")

                        # --- Audio / voz ---
                        elif msg_type in ("audio", "voice"):
                            media_obj = msg.get("audio") or msg.get("voice") or {}
                            media_id = media_obj.get("id")

                            if not media_id:
                                logger.warning(
                                    "[CHAT API] Mensaje de audio sin media_id: %s", msg
                                )
                                continue

                            try:
                                texto = transcribir_audio_whatsapp(
                                    empresa=empresa,
                                    media_id=media_id,
                                )
                                logger.info(
                                    "[CHAT API] Audio transcrito correctamente para %s: %s",
                                    canal_id,
                                    texto,
                                )
                            except Exception as e:
                                logger.exception(
                                    "[CHAT API] Error transcribiendo audio: %s", e
                                )
                                # Mensaje de error al usuario (opcional)
                                try:
                                    send_meta_message(
                                        empresa=empresa,
                                        canal=canal,
                                        to=canal_id,
                                        message=(
                                            "No he podido entender el audio, "
                                            "¿puedes intentarlo de nuevo o escribirlo en texto?"
                                        ),
                                    )
                                except Exception:
                                    logger.exception(
                                        "[CHAT API] Error enviando mensaje de fallo de transcripción"
                                    )
                                continue

                        # --- Otros tipos (imagen, botones, etc.) ---
                        else:
                            logger.info(
                                "[CHAT API] Mensaje de tipo %s ignorado", msg_type
                            )
                            continue

                        if not canal_id or not texto:
                            continue

                        logger.info(
                            f"[CHAT API]Nuevo mensaje en {canal} de {canal_id}: {texto}"
                        )

                        # 🔹 Marcar como leído + enviar typing indicator usando Empresa
                        try:
                            send_whatsapp_read_and_typing(
                                empresa=empresa,
                                message_id=wamid,
                                to=canal_id,
                            )
                        except Exception as e:
                            logger.exception(
                                "[CHAT API][META] Error enviando read+typing: %s",
                                e,
                            )

                        # Procesar el mensaje con el motor de chat
                        respuesta = procesar_mensaje_chat(
                            db=db,
                            empresa_id=empresa.id,
                            canal=canal,
                            canal_id=canal_id,
                            mensaje=texto,
                        )

                        # Enviar respuesta al mismo canal de Meta
                        clean_response = strip_why_from_text(respuesta.content or "")
                        if clean_response.strip():
                            send_meta_message(
                                empresa=empresa,
                                canal=canal,
                                to=canal_id,
                                message=clean_response,
                            )
                        else:
                            logger.info(
                                "[CHAT API] Respuesta vacía tras limpiar WHY, no se envía a WhatsApp. session=%s",
                                respuesta.session_id,
                            )

                # ------------------------------------------------------------------
                # 2) ESTADOS DE MENSAJES (statuses)
                # ------------------------------------------------------------------
                if statuses:
                    for st in statuses:
                        msg_id = st.get("id")
                        status_str = st.get("status")
                        recipient = st.get("recipient_id")
                        errors = st.get("errors", [])

                        logger.info(
                            "[CHAT API][META STATUS] canal=%s msg_id=%s "
                            "recipient=%s status=%s errors=%s",
                            canal,
                            msg_id,
                            recipient,
                            status_str,
                            errors,
                        )

        return {"status": "ok"}

    except Exception as e:
        logger.exception(f"[CHAT API]Error en webhook Meta: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Error en webhook Meta: {e}",
        )


@router.get("/sesiones/unificadas", response_model=UnifiedSessionResponse)
def listar_sesiones_unificadas(
    db: Session = Depends(get_db),
    empresa: Empresa = Depends(get_empresa_actual),
    current_user: User = Depends(get_current_user),
    user_q: Optional[str] = Query(
        None, description="nombre/apellidos/canal_id/user_id/sesion_id"
    ),
    canal: Optional[str] = Query(
        None, description="web/whatsapp/voz/email/...; 'all' para todos"
    ),
    from_: Optional[date] = Query(None, alias="from"),
    to: Optional[date] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    order: Literal["asc", "desc"] = Query("desc"),
):
    """
    Endpoint de monitorización de sesiones unificadas.
    Gestiona parámetros de consulta y delega la operación de negocio en el servicio.
    """
    return listar_sesiones_unificadas_srv(
        db=db,
        empresa=empresa,
        user_q=user_q,
        canal=canal,
        from_date=from_,
        to_date=to,
        skip=skip,
        limit=limit,
        order=order,
    )
