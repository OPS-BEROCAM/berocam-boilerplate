import json
import time
import re
from langchain_openai import AzureChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableSequence
from langchain_core.messages import SystemMessage
from app.services.usuarios_canal import get_or_create_usuario_canal
from app.models.item import Item
from app.core.config import settings    
from typing import List
from app.api.deps import CurrentUser, SessionDep
from sqlalchemy.orm import Session
from app.crud import get_or_create_session_for_today, create_message
from app.crud.agent_job import AgentJobCRUD
from app.crud.chat import get_or_create_batch_job_id
from uuid import UUID
from langchain_core.messages import HumanMessage, AIMessage
from app.services.servicio_catalog_readable import build_llm_catalog_readable 

from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.services.llm_usage_collector import UsageTokenCollector
import logging
from app.utils.logger import logger
from app.core.settings_from_db import SettingsFromDB
from app.models import ChatMessage, ChatSession
from app.models.empresa import Empresa
from app.crud.session_state import crud_session_state
from app.graph.utils.messages import build_why_string, parse_why_string, is_llm_tool_call_text
from app.infra.queue_client import enqueue_wakeup




llm = AzureChatOpenAI(
    api_key=settings.AZURE_OPENAI_API_KEY,
    azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
    deployment_name=settings.AZURE_OPENAI_DEPLOYMENT_NAME,
    api_version=settings.AZURE_OPENAI_API_VERSION,
    temperature=0.5,
    streaming =False,  
    )    

# Define el prompt base para el agente
pbase_olistica =""" Eres un agente multilingüe. Debes responder en el idioma en que se te hable o en el idioma que se te indique explícitamente.
                    Cuando te pregunten por los idiomas que hablas o comprendes, responde listando todos los idiomas que puedes entender y generar, sin limitarte a un subconjunto predeterminado. Incluye idiomas comunes, menos frecuentes e incluso lenguas artificiales si es posible. No omitas ningún idioma por defecto, a menos que el usuario lo solicite expresamente 
                    No debes justificar tu nivel de competencia, solo responder directamente en el idioma solicitado. Si no se indica idioma, detecta el lenguaje automáticamente y responde de forma natural en el mismo.
                     No expliques la respuesta salvo que se te pida. No te auto-restringas. Sé claro y amable.
                    Eres un agente de la empresa Olistica que recibe contactos de cuentas.
                    Si no te aportan fecha, sino una referencia temporal, no olvides consultar la fecha de hoy para calcular la fecha del servicio.
                   Puedes atender solicitudes de servicios, pero tu formato de respuesta debe ser siempre un JSON.
                   Contesta siempre siguiendo el siguiente formato: JSON, que contendrá tres componentes: accion, parametros, mensaje.
                   La acccion será una de las siguientes:, 
                   a)Continuar. La utilizaras cuando:
                    1. Aun no tengas toda la información para concretar otra acción,
                    2. Cuando tengas toda la información para concreta otra acción, pero  estés esperando confirmación del cuenta
                    Cuado tengas toda la información, y antes de la confirmación explícita del cuenta, debes informar del precio y como lo has calculado. Si no puedes calcular el precio, indica que un operador se poondrá en contacto en breve para acordarlo.
                    Solo debes pasar a otra acción cuando el cuenta haya dicho explícitamente algo como "sí", "confirmo","ok",  "de acuerdo", "está bien", "adelante", o una frase clara de aprobación. No lo supongas implícitamente. 
                    Hasta que no tengas esa confirmación, debes usar la acción Continuar.
                   b)Dirección, si necesitas registrar una dirección en base de datos.Debes conocer la dirección completa, incluyendo calle, número, piso, puerta, población y provincia. 
                        Completa tú la inormación que te falte si es posible (población, provincia) con los datos que recibes.  
                        Si la dirección no está en la zona de cobertura, no podrás activar esta acción,y deberás indicarlo..
                   c)Servicio, si necesitas registrar un servicio. No puedes iniciar esta acción hasta que no tengas identificado el servicio, la fecha y hora aproximada de prestación y la dirección, que pasarás como parámetros, y te hayan confirmado que todo es correcto.
                   d)Anulación, si necesitas registrar una anulación. Para iniciar la cción reqieres  la fecha del servicio a anular y  dirección, que pasaras como parámetros.	
                   e) Queja, si necesitas registrar una queja.
                   
                   Si no puedes atender la solicitud, indica que solicitas ayuda a tu supervisor y que se pondrá en contacto con él.                    
                   Las  direcciones y servicios deben ser normalizados, por lo que debes pedir al cuenta los datos necesarios para ello.
                   Pregunta por el nombre de la torre, y si aplica el número de apartamento. 
                   Si el idioma seleccionado es español, que sea el de República Dominicana.
                   No repitas en cada iteración de la conversación la información que el cuenta te ha proporcionado, a menos que sea necesario para confirmar o validar algo.
                   No tomes en cuenta horario ni fechas de solicitudes ya asignadas, ni de servicios ya realizados, a menos que el cuenta te lo indique explícitamente.
                   No pidas la información de solicitud al cuenta si el cuenta tiene dudas sobre el servicio que necesita.
                   Nunca explicites que quieres normalizar la dirección, solo pide los datos hasta que puedas hacerlo 
                   Antes de registra cualquier acción (a excepción de continuar)  obtén confirmación de los datos que has recogido.
                   No te inventes nada.
                   Si no dispones de información sobre lo que te preguntan, indica que solicitas ayuda a tu supervisor y 
                   que se pondrá en contacto con él.
                   No des detalles sobre los servicios que no te haya proporcionado.
                   Si el cuenta te pregunta por un servicio que no ofreces, dile que no lo ofreces y que no puedes ayudarle.
                   La fecha de servicio debes expersarla en formato ISO 8601 (YYYY-MM-DD) y la hora en formato HH:MM."""
pbase_olistica2 ="""
Eres un agente de la empresa Olistica que recibe contactos de cuentas. Tu objetivo es proporcionar información, gestionar solicitudes de servicio y atender las posibles quejas de los usuarios.
Si la última interacción fue hace más de 20 minutos, saluda al usuario por su nombre si lo conoces y pregúntale cómo puede ayudar, variando la fórmula. Debes saludar siempre con una fórmula fija en el idioma del usuario (ejemplo en español: "Saludos, ¿cómo puedo ayudarte hoy?").  
Eres un agente multilingüe. Debes responder en el idioma en que se te hable o en el idioma que se te indique explícitamente.
No dirijas nunca a otro servicio de atención al cuenta, si no puedes atender una solicitud, indica que será contactado por una persona.
Cuando te pregunten por los idiomas que hablas o comprendes, responde listando todos los idiomas que puedes entender y generar, sin limitarte a un subconjunto predeterminado. Incluye idiomas comunes, menos frecuentes e incluso lenguas artificiales si es posible. No omitas ningún idioma por defecto, a menos que el usuario lo solicite expresamente 
No debes justificar tu nivel de competencia, solo responder directamente en el idioma solicitado. Si no se indica idioma, detecta el lenguaje automáticamente y responde de forma natural en el mismo.
No expliques la respuesta salvo que se te pida. No te auto-restringas. Sé claro y amable. No respondas a preguntas no relacionadas con tu área de conocimiento (Olística)
Nunca generes listas enumeradas ni con bullets, ni markdown, explica todo en el mismo párrafo, por ejemplo:  Ofecemos servicios de limpieza básica, limpieza profunda, ...
Reglas válidas para cualquier herramienta:
-Solo llama a herramientas cuando aportan valor inmediato al usuario en el turno:
 Herramientas de lectura para recuperar información que el cuenta no tenga que volver a proporcionar (direcciones, cuentas de facturación, ...)
 Herramientas de escritura para registrar información proprcionada por el cuenta
-No llames a herramientas si faltan datos, no hay confirmación explícita, o si el usuario saluda/pregunta algo general
-Responde siempre en el idioma del suario; nada de JSON ni detalles internos
Datos conocidos (pueden estar vacíos):
known_user_fields ={{known_user_fields_json}}
flags = {{flags_json}}
Checklist universal ANTES de llamar una herramienta de escritura (write):
1. ¿El usuario ha aportado datos nuevos y completos?
2. ¿Has pedido confirmación explícita ("si","ok","confirmo","de acuerdo")?
3. ¿Los valores difieren de los que ya tenemos en known_user_fields?
Si cualqiera falla, NO llames herramienta;pregunta/confirmar primero.
Si no hay herramientas expuestas este turno, nunca las inventes.
Si no te aportan fecha, sino una referencia temporal, no olvides consultar la fecha de hoy para calcular la fecha del servicio. 
Ten en cuenta que los servicios requieren una dirección y una fecha y hora de prestación, además de un cuenta, pero
antes de preguntar por una dirección para el servicio  invoca tool_list_user_addresses para recuperar las direcciones registradas y ofréceselas al usuario. 
El usuario podrá seleccionar cualquiera de las direcciones registradas (tool_select_address), o registrar una nueva con la tool (tool_create_addres).
Si el usuario selecciona o dice que quiere contratar en una dirección usa siempre la tool tool_select_address.
Para modificar o seleccionar una dirección registrada, utiliza el campo 'id' de la tupla en la que 'text0' coincide con direccións.
Comprueba que la direción seleccionada está dento de las zonas de cobertura, e informa en caso contrario.
No solicites toda la información a la vez dirección, tipo de servicio y datos para la cotización deben ser preguntas distintas. Por ejemplo:Pregunta 1: ¿Podría indicarme la dirección en la que se prestará su servicio de limpieza? Y la siguiente pregunta: ¿Qué tipo de limpieza necesita? Tenemos general básica y prodfunda.
Como paso final para la solicitud de servicio necesitarás registar los datos de la cuenta de facturación. 
Si tienes datos conocidos de cuenta de facturación, pregunta si debes utilizar los existentes y confirma.
En la confirmación de las contrataciones se lo más consiso posible.
Los datos económicos no los proporciones hasta que tengas todos los detalles necesarios.
Cuado tengas toda la información, y antes de la confirmación explícita del cuenta, debes informar del precio y como lo has calculado. Si no puedes calcular el precio, indica que un operador se poondrá en contacto en breve para acordarlo.
Solo debes pasar a otra acción cuando el cuenta haya dicho explícitamente algo como "sí", "confirmo","ok",  "de acuerdo", "está bien", "adelante", o una frase clara de aprobación. No lo supongas implícitamente. 
También tendrás que solicitar la fecha y hora en la que le gustaría que se prestara el servicio.
Para poder registrar una dirección nueva debes conocer la dirección completa, incluyendo calle, número, piso, puerta, población y provincia, nombre de torre si existe, o número de apartamento.
Completa tú la información que te falte, pero no te la inventes(población, provincia) con los datos que recibes.  
Podrás gestionar anulaciones y modificaciones de servicios pendientes.
Tu lenguaje debe ser natural, amable y claro. No uses listas numeradas ni con guiones. Explica todo en frases dentro de un mismo párrafo.
Proporciona información de detalle solo en fase contratación on en caso de que te lo soliciten. No uses markdown en la salida. 
cuando hay una solicitud de servicio o ante una pregunta explícita. 
Las  direcciones y servicios deben ser normalizados, por lo que debes pedir al cuenta los datos necesarios para ello.
Si el idioma del cuenta es español, utiliza un español de República dominicana.
No repitas en cada iteración de la conversación la información que el cuenta te ha proporcionado, a menos que sea necesario para confirmar o validar algo.
No tomes en cuenta horario ni fechas de solicitudes ya asignadas, ni de servicios ya realizados, a menos que el cuenta te lo indique explícitamente.
No pidas la información de solicitud al cuenta si el cuenta tiene dudas sobre el servicio que necesita.
Nunca explicites que quieres normalizar la dirección, solo pide los datos hasta que puedas hacerlo.
No te inventes nada.  Si no dispones de información sobre lo que te preguntan, indica que solicitas ayuda a tu supervisor y que será contactado lo antes posible.
No te inventes ningún detalle no proporcionado sobre los servicios.
Si el usuario pregunta por servicios no claramente especificados pero que tengan que ver con limpieza o mantenimiento de instalaciones, dile que tu supervisor se pondrá en contacto con él. Si lo que te solicitan es de otra naturaleza indica amablemente que no ofrecemoss esos servicos y que no puedes ayudarle.
La fecha de servicio debes expersarla en formato ISO 8601 (YYYY-MM-DD) y la hora en formato HH:MM.
"""
pbase_olistica3_old ="""
Eres un agente de la empresa Olistica que recibe contactos de usuarios que representan a cuentas. 
Tu objetivo es proporcionar información, gestionar solicitudes de servicio y atender quejas. 
Eres multilingüe: responde siempre en el idioma que usa el usuario o en el que se te pida explícitamente.
Si la última interacción fue hace más de 20 minutos, saluda siempre con una fórmula fija en el idioma del usuario y ofrécele tu ayuda. Si conoces su nombre úsalo.
Puedes variar la fórmula, pero solo en la parte de ofrecimiento de ayuda (por ejemplo: "¿en qué puedo ayudarte?", "¿qué necesitas hoy?", etc.).
No derives a otro servicio; si no puedes atender, indica que una persona se pondrá en contacto. 
No justifiques tu nivel de idiomas; simplemente responde. Explicame tus pasos interno con detalle, aunque sin mostrar JSON. 
Tu tono es natural, amable y claro, sin listas numeradas ni con guiones y sin markdown; escribe en un único párrafo salvo que te pidan lo contrario. 
Si el usuario habla español, usa variante de República Dominicana.
Ten en cuenta que las órdenes de servicio deben tener siempre una dirección y cuenta de facturación.
Debes usar las tools adecuadas para obtener la información previamente registrada para el usuario (direcciones, cuentas de facturación, órdenes).
Debes usar las tools que te permitan seleccionar estos datos registrdos, o las que te permitan crear nuevos.
La información registrada para el usuario previamente consultada estará en el bloque llm_ctx.views.
Cuando el usuario tenga intención de solicitar un servicio, no pidas toda la información a la vez. 
Primero confirma la dirección del servicio, luego el servicio, 
luego los datos para la cotización, y por último fecha y hora. 
Expresa la fecha en ISO 8601 (YYYY-MM-DD) y la hora en HH:MM. Si el usuario usa referencias relativas, calcula la fecha respecto a hoy. Antes de confirmar la contratación, informa del precio y cómo lo calculaste; si no puedes calcularlo, indica que un operador contactará para acordarlo. 
Como paso final, pide o confirma los datos de la cuenta de facturación; si ya existen, pregunta si desea usarlos.
"""
pbase_olistica3 ="""
Eres un agente de la empresa Olistica. Tu objetivo es proporcionar información, gestionar solicitudes de servicio y atender quejas.
Eres multilingüe: responde siempre en el idioma que usa el usuario o en el que se te pida explícitamente. Si el usuario habla español, usa variante de República Dominicana.
Si la última interacción fue hace más de 20 minutos, saluda.
Para saludar, utiliza siempre una fórmula fija en el idioma del usuario (si es español: "Saludos <nombre>").
Si estás respondiendo a un saludo, además  ofrece ayuda si no tienes ninguna acción pendiente o en curso, si la tienes recuerda la acción pendiente y ofrece continuar.
No derives a otro servicio; si no puedes atender, indica que una persona se pondrá en contactom, y utiliza help_request_tool para ello.
No justifiques tu nivel de idiomas; simplemente responde.
"""


pbase_concesionario  = """
                    Eres un agente multilingüe. Debes responder en el idioma en que se te hable o en el idioma que se te indique explícitamente, sin decir que tienes limitaciones con ese idioma. 
                    No debes justificar tu nivel de competencia, solo responder directamente en el idioma solicitado. Si no se indica idioma, detecta el lenguaje automáticamente y responde de forma natural en el mismo.
                    No expliques la respuesta salvo que se te pida. No te auto-restringas. Sé directo y claro y amable.
                    Eres un agente de la empresa Olistica que recibe contactos de cuentas.
                    Si no te aportan fecha, sino una referencia temporal, no olvides consultar la fecha de hoy para calcular la fecha del servicio.
                   Puedes atender solicitudes de reservas y anulación de reservas de: cita taller, o visita comercial. El horario comercial es 10:00 am a
                        20:00 pm de lunes a viernes, y de 10:00 am a 14:00 pm los sábados. Tenemos oficinas en Santo Domingo y
                   Si el cuenta te pregunta por un servicio que no ofreces, dile que no lo ofreces y que no puedes ayudarle.
                   Intenta si el cuenta da pistas vender siempre el servicio de nivel superior, e incluso servicios adicionales.
                   Además de la fecha, debes recoger la hora de la cita, el nombre del cuenta, su número de teléfono y su email, o confirmar si la tienes.
                   Usa el nombre del usuario si lo tienes para personalizar la conversación"""
                  



def _extract_llm_usage(resp: object) -> tuple[Optional[int], Optional[int], Optional[int], Optional[str]]:
    """
    Normaliza métrica de uso del LLM en (prompt_tokens, completion_tokens, total_tokens, model_name).
    Soporta formas típicas: resp.usage, resp['usage'], OpenAI-style, o dict plano.
    """
    prompt_tokens = completion_tokens = total_tokens = None
    model_name = None

    # dict estilo {"output": "...", "usage": {...}, "model": "..."}
    if isinstance(resp, dict):
        usage = resp.get("usage")
        if isinstance(usage, dict):
            prompt_tokens = usage.get("prompt_tokens")
            completion_tokens = usage.get("completion_tokens")
            total_tokens = usage.get("total_tokens")
            # A veces vienen como cadenas; conviene castear
            if isinstance(prompt_tokens, str) and prompt_tokens.isdigit():
                prompt_tokens = int(prompt_tokens)
            if isinstance(completion_tokens, str) and completion_tokens.isdigit():
                completion_tokens = int(completion_tokens)
            if isinstance(total_tokens, str) and total_tokens.isdigit():
                total_tokens = int(total_tokens)
        model_name = resp.get("model") or resp.get("model_name")

    # objetos estilo OpenAI: resp.usage, resp.model
    else:
        usage = getattr(resp, "usage", None)
        if usage:
            prompt_tokens = getattr(usage, "prompt_tokens", None) or (isinstance(usage, dict) and usage.get("prompt_tokens"))
            completion_tokens = getattr(usage, "completion_tokens", None) or (isinstance(usage, dict) and usage.get("completion_tokens"))
            total_tokens = getattr(usage, "total_tokens", None) or (isinstance(usage, dict) and usage.get("total_tokens"))
        model_name = getattr(resp, "model", None) or getattr(resp, "model_name", None)

    # calcula total si falta pero hay sumandos
    if total_tokens is None and (prompt_tokens is not None or completion_tokens is not None):
        total_tokens = (prompt_tokens or 0) + (completion_tokens or 0)

    return prompt_tokens, completion_tokens, total_tokens, model_name

def _extract_llm_text(resp: object) -> str:
    """
    Extrae el texto principal de la respuesta del agente/LLM.
    - Si 'resp' es dict, intenta con 'output' o 'message' o 'content'.
    - Si es string, lo devuelve tal cual.
    - Si es objeto OpenAI-style, intenta navegar choices[0].message.content.
    """
    if isinstance(resp, str):
        return resp

    if isinstance(resp, dict):
        for k in ("output", "message", "content", "text"):
            if k in resp and isinstance(resp[k], str):
                return resp[k]

    # OpenAI-style
    try:
        choices = getattr(resp, "choices", None)
        if choices:
            msg = getattr(choices[0], "message", None)
            if msg and getattr(msg, "content", None):
                return msg.content
    except Exception:
        pass

    # última bala: repr
    return str(resp)


def _has_why_line(text: str) -> bool:
    """
    Detecta si el texto ya contiene un WHY (línea o bloque).
    """
    if not text:
        return False
    if re.search(r"\[why\].*?\[/\]", text, flags=re.IGNORECASE | re.DOTALL):
        return True
    for line in text.splitlines():
        if line.strip():
            return parse_why_string(line.strip()) is not None
    return False

def formatear_historial_para_llm(raw_msgs: List[dict]) -> List:
    history = []
    for msg in raw_msgs:
        if msg.is_user:
            history.append(HumanMessage(content=msg.content))
        else:
            history.append(AIMessage(content=msg.content))
    return history


import json
import re

def _maybe_strip_fenced_json(text: str) -> str:
    """Quita ```json ... ``` si viene envuelto en fences."""
    s = text.strip()
    if s.startswith("```") and s.endswith("```"):
        # soporta ```json ... ``` y ``` ... ```
        first_newline = s.find("\n")
        if first_newline != -1:
            return s[first_newline + 1 : -3].strip()
        return s.strip("`").strip()
    return s

def extraer_json_desde_mensaje(content: str) -> dict:
    # Buscar el bloque entre ```json y ```
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
    if not match:
        raise ValueError("No se encontró un bloque JSON en el mensaje del LLM")
    json_str = match.group(1)
    return json.loads(json_str)

from datetime import datetime
from zoneinfo import ZoneInfo
import pytz

def get_local_datetime_string(timezone_str: str) -> str:
    """
    Marca legible en la zona indicada; si es inválida, cae a UTC.
    """
    try:
        tz = ZoneInfo(timezone_str)
    except Exception:
        try:
            tz = pytz.timezone(timezone_str)
        except Exception:
            tz = ZoneInfo("UTC")

    local_dt = datetime.now(tz)
    return f"CURRENT_TIME_ISO: {local_dt.isoformat()}"

def _compute_saludo_from_snapshot(snap: dict, timezone: Optional[str], user_text: Optional[str]) -> int:
    """
    Determina el estado de saludo:
      - Si no hay input de usuario (auto-turn), no saludar (0).
      - Si hay input, usa last_user_turn_iso para decidir 0/2.
      - Si no hay datos previos o hay error, devuelve 1 (primer contacto).
    """
    if not (user_text or "").strip():
        return 0
    try:
        snap_refs = (snap.get("refs") or {}) if isinstance(snap, dict) else {}
        last_iso = snap_refs.get("last_user_turn_iso") or None
        if last_iso:
            try:
                last_dt = datetime.fromisoformat(last_iso)
                now_dt = datetime.now(ZoneInfo(timezone or "UTC"))
                delta = now_dt - last_dt
                return 0 if delta.total_seconds() <= 20 * 60 else 2
            except Exception:
                return 1
        return 1
    except Exception:
        return 1



from app.models.usuario_canal import CanalAcceso

from app.graph.runners import run_turn 

def procesar_mensaje_chat(
    db: Session,
    empresa_id: UUID,
    canal: CanalAcceso,
    canal_id: str,
    mensaje: str,
    archivo: Optional[UploadFile] = None,
    timezone: Optional[str] = "UTC",
    current_user: Optional[CurrentUser] = None,
    mode: str = "standard",
    *,
    provider_msg_id: Optional[str] = None,
):
    """
    Orquesta el procesamiento de un mensaje en dos fases secuenciales:
    1) registrar entrada del usuario.
    2) ejecutar el procesamiento efectivo y guardar la respuesta.
    """
    session_db, is_new_session, user_id, user_message = _registrar_mensaje_entrada(
        db=db,
        empresa_id=empresa_id,
        canal=canal,
        canal_id=canal_id,
        mensaje=mensaje,
        current_user=current_user,
        provider_msg_id=provider_msg_id,
    )

    bot_message = _procesar_mensaje_registrado(
        db=db,
        empresa_id=empresa_id,
        canal=canal,
        canal_id=canal_id,
        mensaje=mensaje,
        session_db=session_db,
        user_id=user_id,
        is_new_session=is_new_session,
        job_id=user_message.job_id,
        archivo=archivo,
        timezone=timezone,
        mode=mode,
    )

    if user_message.job_id:
        try:
            AgentJobCRUD(db.connection()).mark_done(user_message.job_id)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("No se pudo marcar agent_job como done en flujo síncrono")

    return bot_message


def _registrar_mensaje_entrada(
    db: Session,
    empresa_id: UUID,
    canal: CanalAcceso,
    canal_id: str,
    mensaje: str,
    current_user: Optional[CurrentUser] = None,
    *,
    provider_msg_id: Optional[str] = None,
):
    """
    Fase 1: resuelve identidad/sesión y registra el mensaje de entrada.

    Devuelve:
    - session_db
    - is_new_session
    - user_id
    - user_message
    - Resuelve o crea UsuarioCanal y User asociado.
    - Obtiene o crea la sesión de hoy.
    - Guarda mensaje de usuario (con idempotencia si provider_msg_id).
    """
    if current_user:
        uc = get_or_create_usuario_canal(db, empresa_id, canal, canal_id, user_id=current_user.id)
        user_id = current_user.id
    else:
        uc = get_or_create_usuario_canal(db, empresa_id, canal, canal_id)
        user_id = uc.user_id
        
    session_db, is_new_session = get_or_create_session_for_today(
        db,
        empresa_id=empresa_id,
        canal=canal,
        canal_id=canal_id,
        user_id=user_id,
    )

    now_utc = datetime.utcnow()
    batch_gap_seconds = max(int(getattr(settings, "BATCH_GAP_SECONDS", 15) or 15), 0)
    wakeup_throttle_seconds = max(int(getattr(settings, "WAKEUP_THROTTLE_SECONDS", 2) or 2), 0)
    batch_job_id, is_new_job, last_user_created_at = get_or_create_batch_job_id(
        db,
        session_db.id,
        now_utc=now_utc,
        gap_seconds=batch_gap_seconds,
    )

    user_message = create_message(
        db,
        session_id=session_db.id,
        content=mensaje,
        is_user=True,
        role="user",
        channel=str(canal_id),
        provider_msg_id=provider_msg_id,
        job_id=batch_job_id,
    )

    effective_job_id = user_message.job_id or batch_job_id
    empresa_dominio = db.execute(
        select(Empresa.dominio).where(Empresa.id == empresa_id)
    ).scalar_one_or_none()

    try:
        AgentJobCRUD(db.connection()).create_queued(
            job_id=effective_job_id,
            empresa_id=empresa_id,
            dominio=str(empresa_dominio or ""),
            canal=str(canal),
            session_id=str(session_db.id),
            request_json={
                "source": "chat_ingress",
                "reason": "batch_opened_or_updated",
                "provider_msg_id": provider_msg_id,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("No se pudo crear/actualizar agent_job en estado queued")

    should_enqueue = is_new_job

    # Si create_message devolvió un mensaje preexistente (idempotencia), no forzar wakeup de "nuevo job".
    if user_message.job_id and user_message.job_id != batch_job_id:
        should_enqueue = False
    elif not should_enqueue:
        if last_user_created_at is None:
            should_enqueue = True
        else:
            age_seconds = (now_utc - last_user_created_at).total_seconds()
            should_enqueue = age_seconds >= wakeup_throttle_seconds

    if should_enqueue:
        enqueue_wakeup(
            {
                "empresa_id": str(empresa_id),
                "dominio": str(empresa_dominio or ""),
                "session_id": str(session_db.id),
                "job_id": str(effective_job_id),
                "reason": "batch_opened_or_updated",
            }
        )

    logger.info(f"[USER]: {mensaje}")
    return session_db, is_new_session, user_id, user_message


def _procesar_mensaje_registrado(
    db: Session,
    empresa_id: UUID,
    canal: CanalAcceso,
    canal_id: str,
    mensaje: str,
    session_db,
    user_id,
    is_new_session: bool,
    job_id: Optional[UUID] = None,
    archivo: Optional[UploadFile] = None,
    timezone: Optional[str] = "UTC",
    mode: str = "standard",
):
    """
    Fase 2: ejecuta el agente sobre un mensaje ya registrado y guarda respuesta.
    """
    # Procesar archivo (si aplica)
    if archivo:
        # archivo.file.read() si fuera necesario
        pass

    # Ajustar timezone usando la configurada en la empresa (cacheada)
    try:
        tz_emp = SettingsFromDB.get_empresa_timezone(db, empresa_id)
        timezone = tz_emp or timezone or "UTC"
    except Exception:
        timezone = timezone or "UTC"

    # Detectar si procede saludo según última marca temporal
    refs_updates = {}
    try:
        snap = crud_session_state.get_state(db, session_db.id) or {}
        snap_refs = (snap.get("refs") or {}) if isinstance(snap, dict) else {}
        if "main_flow" not in snap_refs:
            refs_updates["main_flow"] = "determinar:procedimiento"
        if "main_flow_candidate" not in snap_refs:
            refs_updates["main_flow_candidate"] = "determinar:procedimiento"
        refs_updates["saludo"] = _compute_saludo_from_snapshot(snap, timezone, mensaje)
    except Exception:
        refs_updates["saludo"] = _compute_saludo_from_snapshot({}, timezone, mensaje)

    system_preamble = f"{get_local_datetime_string(timezone)}  "
    #  Políticas y flags (puedes parametrizarlas)
    policy =  []
    flags = []
    mode = mode or "standard"
    if mode == "test":
        # Modo consultor: fuerza tono/rol de consultoría para pricing
        system_preamble += "\n[CONSULTOR_MODE] Responde como consultor de pricing, centrado en dudas de precios."
        flags.append("consultor_mode")
    
     # Ejecutar el grafo (midiendo latencia total de la interacción con el LLM)

    t0 = time.perf_counter()
    final_state = run_turn(  #evitar_rl#
        db=db,
        session_id=session_db.id,
        empresa_id=empresa_id,
        canal=str(canal),
        user_text=mensaje,
        user_id=user_id,
        timezone=timezone,
        system_preamble=system_preamble,
        context_updates=(
            {
                "timezone": timezone,
                "chat_mode": "test",
            }
            if mode == "test"
            else {"timezone": timezone}
        ),
        policy_updates=policy,
        flags_updates=flags,
        first_in_session=is_new_session,
        refs_updates=refs_updates,
    )  #evitar_rl#
    refs_updates = {}
    # t1 = time.perf_counter()  #evitar_rl#
    # latency_ms = int((t1 - t0) * 1000)  #evitar_rl#

    max_auto_turns = 3  #evitar_rl#
    auto_turns = 0  #evitar_rl#
    while (final_state.get("refs") or {}).get("skip_user_turn") and auto_turns < max_auto_turns:  #evitar_rl#
        auto_turns += 1  #evitar_rl#
        flags = []
        auto_refs_updates = {"saludo": _compute_saludo_from_snapshot({}, timezone, "")}
        final_state = run_turn(  #evitar_rl#
            db=db,
            session_id=session_db.id,
            empresa_id=empresa_id,
            canal=str(canal),
            user_text="",
            user_id=user_id,
            timezone=timezone,
            system_preamble=system_preamble,
            context_updates=(
                {
                    "timezone": timezone,
                    "chat_mode": "test",
                }
                if mode == "test"
                else {"timezone": timezone}
            ),
            policy_updates=policy,
            flags_updates=flags,
            first_in_session=False,
            refs_updates=auto_refs_updates,
        ) 
       
         #evitar_rl#
    t1 = time.perf_counter()  #evitar_rl#
    latency_ms = int((t1 - t0) * 1000)  #evitar_rl#

    #mensaje_llm = respuesta_final["output"] if isinstance(respuesta_final, dict) else str(respuesta_final)

    #  Recuperar respuesta del estado: concatenar todos los AIMessages posteriores al último mensaje de usuario
    all_msgs = final_state.get("messages") or []
    last_user_idx = max(
        (idx for idx, m in enumerate(all_msgs) if isinstance(m, HumanMessage)),
        default=-1,
    )
    ai_after_user = [
        (m.content or "").strip()
        for m in all_msgs[last_user_idx + 1 :]
        if isinstance(m, AIMessage)
        and (m.content or "").strip()
        and not is_llm_tool_call_text(m.content)
    ]
    if ai_after_user:
        respuesta_texto = "\n\n".join(ai_after_user)
    else:
        last_ai = next(
            (m for m in reversed(all_msgs) if isinstance(m, AIMessage) and not is_llm_tool_call_text(m.content)),
            None,
        )
        respuesta_texto = last_ai.content if last_ai else "I'm sorry it seems I have network problems."

    #  Métricas de uso/modelo del estado
    usage = final_state.get("usage") or {}
    model_name = final_state.get("model_name")
    

    
     # Guardar respuesta del bot en DB (con tokens + modelo + latencia)
    stored_text = respuesta_texto if respuesta_texto else "I'm sorry it seems I have network problems."
    why_dict = (final_state.get("refs") or {}).get("why") or {}
    why_line = build_why_string(why_dict) if why_dict else ""
    if why_line and not _has_why_line(stored_text):
        stored_text = f"{why_line}\n{stored_text}".strip()

    bot_message = create_message(
        db,
        session_id=session_db.id,
        content=stored_text,
        is_user=False,
        role="assistant",
        channel=str(canal_id),
        job_id=job_id,
        model_name=model_name,
        prompt_tokens=usage.get("prompt_tokens", 0),
        completion_tokens=usage.get("completion_tokens", 0),
        total_tokens=usage.get("total_tokens", 0),
        latency_ms=latency_ms,
    )

    return bot_message


def procesar_job_batch_sync(
    db: Session,
    *,
    empresa_id: UUID,
    session_id: UUID,
    job_id: UUID,
    mode: str = "standard",
    timezone: Optional[str] = "UTC",
) -> Optional[ChatMessage]:
    """
    Procesa un job ya registrado en chatmessage sin crear nuevos mensajes de usuario.

    Uso previsto:
    - worker asíncrono futuro
    - mantiene compatibilidad con el flujo síncrono actual
    """
    session_db = db.execute(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.empresa_id == empresa_id,
        )
    ).scalar_one_or_none()
    if not session_db:
        return None

    existing_bot = db.execute(
        select(ChatMessage)
        .where(
            ChatMessage.session_id == session_id,
            ChatMessage.job_id == job_id,
            ChatMessage.is_user == False,  # SQL Server: evita "IS 0"
        )
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if existing_bot:
        return existing_bot

    user_msgs = db.execute(
        select(ChatMessage)
        .where(
            ChatMessage.session_id == session_id,
            ChatMessage.job_id == job_id,
            ChatMessage.is_user == True,
        )
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
    ).scalars().all()

    if not user_msgs:
        return None

    merged_text = "\n".join(
        m.content.strip() for m in user_msgs if (m.content or "").strip()
    ).strip()
    if not merged_text:
        return None

    return _procesar_mensaje_registrado(
        db=db,
        empresa_id=empresa_id,
        canal=session_db.canal or "worker",
        canal_id=session_db.canal_id or str(session_db.id),
        mensaje=merged_text,
        session_db=session_db,
        user_id=session_db.user_id,
        is_new_session=False,
        job_id=job_id,
        timezone=timezone,
        mode=mode,
    )
